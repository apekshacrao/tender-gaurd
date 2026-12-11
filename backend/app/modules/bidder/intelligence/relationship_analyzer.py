# Owner: Vishal | Module: Bidder Intelligence (Stage 6)
"""Phase 6.4: Supported network & relationship intelligence using bounded Parquet queries."""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Mapping, Optional

from app.modules.bidder.analytical_repository import AnalyticalBidderRepository
from app.modules.bidder.intelligence.eligibility import classify_placeholder_key
from app.modules.bidder.intelligence.schemas import RelationshipObservation

# Calibrated to Stage 3 `bidder_features.parquet`:
# - org_rotation_partner_count: p50=2, p90=10, p95=19, p99=56
# - graph_degree: p50=1, p90=19, p95=27, p99=50
# - graph_weighted_degree: p50=2, p90=15, p95=25, p99=71
# - connected_component_size: p50..p99 = 905,675 (normal giant component)
_ROTATION_PARTNER_P95 = 19
_ROTATION_PARTNER_P99 = 56
_WEIGHTED_DEGREE_P95 = 25.0


def _to_int_or_none(val: Any) -> Optional[int]:
    if val is None:
        return None
    try:
        f = float(val)
        return int(f) if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _to_float_or_none(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _parse_evidence(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {"value": parsed}
        except Exception:
            return {"raw": raw}
    return {}


def _obs_id(prefix: str, src: str, rel_type: str, target: str, evidence: Optional[dict[str, Any]] = None) -> str:
    ev_sig = json.dumps(evidence or {}, sort_keys=True)
    digest = hashlib.sha1(f"{prefix}|{src}|{rel_type}|{target}|{ev_sig}".encode("utf-8")).hexdigest()[:12]
    return f"rel_{digest}"


def _infer_related_status(related_key: Optional[str]) -> str:
    if not related_key:
        return "unresolved"
    txt = str(related_key).strip()
    is_placeholder, _ = classify_placeholder_key(txt)
    if is_placeholder:
        return "placeholder_unverified"
    if len(txt) in (6, 8, 21) and txt[:1].isalpha() and any(ch.isdigit() for ch in txt) and " " not in txt:
        return "resolved_or_cin_key"
    return "unresolved"


def analyze_bidder_relationships(
    bidder_id: str,
    feature_row: Mapping[str, Any],
    repo: AnalyticalBidderRepository,
    *,
    page: int = 1,
    page_size: int = 20,
    relationship_type: Optional[str] = None,
) -> tuple[list[RelationshipObservation], int, dict[str, Any]]:
    """Analyze bounded relationship edges and graph structural features safely.

    Enforces Section 3.4 & 9 prohibitions:
    - Does NOT reconstruct the 962,196-node NetworkX graph per request.
    - Does NOT infer shared ownership or directors from graph edges or shared organisations.
    """
    entity_key = str(feature_row.get("bidder_entity_key") or bidder_id.strip())
    entity_keys_upper = {bidder_id.strip().upper(), entity_key.upper()}
    if feature_row.get("matched_cin"):
        entity_keys_upper.add(str(feature_row["matched_cin"]).strip().upper())

    offset = max(0, (page - 1) * page_size)
    edges, total_edges = repo.list_bidder_relationships(
        bidder_id,
        dict(feature_row),
        offset=offset,
        limit=page_size,
        relationship_type=relationship_type,
    )

    observations: list[RelationshipObservation] = []

    # 1. Edge-level observations from relationship_edges.parquet (bounded page)
    for edge in edges:
        src = str(edge.get("source_entity") or "")
        dst = str(edge.get("target_entity") or "")
        related = dst if src.upper() in entity_keys_upper else src
        rel_type = str(edge.get("relationship_type") or "unknown")
        conf = _to_float_or_none(edge.get("confidence"))
        ev_dict = _parse_evidence(edge.get("evidence"))
        src_ds = f"stage3_features:relationship_edges ({edge.get('source_record') or 'unknown'})"

        related_is_placeholder, _ = classify_placeholder_key(related)
        related_status = _infer_related_status(related)

        if rel_type == "shared_registered_address":
            interp = (
                f"Shares exact cleaned MCA registered office address string with entity '{related}'."
                if not related_is_placeholder
                else "Linked by address string to a placeholder entity identifier."
            )
            limit_note = (
                "Shared registered addresses can indicate co-located/serviced business offices or chartered accountant "
                "addresses rather than hidden ownership or shared directors (director names are absent)."
            )
        elif rel_type == "similar_legal_name":
            interp = f"High normalized corporate name similarity with registered entity '{related}'."
            limit_note = (
                "Similar legal names are analytical review indicators only; unrelated companies often share "
                "regional or industry naming tokens."
            )
        elif rel_type == "shared_awarding_organisation":
            org = ev_dict.get("organisation") or "an awarding organisation"
            interp = f"Recurring winning awards within the same procuring organisation ({org}) alongside '{related}'."
            limit_note = (
                "Co-winning within an awarding organisation frequently reflects sector specialization and does NOT "
                "establish bid rotation or collusion (losing-bidder records are unavailable)."
            )
        else:
            interp = f"Observed '{rel_type}' structural link with '{related}'."
            limit_note = "Analytical co-occurrence indicator only; not proof of coordination or shared ownership."

        if related_is_placeholder:
            limit_note += " Related key matches a placeholder token and requires manual source verification."

        observations.append(
            RelationshipObservation(
                observation_id=_obs_id("edge", entity_key, rel_type, related, ev_dict),
                source_bidder_key=entity_key,
                related_entity_key=related or None,
                related_entity_resolution_status=related_status,
                relationship_type=rel_type,
                relationship_weight_or_confidence=conf,
                evidence=ev_dict,
                source_dataset=src_ds,
                interpretation=interp,
                limitations=limit_note,
            )
        )

    # 2. Profile-level graph structural summary observations (strictly grounded in bidder_features)
    rot_partners = _to_int_or_none(feature_row.get("org_rotation_partner_count"))
    g_deg = _to_int_or_none(feature_row.get("graph_degree"))
    g_wdeg = _to_float_or_none(feature_row.get("graph_weighted_degree"))
    comp_sz = _to_int_or_none(feature_row.get("connected_component_size"))

    if page == 1 and relationship_type is None:
        if rot_partners is not None and rot_partners >= _ROTATION_PARTNER_P95:
            ev_rot = {"org_rotation_partner_count": rot_partners, "p95_benchmark": _ROTATION_PARTNER_P95, "p99_benchmark": _ROTATION_PARTNER_P99}
            observations.append(
                RelationshipObservation(
                    observation_id=_obs_id("graph", entity_key, "co_winner_partner_breadth", str(rot_partners), ev_rot),
                    source_bidder_key=entity_key,
                    related_entity_key=None,
                    related_entity_resolution_status=None,
                    relationship_type="high_co_winner_partner_breadth",
                    relationship_weight_or_confidence=float(rot_partners),
                    evidence=ev_rot,
                    source_dataset="stage3_features:bidder_features",
                    interpretation=(
                        f"Co-occurs as an award recipient across shared organisations with {rot_partners:,} distinct peers "
                        f"(at or above Stage 3 p95={_ROTATION_PARTNER_P95})."
                    ),
                    limitations=(
                        "Derived solely from winning AOC awards inside shared organisations without losing bidder records; "
                        "does NOT establish bid rotation or market-sharing agreements."
                    ),
                )
            )
        if g_wdeg is not None and g_wdeg >= _WEIGHTED_DEGREE_P95:
            ev_wd = {"graph_degree": g_deg, "graph_weighted_degree": round(g_wdeg, 2), "p95_benchmark": _WEIGHTED_DEGREE_P95}
            observations.append(
                RelationshipObservation(
                    observation_id=_obs_id("graph", entity_key, "weighted_network_intensity", str(g_wdeg), ev_wd),
                    source_bidder_key=entity_key,
                    related_entity_key=None,
                    related_entity_resolution_status=None,
                    relationship_type="elevated_graph_weighted_degree",
                    relationship_weight_or_confidence=round(g_wdeg, 2),
                    evidence=ev_wd,
                    source_dataset="stage3_features:bidder_features",
                    interpretation=(
                        f"Elevated weighted edge sum in Stage 3 procurement graph "
                        f"(graph_weighted_degree={g_wdeg:.1f}, graph_degree={g_deg})."
                    ),
                    limitations="Weighted graph connectivity reflects repeated procurement participation volume, not misconduct.",
                )
            )

    summary_meta = {
        "graph_degree": g_deg,
        "graph_weighted_degree": round(g_wdeg, 2) if g_wdeg is not None else None,
        "connected_component_size": comp_sz,
        "org_rotation_partner_count": rot_partners,
        "total_relationship_edges": total_edges,
        "giant_component_note": (
            "Over 94% of graph nodes belong to the 905,675-node connected component; component size alone is non-anomalous."
        ),
    }
    return observations, total_edges, summary_meta
