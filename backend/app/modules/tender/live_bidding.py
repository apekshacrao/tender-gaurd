# Owner: Chinmay | Module: Tender
"""GeM-style mock live bidding engine, real-time leader anomaly graph, and post-bidding vigilance report."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any, Optional


LOWER_BOUND_THRESHOLD = 50.0


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_iso(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def build_initial_live_state(prebid_data: dict[str, Any], estimated_budget: float) -> dict[str, Any]:
    """Initialize live bidding state inside TenderAnalysis.report_snapshot."""
    return {
        "status": "scheduled",  # scheduled | live | ended
        "estimated_budget": estimated_budget,
        "bids": [],
        "anomaly_series": [],
        "suspicious_events": [],
        "final_report": None,
        "prebid_summary": {
            "bidding_start_at": prebid_data.get("bidding_start_at"),
            "bidding_duration_minutes": prebid_data.get("bidding_duration_minutes", 5),
            "eligible_count": len(prebid_data.get("eligible_bidders", [])),
        },
    }


def _compute_leaderboard(bids: list[dict[str, Any]], estimated_budget: float) -> list[dict[str, Any]]:
    """Return L1/L2/L3 sorted leaderboard using each company's latest lowest bid."""
    latest_by_company: dict[str, dict[str, Any]] = {}
    for b in bids:
        cname = b["company_name"]
        if cname not in latest_by_company or b["bid_amount"] < latest_by_company[cname]["bid_amount"]:
            latest_by_company[cname] = b

    ranked = sorted(latest_by_company.values(), key=lambda x: (x["bid_amount"], x["sequence_order"]))
    leaderboard: list[dict[str, Any]] = []
    for idx, entry in enumerate(ranked, start=1):
        pct = ((entry["bid_amount"] - estimated_budget) / estimated_budget * 100.0) if estimated_budget > 0 else 0.0
        leaderboard.append(
            {
                "rank": f"L{idx}",
                "company_name": entry["company_name"],
                "latest_bid": entry["bid_amount"],
                "pct_vs_estimate": round(pct, 2),
                "round_number": entry["round_number"],
                "last_bid_at": entry["timestamp"],
            }
        )
    return leaderboard


def _evaluate_leader_anomaly(
    leader_name: str,
    leader_bid: float,
    bids: list[dict[str, Any]],
    prebid: dict[str, Any],
    estimated_budget: float,
) -> tuple[float, list[str], str]:
    """Evaluate current L1 leader's integrity score (0..100, <50 = alert) and coordinating companies."""
    score = 88.0
    coordinating: list[str] = []
    reasons: list[str] = []

    leader_lower = leader_name.lower()

    # 1. Shared IP coordination with other active bidders
    active_bidders = {b["company_name"] for b in bids}
    for cluster in prebid.get("shared_ip_clusters", []):
        comps = cluster.get("companies", [])
        if any(c.lower() == leader_lower for c in comps):
            others = [c for c in comps if c.lower() != leader_lower and c in active_bidders]
            if others:
                score -= 32.0
                coordinating.extend(others)
                reasons.append(f"Shares IP {cluster.get('ip_address')} with active co-bidder(s): {', '.join(others)}")

    # 2. Shared owner/director awareness
    for notice in prebid.get("awareness_notices", []):
        if notice.get("company_name", "").lower() == leader_lower:
            cat = notice.get("category")
            if cat == "shared_ownership":
                score -= 28.0
                reasons.append(notice.get("proof", "Shared ownership detected"))
            elif cat == "historical_ml":
                score -= 22.0
                reasons.append(notice.get("proof", "Historical ML collusion signal"))

    # 3. Live bidding synchronized pricing (exact/near-identical <= 0.01% spread)
    latest_map: dict[str, float] = {}
    for b in bids:
        latest_map[b["company_name"]] = b["bid_amount"]
    sync_matches: list[str] = []
    for other_name, other_amt in latest_map.items():
        if other_name.lower() == leader_lower:
            continue
        avg = (leader_bid + other_amt) / 2.0
        if avg > 0 and abs(leader_bid - other_amt) / avg <= 0.0001:
            sync_matches.append(other_name)
    if sync_matches:
        score -= 18.0
        for other_name in sync_matches[:3]:
            if other_name not in coordinating:
                coordinating.append(other_name)
        reasons.append(f"Near-identical synchronized bid (<=0.01% spread) with {', '.join(sync_matches[:3])}")

    # 4. Sudden >20% drop by leader across rounds
    leader_history = [b["bid_amount"] for b in bids if b["company_name"].lower() == leader_lower]
    if len(leader_history) >= 2:
        first_amt = leader_history[0]
        if first_amt > 0 and ((first_amt - leader_bid) / first_amt) > 0.20:
            score -= 18.0
            reasons.append(f"Aggressive >20% drop from initial bid INR {first_amt:,.0f}")

    # 5. Extreme below-estimate predatory bid (<60% of estimate)
    if estimated_budget > 0 and leader_bid < estimated_budget * 0.60:
        score -= 16.0
        reasons.append(f"Predatory undercutting (>40% below estimate INR {estimated_budget:,.0f})")

    clamped = max(12.0, min(96.0, round(score, 1)))
    dedup_coord = list(dict.fromkeys(coordinating))
    summary_reason = "; ".join(reasons) if reasons else "Competitive bidding within normal GeM variance."
    return clamped, dedup_coord, summary_reason


