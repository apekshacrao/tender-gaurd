# Owner: Vishal | Module: Bidder Intelligence (Stage 6)
"""Phase 6.5/6.6: Human-readable explainability with identity and attribution caveats."""

from __future__ import annotations

from typing import Optional

from app.modules.bidder.intelligence.schemas import (
    BehavioralIndicator,
    EligibilityAssessment,
    EvidenceItem,
    IntelligenceExplanation,
    ModelAgreementSummary,
    ModelSignal,
    RelationshipObservation,
    SensitivityObservationSummary,
)


def build_intelligence_explanation(
    *,
    eligibility: EligibilityAssessment,
    ml_signals: list[ModelSignal],
    agreement: ModelAgreementSummary,
    behavioral_indicators: list[BehavioralIndicator],
    relationship_observations: list[RelationshipObservation],
    evidence_items: list[EvidenceItem],
) -> IntelligenceExplanation:
    """Construct transparent analyst explanations grounded exclusively in verified observations."""
    primary = next((s for s in ml_signals if s.model_name == "isolation_forest"), None)
    flagged_behaviors = [b for b in behavioral_indicators if b.is_flagged]

    # 1. Summary sentence
    if eligibility.is_placeholder:
        summary = (
            f"Source identifier '{eligibility.bidder_entity_key}' was classified as an excluded placeholder "
            f"({eligibility.placeholder_reason}); behavioural intelligence is restricted because aggregated records may span unrelated bidders."
        )
    elif primary and primary.signal_state == "available" and primary.is_anomaly:
        summary = (
            f"Primary Isolation Forest ({primary.model_version}) identified a statistically unusual behavioural profile "
            f"(score={primary.anomaly_score} vs cutoff={primary.threshold}), alongside {len(flagged_behaviors)} flagged "
            f"behavioural indicator(s) and {len(relationship_observations)} relationship observation(s). "
            "This reflects statistical deviation for analyst review, not proof of misconduct."
        )
    else:
        summary = (
            f"Profile evaluated with {len(flagged_behaviors)} flagged behavioural indicator(s) and "
            f"{len(relationship_observations)} relationship observation(s); primary Isolation Forest signal "
            f"did not exceed its anomaly cutoff ({agreement.consensus_note})."
        )

    # 2. Ranked key indicators
    severity_rank = {"elevated": 0, "moderate": 1, "low": 2, "info": 3}
    ranked_ev = sorted(
        [e for e in evidence_items if e.evidence_category in {"statistical_anomaly", "behavioural_indicator", "relationship_indicator"} and e.severity != "info"],
        key=lambda e: severity_rank.get(e.severity, 9),
    )
    key_indicators = [f"[{e.severity.upper()}] {e.title}: {e.description}" for e in ranked_ev[:6]]
    if not key_indicators:
        key_indicators = ["No statistical or behavioural indicators exceeded Stage 3 elevated thresholds."]

    # 3. Supporting observations derived directly from aggregated evidence_items (no independent invention)
    supporting = [
        e.description
        for e in evidence_items
        if e.evidence_category in {"behavioural_indicator", "relationship_indicator"}
        and (e.severity != "info" or e.evidence_category == "relationship_indicator")
    ][:6]
    if not supporting:
        supporting = ["All observed participation volume and concentration evidence items lie within typical Stage 3 peer ranges."]

    # 4. Identity confidence explanation
    if eligibility.is_verified_cin_entity:
        id_exp = (
            f"Verified legal identity: matched to MCA CIN '{eligibility.verified_cin}'. "
            "Corporate registry metadata applies to this entity, though director names are absent in source data."
        )
    elif eligibility.entity_resolution_status == "needs_review":
        id_exp = (
            f"Uncertain legal identity ('needs_review'): candidate CIN '{eligibility.candidate_cin_unverified}' is isolated "
            "and NOT treated as verified. Findings describe the source bidder profile pending manual identity confirmation."
        )
    else:
        id_exp = (
            "Unresolved legal entity identity ('unresolved'): 96.86% of Stage 3 bidder profiles lack verified CIN linkage. "
            "Findings strictly apply to the normalized source bidder text rather than a verified legal company."
        )

    # 5. Completeness & Model summary
    comp_summary = (
        f"{eligibility.populated_feature_count}/{eligibility.total_primary_features} primary features populated "
        f"(completeness={eligibility.data_completeness:.1%}); losing-bidder identities, competitive bid spreads, "
        "director names, and verified currency units remain absent from tenders_aoc."
    )
    model_summary = (
        f"Available models: {', '.join(agreement.available_models) or 'none'}. "
        f"Flagged by: {', '.join(agreement.flagged_by) or 'none'}. {agreement.consensus_note}"
    )

    # 6. Transformed-space sensitivity observations (strictly non-causal)
    sensitivity: Optional[SensitivityObservationSummary] = None
    if primary and primary.feature_contributions:
        sensitivity = SensitivityObservationSummary(
            model_name=primary.model_name,
            model_version=primary.model_version,
            top_features=primary.feature_contributions[:5],
        )

    # 7. Practical analyst next steps
    next_steps = [
        "Verify legal entity registration and tax/GST identifiers independently if entity status is 'unresolved' or 'needs_review'.",
        "Inspect underlying Award-of-Contract tenders and verify whether monetary units across records are comparable.",
    ]
    if relationship_observations:
        next_steps.append("Review original procurement notices to verify whether shared organisation awards reflect legitimate rate contracts or specialization.")
    if flagged_behaviors:
        next_steps.append("Compare winning award patterns against official tender opening sheets outside tenders_aoc where full losing-bidder records exist.")

    limitations = list(eligibility.restrictions) + [
        "Unsupervised anomaly scores measure statistical rarity, NOT fraud or collusion probability.",
        "Losing bidder identities, bid-price spreads, and company director names are absent in Stage 3 data.",
        "Monetary currency metadata is unverified (100% null in sampled AOC records); financial magnitudes cannot be reliably compared cross-portal.",
    ]

    return IntelligenceExplanation(
        intelligence_summary=summary,
        key_indicators=key_indicators,
        supporting_observations=supporting,
        model_summary=model_summary,
        identity_confidence_explanation=id_exp,
        data_completeness_summary=comp_summary,
        sensitivity_observations=sensitivity,
        analyst_next_steps=next_steps,
        limitations=limitations,
    )
