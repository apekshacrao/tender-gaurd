# Owner: Shared | Module: Bidding Integrity
"""Post-bidding decision and downloadable CSV report."""

from __future__ import annotations

import csv
import io


def decide(replay_result: dict, background: dict[str, dict], shared_ip_companies: set[str]) -> dict:
    """Winner = final leader. Flagged if below bound, adverse news, or shared IP."""
    winner = replay_result.get("final_leader")
    companies = replay_result.get("companies", {})
    reasons: list[str] = []
    flagged = False
    for name, info in companies.items():
        why = []
        if info.get("below_bound"):
            why.append("suspicion score fell below lower bound")
        if name in shared_ip_companies:
            why.append("shares an IP address with another bidder")
        bg = background.get(name, {})
        if bg.get("verdict") == "adverse_news_found":
            why.append("adverse public news found")
        info["flag_reasons"] = why
    if winner and companies.get(winner, {}).get("flag_reasons"):
        flagged = True
        reasons = companies[winner]["flag_reasons"]
    return {
        "winner": winner,
        "winner_flagged": flagged,
        "winner_reasons": reasons,
        "verdict": "suspicious_winner" if flagged else "genuine_winner" if winner else "no_result",
        "companies": companies,
    }


def to_csv(decision: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["company", "score", "below_bound", "is_winner", "flag_reasons", "signals"])
    for name, info in decision["companies"].items():
        w.writerow([
            name, info["score"], info["below_bound"], name == decision["winner"],
            "; ".join(info.get("flag_reasons", [])),
            " | ".join(f"{s['kind']}@{s['sequence_order']}: {s['detail']}" for s in info["signals"]),
        ])
    w.writerow([])
    w.writerow(["overall_verdict", decision["verdict"], "winner", decision["winner"]])
    return buf.getvalue()
