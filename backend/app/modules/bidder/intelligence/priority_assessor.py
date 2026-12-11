# Owner: Vishal | Module: Bidder Intelligence (Stage 6.1 Calibrated)
"""Phase 6.6 / 6.1.4-6.1.5: Evidence-family calibrated human review-priority heuristic (NOT fraud probability)."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Mapping, Optional

from app.modules.bidder.intelligence.schemas import (
    BehavioralIndicator,
    EligibilityAssessment,
    InvestigationPriorityAssessment,
    ModelAgreementSummary,
    ModelSignal,
    PriorityFactorBreakdown,
    PriorityLevel,
    RelationshipObservation,
)

# Evidence-family definitions (sum = 100.0):
# - Family 1 (ML Statistical Anomaly, max 45.0): isolation_forest (0..35), correlated statistical_baseline
#   corroboration (+0..7 when IF flagged, else up to 18), experimental lof v1.1.0 (+0..3 cap).
# - Family 2 (Direct Observed Procurement Behaviour, max 30.0): deduplicated non-graph, non-financial
#   behavioural indicators with diminishing weights (1.0, 0.75, 0.50). Excludes graph_degree so graph stats
#   are never counted twice across Behaviour and Relationships.
# - Family 3 (Relationship & Structural Evidence, max 25.0): direct external relationship_edges (cap 18.0) +
#   derived bidder_features graph metrics (strictly capped at 7.0).
_DIRECT_BEHAVIOR_CODES = frozenset(
    {
        "AWARD_ACTIVITY_VOLUME",
        "ORGANISATION_CONCENTRATION",
        "CONSECUTIVE_ORG_WIN_STREAK",
    }
)
_EXTERNAL_EDGE_TYPES = frozenset(
    {
        "shared_registered_address",
        "similar_legal_name",
        "shared_awarding_organisation",
    }
)
_DERIVED_GRAPH_TYPES = frozenset(
    {
        "high_co_winner_partner_breadth",
        "elevated_graph_weighted_degree",
    }
)


@dataclass(frozen=True)
class PriorityWeights:
    """Calibrated evidence-family point caps (total = 100.0)."""

    family_ml_max: float = 45.0
    if_primary_max: float = 35.0
    stat_corroboration_cap: float = 7.0
    stat_standalone_max: float = 18.0
    lof_experimental_cap: float = 3.0

    family_behavior_max: float = 30.0

    family_relationship_max: float = 25.0
    external_edge_subcap: float = 18.0
    derived_graph_subcap: float = 7.0


def _finite_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def assess_investigation_priority(
    *,
    eligibility: EligibilityAssessment,
    ml_signals: list[ModelSignal],
    agreement: ModelAgreementSummary,
    behavioral_indicators: list[BehavioralIndicator],
    relationship_observations: list[RelationshipObservation],
    feature_row: Mapping[str, Any],
    weights: PriorityWeights = PriorityWeights(),
) -> InvestigationPriorityAssessment:
    """Compute a bounded, non-duplicative, qualification-aware review priority heuristic."""
    applied_restrictions = list(eligibility.restrictions)

    # Guard 1: Placeholders and insufficient-evidence profiles cannot trigger entity escalation
    if eligibility.eligibility_status == "excluded_placeholder":
        return InvestigationPriorityAssessment(
            investigation_priority="insufficient_data",
            priority_heuristic_score=0.0,
            priority_label_meaning="Excluded placeholder identifier; ineligible for entity-level investigation escalation.",
            formula_description="Heuristic bypassed for excluded_placeholder keys.",
            factor_breakdown=[],
            assigned_rationale=(
                f"Identifier '{eligibility.bidder_entity_key}' matches placeholder rules ({eligibility.placeholder_reason}); "
                "assigning 'insufficient_data' instead of escalating unrelated aggregated awards."
            ),
            applied_restrictions=applied_restrictions,
        )

    if eligibility.eligibility_status == "insufficient_evidence":
        return InvestigationPriorityAssessment(
            investigation_priority="insufficient_data",
            priority_heuristic_score=0.0,
            priority_label_meaning="Insufficient source features or valid model evidence to prioritize.",
            formula_description="Insufficient populated features for reliable priority triage.",
            factor_breakdown=[],
            assigned_rationale="Fewer than 5 primary features populated or both activity and primary ML evidence are absent.",
            applied_restrictions=applied_restrictions,
        )

    by_name = {s.model_name: s for s in ml_signals}
    p_sig = by_name.get("isolation_forest")
    s_sig = by_name.get("statistical_baseline")
    e_sig = by_name.get("lof")

    primary_available = bool(
        p_sig
        and p_sig.signal_state == "available"
        and p_sig.anomaly_score is not None
        and p_sig.threshold is not None
        and math.isfinite(float(p_sig.anomaly_score))
        and math.isfinite(float(p_sig.threshold))
    )
    stat_available = bool(
        s_sig
        and s_sig.signal_state == "available"
        and s_sig.anomaly_score is not None
        and s_sig.threshold is not None
        and math.isfinite(float(s_sig.anomaly_score))
        and math.isfinite(float(s_sig.threshold))
    )

    # Deduplicate direct Family 2 behavioural indicators by indicator_code
    seen_beh: dict[str, BehavioralIndicator] = {}
    for b in behavioral_indicators:
        if b.is_flagged and b.indicator_code in _DIRECT_BEHAVIOR_CODES:
            if b.indicator_code not in seen_beh:
                seen_beh[b.indicator_code] = b
    direct_beh_flagged = list(seen_beh.values())

    # Deduplicate Family 3 relationship observations by observation_id
    seen_rel: dict[str, RelationshipObservation] = {}
    for r in relationship_observations:
        if r.observation_id not in seen_rel:
            seen_rel[r.observation_id] = r
    dedup_rels = list(seen_rel.values())
    external_rels = [r for r in dedup_rels if r.relationship_type in _EXTERNAL_EDGE_TYPES]
    derived_graph_rels = [r for r in dedup_rels if r.relationship_type in _DERIVED_GRAPH_TYPES]

    if not primary_available and not stat_available and not direct_beh_flagged and not dedup_rels:
        return InvestigationPriorityAssessment(
            investigation_priority="insufficient_data",
            priority_heuristic_score=0.0,
            priority_label_meaning="Validated ML and behavioural evidence unavailable; missing data is not treated as normal.",
            formula_description="Missing validated signals cannot be equated with normal behaviour.",
            factor_breakdown=[],
            assigned_rationale="Primary and supporting ML signals unavailable with no corroborated behavioural or relationship indicators.",
            applied_restrictions=applied_restrictions,
        )

    total_val = _finite_float(feature_row.get("total_awarded_value"))
    is_zero_or_tiny_fin = total_val is not None and total_val <= 100.0
    if is_zero_or_tiny_fin:
        applied_restrictions.append(
            "Zero or portal-minimum financial value (<=100); IF/statistical scale flags damped per Stage 5.1 financial restriction."
        )

    factors: list[PriorityFactorBreakdown] = []

    # --- FAMILY 1: ML Statistical Anomaly Family (0 - 45 pts max) ---
    if_pts = 0.0
    if primary_available and p_sig and p_sig.anomaly_score is not None and p_sig.threshold is not None:
        ratio = p_sig.anomaly_score / max(p_sig.threshold, 1e-6)
        if p_sig.is_anomaly:
            excess = max(0.0, p_sig.anomaly_score - p_sig.threshold)
            if_pts = min(weights.if_primary_max, 24.0 + min(11.0, (excess / 0.15) * 11.0))
        elif ratio >= 0.85:
            if_pts = round(((ratio - 0.85) / 0.15) * 10.0, 2)

    st_pts = 0.0
    if stat_available and s_sig and s_sig.anomaly_score is not None and s_sig.threshold is not None and s_sig.is_anomaly:
        excess = max(0.0, s_sig.anomaly_score - s_sig.threshold)
        if primary_available and p_sig and p_sig.is_anomaly:
            # Correlation dampening (IF vs Stat Spearman r=0.8488): cap Stat corroboration increment at 7.0 pts
            st_pts = min(weights.stat_corroboration_cap, 4.0 + min(3.0, (excess / 4.0) * 3.0))
        else:
            st_pts = min(weights.stat_standalone_max, 11.0 + min(7.0, (excess / 4.0) * 7.0))

    lof_pts = 0.0
    if e_sig and e_sig.signal_state == "experimental" and e_sig.is_anomaly:
        lof_pts = weights.lof_experimental_cap

    f1_total = round(min(weights.family_ml_max, max(0.0, if_pts + st_pts + lof_pts)), 2)
    f1_rationale = (
        f"IF={round(if_pts, 2)}/{weights.if_primary_max} "
        f"+ StatCorroboration={round(st_pts, 2)} "
        f"+ ExperimentalLOF={round(lof_pts, 2)}/{weights.lof_experimental_cap} "
        "(correlation-dampened for r=0.8488 IF/Stat overlap)."
    )
    factors.append(
        PriorityFactorBreakdown(
            dimension="family_1_ml_statistical_anomalies",
            raw_points=f1_total,
            max_points=weights.family_ml_max,
            weight_pct=weights.family_ml_max,
            rationale=f1_rationale,
        )
    )

    # --- FAMILY 2: Direct Observed Procurement Behaviour (0 - 30 pts max, no graph_degree overlap) ---
    beh_raw_scores: list[float] = []
    for b in direct_beh_flagged:
        if b.severity == "elevated":
            beh_raw_scores.append(14.0)
        elif b.severity == "moderate":
            beh_raw_scores.append(9.5)
        else:
            beh_raw_scores.append(5.0)
    beh_raw_scores.sort(reverse=True)
    diminish = (1.0, 0.75, 0.50)
    f2_raw = sum(val * (diminish[idx] if idx < len(diminish) else 0.25) for idx, val in enumerate(beh_raw_scores))
    f2_total = round(min(weights.family_behavior_max, max(0.0, f2_raw)), 2)
    f2_rationale = (
        f"{len(direct_beh_flagged)} distinct direct behavioural indicator(s) with diminishing weights "
        f"({', '.join(b.indicator_code for b in direct_beh_flagged)}); excludes graph_degree to prevent cross-family double counting."
        if direct_beh_flagged
        else "No non-financial direct behavioural indicators exceeded Stage 3 benchmarks."
    )
    factors.append(
        PriorityFactorBreakdown(
            dimension="family_2_direct_procurement_behavior",
            raw_points=f2_total,
            max_points=weights.family_behavior_max,
            weight_pct=weights.family_behavior_max,
            rationale=f2_rationale,
        )
    )

    # --- FAMILY 3: Relationship & Structural Evidence (0 - 25 pts max) ---
    # Separates genuine external relationship_edges (sub-cap 18) from derived bidder_features graph metrics (sub-cap 7)
    edge_scores: list[float] = []
    for r in external_rels:
        if r.relationship_type == "shared_registered_address":
            edge_scores.append(9.0)
        elif r.relationship_type == "similar_legal_name":
            edge_scores.append(8.0)
        else:
            edge_scores.append(5.0)
    edge_scores.sort(reverse=True)
    edge_sum = 0.0
    for idx, sc in enumerate(edge_scores):
        edge_sum += sc if idx == 0 else min(2.5, sc * 0.4)
    edge_sub = min(weights.external_edge_subcap, edge_sum)

    graph_sum = 0.0
    for r in derived_graph_rels:
        graph_sum += 4.0 if r.relationship_type == "high_co_winner_partner_breadth" else 3.0
    graph_sub = min(weights.derived_graph_subcap, graph_sum)

    f3_total = round(min(weights.family_relationship_max, max(0.0, edge_sub + graph_sub)), 2)
    f3_rationale = (
        f"External relationship edges={round(edge_sub, 2)}/{weights.external_edge_subcap} ({len(external_rels)} edge(s)), "
        f"derived graph metrics={round(graph_sub, 2)}/{weights.derived_graph_subcap} ({len(derived_graph_rels)} metric(s))."
    )
    factors.append(
        PriorityFactorBreakdown(
            dimension="family_3_relationship_network_evidence",
            raw_points=f3_total,
            max_points=weights.family_relationship_max,
            weight_pct=weights.family_relationship_max,
            rationale=f3_rationale,
        )
    )

    raw_total = round(min(100.0, max(0.0, f1_total + f2_total + f3_total)), 2)

    # Guard: Uncorroborated portal 0/<=100 financial outliers cannot escalate
    if is_zero_or_tiny_fin and not direct_beh_flagged and not external_rels:
        raw_total = round(min(raw_total, 24.0), 2)

    # Distinct evidence-family corroboration count (require genuinely distinct evidence beyond derived ML)
    active_families = int(f1_total >= 15.0) + int(f2_total > 0.0) + int(edge_sub > 0.0)
    if derived_graph_rels and not direct_beh_flagged and edge_sub == 0.0:
        # Derived graph metrics from bidder_features alone do not count as independent non-ML family corroboration
        corroborated_non_ml = False
    else:
        corroborated_non_ml = bool(direct_beh_flagged or external_rels)

    primary_flagged = bool(primary_available and p_sig and p_sig.is_anomaly)
    if agreement.status == "experimental_only" and not corroborated_non_ml:
        level: PriorityLevel = "low"
        raw_total = round(min(raw_total, 15.0), 2)
        meaning = "Experimental LOF v1.1.0 signal only without primary or behavioural corroboration."
    elif raw_total >= 65.0 and primary_flagged and active_families >= 2 and corroborated_non_ml:
        level = "high"
        meaning = "High analytical investigation priority: corroborated multi-family deviation warranting human review (NOT proof of misconduct)."
    elif raw_total >= 42.0:
        level = "elevated"
        meaning = "Elevated review priority: substantial multi-indicator or primary statistical deviation warranting analyst review."
    elif raw_total >= 20.0:
        level = "moderate"
        meaning = "Moderate review priority: partial statistical anomaly or isolated elevated behavioural indicator."
    else:
        level = "low"
        meaning = "Low review priority: within typical peer expectations or minor uncorroborated variation."

    rationale_parts = [f"Heuristic score={raw_total}/100 ({level}; active_independent_families={active_families}). {agreement.consensus_note}"]
    if direct_beh_flagged:
        rationale_parts.append(f"Corroborated by {len(direct_beh_flagged)} direct behavioural indicator(s).")
    if external_rels:
        rationale_parts.append(f"Supported by {len(external_rels)} external relationship edge(s).")
    if not eligibility.is_verified_cin_entity:
        rationale_parts.append(f"Identity status is '{eligibility.entity_resolution_status}'; priority applies to source profile only.")

    return InvestigationPriorityAssessment(
        investigation_priority=level,
        priority_heuristic_score=raw_total,
        priority_label_meaning=meaning,
        formula_description=(
            f"3 Non-Overlapping Evidence Families (100.0 max): "
            f"Family 1 ML Anomaly ({weights.family_ml_max}: IF {weights.if_primary_max} + StatCorroboration {weights.stat_corroboration_cap} + LOF {weights.lof_experimental_cap}) + "
            f"Family 2 Direct Behaviour ({weights.family_behavior_max}, diminishing, no graph_degree overlap) + "
            f"Family 3 Relationships ({weights.family_relationship_max}: External Edges {weights.external_edge_subcap} + Derived Graph {weights.derived_graph_subcap})."
        ),
        factor_breakdown=factors,
        assigned_rationale=" ".join(rationale_parts),
        applied_restrictions=applied_restrictions,
    )