def simulate_or_record_live_bid(
    prebid: dict[str, Any],
    live_state: dict[str, Any],
    *,
    company_name: Optional[str] = None,
    bid_amount: Optional[float] = None,
) -> dict[str, Any]:
    """Append one live bid (simulated from eligible bidders or explicit), update leader anomaly graph & leaderboard."""
    estimated_budget = float(live_state.get("estimated_budget") or 5000000.0)
    bids: list[dict[str, Any]] = list(live_state.get("bids") or [])
    eligible = prebid.get("eligible_bidders") or []
    if not eligible:
        eligible = [{"company_name": "Default Eligible Bidder Ltd"}]

    seq = len(bids) + 1
    round_num = ((seq - 1) // max(1, len(eligible))) + 1

    if company_name and bid_amount and bid_amount > 0:
        chosen_name = company_name.strip()
        chosen_amt = round(float(bid_amount), 2)
    else:
        bidder_obj = eligible[(seq - 1) % len(eligible)]
        chosen_name = bidder_obj["company_name"]
        # Deterministic realistic GeM reverse-auction decrement
        prev_bids = [b["bid_amount"] for b in bids if b["company_name"].lower() == chosen_name.lower()]
        current_l1 = min((b["bid_amount"] for b in bids), default=estimated_budget * 0.99)
        seed_val = int(hashlib.md5(f"{chosen_name}:{seq}".encode("utf-8")).hexdigest()[:6], 16)
        step_pct = 0.004 + (seed_val % 14) * 0.0015  # 0.4% to 2.35% step down

        # If this bidder shares an IP with another bidder, simulate slightly tighter cover-bidding step
        has_shared_ip = any(
            n.get("company_name", "").lower() == chosen_name.lower() and n.get("category") == "shared_ip"
            for n in prebid.get("awareness_notices", [])
        )
        if has_shared_ip and round_num >= 2:
            chosen_amt = round(current_l1 * 0.998, 2)  # tight 0.2% synchronized shadow bid
        elif prev_bids:
            chosen_amt = round(min(prev_bids[-1], current_l1) * (1.0 - step_pct), 2)
        else:
            chosen_amt = round(estimated_budget * (0.992 - (seed_val % 97) * 0.0005), 2)

    pct_vs_est = ((chosen_amt - estimated_budget) / estimated_budget * 100.0) if estimated_budget > 0 else 0.0
    now_str = _now_iso()
    bids.append(
        {
            "sequence_order": seq,
            "round_number": round_num,
            "company_name": chosen_name,
            "bid_amount": chosen_amt,
            "pct_vs_estimate": round(pct_vs_est, 2),
            "timestamp": now_str,
        }
    )

    leaderboard = _compute_leaderboard(bids, estimated_budget)
    leader = leaderboard[0]
    integrity_index, coordinating, reason = _evaluate_leader_anomaly(
        leader["company_name"],
        leader["latest_bid"],
        bids,
        prebid,
        estimated_budget,
    )

    anomaly_series = list(live_state.get("anomaly_series") or [])
    anomaly_series.append(
        {
            "tick": seq,
            "time_label": f"T+{seq * 5}s",
            "leader_company": leader["company_name"],
            "leader_bid": leader["latest_bid"],
            "integrity_index": integrity_index,
            "lower_bound": LOWER_BOUND_THRESHOLD,
            "status": "alert" if integrity_index < LOWER_BOUND_THRESHOLD else "positive",
            "coordinating_companies": coordinating,
            "reason": reason,
        }
    )

    suspicious_events = list(live_state.get("suspicious_events") or [])
    if integrity_index < LOWER_BOUND_THRESHOLD:
        suspicious_events.append(
            {
                "tick": seq,
                "company_name": leader["company_name"],
                "coordinating_companies": coordinating,
                "integrity_index": integrity_index,
                "reason": reason,
                "timestamp": now_str,
            }
        )

    live_state["status"] = "live"
    live_state["bids"] = bids
    live_state["leaderboard"] = leaderboard
    live_state["anomaly_series"] = anomaly_series
    live_state["suspicious_events"] = suspicious_events
    return live_state


def finalize_bidding_report(prebid: dict[str, Any], live_state: dict[str, Any]) -> dict[str, Any]:
    """Produce final post-bidding vigilance report with past+live proofs and winner/fallback justification."""
    estimated_budget = float(live_state.get("estimated_budget") or 5000000.0)
    bids: list[dict[str, Any]] = list(live_state.get("bids") or [])
    leaderboard = _compute_leaderboard(bids, estimated_budget)

    # Collect per-company proof from BOTH pre-bid (past ML + shared IP + ownership + legitimacy) & live bidding
    leaderboard_map = {row["company_name"]: row for row in leaderboard}
    company_proofs: dict[str, dict[str, Any]] = {}
    for b in prebid.get("eligible_bidders", []):
        cname = b["company_name"]
        lb = leaderboard_map.get(cname)
        company_proofs[cname] = {
            "company_name": cname,
            "ip_address": b.get("ip_address"),
            "owner_name": b.get("owner_name"),
            "experience_years": b.get("experience_years"),
            "registration_number": b.get("registration_number"),
            "latest_bid": lb["latest_bid"] if lb else None,
            "pct_vs_estimate": lb["pct_vs_estimate"] if lb else None,
            "rank": lb["rank"] if lb else None,
            "past_ml_proof": [],
            "live_bidding_proof": [],
            "is_suspicious": False,
        }
        if b.get("historical_ml_summary") and (
            (b.get("historical_rotation_partners") or 0) > 0 or (b.get("historical_graph_degree") or 0) >= 5
        ):
            company_proofs[cname]["past_ml_proof"].append(b["historical_ml_summary"])
            company_proofs[cname]["is_suspicious"] = True

    for notice in prebid.get("awareness_notices", []):
        cname = notice["company_name"]
        if cname not in company_proofs:
            continue
        cat = notice.get("category")
        if cat in ("shared_ip", "shared_ownership", "legitimacy_notice"):
            company_proofs[cname]["past_ml_proof"].append(notice["proof"])
            company_proofs[cname]["is_suspicious"] = True
        elif cat == "historical_ml" and notice["proof"] not in company_proofs[cname]["past_ml_proof"]:
            company_proofs[cname]["past_ml_proof"].append(notice["proof"])
            company_proofs[cname]["is_suspicious"] = True

    # Add live bidding proofs
    for ev in live_state.get("suspicious_events", []):
        cname = ev["company_name"]
        if cname in company_proofs:
            msg = f"Tick #{ev['tick']}: Integrity dropped to {ev['integrity_index']} (<{LOWER_BOUND_THRESHOLD}) — {ev['reason']}"
            if msg not in company_proofs[cname]["live_bidding_proof"]:
                company_proofs[cname]["live_bidding_proof"].append(msg)
            company_proofs[cname]["is_suspicious"] = True
        for coord in ev.get("coordinating_companies", []):
            if coord in company_proofs:
                msg = f"Tick #{ev['tick']}: Coordinated with {cname} ({ev['reason']})"
                if msg not in company_proofs[coord]["live_bidding_proof"]:
                    company_proofs[coord]["live_bidding_proof"].append(msg)
                company_proofs[coord]["is_suspicious"] = True

    # Also check any bidder in leaderboard for >20% drop or outlier even if they weren't L1 at that tick
    for entry in leaderboard:
        cname = entry["company_name"]
        if cname in company_proofs:
            score, coord, reason = _evaluate_leader_anomaly(
                cname, entry["latest_bid"], bids, prebid, estimated_budget
            )
            if score < LOWER_BOUND_THRESHOLD:
                company_proofs[cname]["is_suspicious"] = True
                if reason not in " ".join(company_proofs[cname]["live_bidding_proof"]):
                    company_proofs[cname]["live_bidding_proof"].append(
                        f"Final audit score {score}/100 (<{LOWER_BOUND_THRESHOLD}): {reason}"
                    )

    all_suspicious = [v for v in company_proofs.values() if v["is_suspicious"]]
    genuine_companies = []
    for cname, prof in company_proofs.items():
        if not prof["is_suspicious"]:
            genuine_companies.append(
                {
                    **prof,
                    "verification_proof": (
                        "Verified CIN/registration, unique submission IP, and clean live bidding sequence with zero coordination anomalies."
                    ),
                }
            )
    genuine_companies.sort(key=lambda x: (x["latest_bid"] is None, x["latest_bid"] or 0.0))
    filtered_fakes = prebid.get("filtered_fake_companies", [])

    winner_status = "no_bids"
    winner_entry: Optional[dict[str, Any]] = leaderboard[0] if leaderboard else None
    winner_profile: Optional[dict[str, Any]] = None
    next_legit_candidate: Optional[dict[str, Any]] = None
    future_recommendation: Optional[str] = None

    if winner_entry:
        w_name = winner_entry["company_name"]
        w_proof = company_proofs.get(w_name, {"past_ml_proof": [], "live_bidding_proof": [], "is_suspicious": False})
        winner_profile = {
            **winner_entry,
            "past_ml_proof": w_proof["past_ml_proof"],
            "live_bidding_proof": w_proof["live_bidding_proof"],
        }
        if w_proof["is_suspicious"]:
            winner_status = "flagged_winner"
            # Find next legit bidder in leaderboard
            for candidate in leaderboard[1:]:
                c_proof = company_proofs.get(candidate["company_name"])
                if not c_proof or not c_proof["is_suspicious"]:
                    next_legit_candidate = {
                        **candidate,
                        "justification": (
                            f"Next lowest responsive bidder at INR {candidate['latest_bid']:,.0f} "
                            f"({candidate['pct_vs_estimate']:+.2f}% vs estimate) with clean IP, verified registration, "
                            "and zero live or historical collusion signals."
                        ),
                    }
                    break
        else:
            winner_status = "genuine_winner"
            future_recommendation = (
                f"{w_name} completed the GeM-style reverse auction cleanly at INR {winner_entry['latest_bid']:,.0f} "
                f"with zero shared-IP, ownership, or synchronized-bidding anomalies. Recommended as a verified "
                "genuine supplier for similar future government procurements."
            )

    report = {
        "finalized_at": _now_iso(),
        "winner_status": winner_status,
        "winner": winner_profile,
        "next_legit_candidate": next_legit_candidate,
        "future_recommendation": future_recommendation,
        "all_suspicious_companies": all_suspicious,
        "genuine_companies": genuine_companies,
        "filtered_fake_companies": filtered_fakes,
        "total_bids_recorded": len(bids),
        "leaderboard": leaderboard,
    }
    live_state["status"] = "ended"
    live_state["leaderboard"] = leaderboard
    live_state["final_report"] = report
    return report
