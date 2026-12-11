# Owner: Vishal | Module: Bidder Intelligence (Stage 6)
"""Phase 6.5: Traceable, category-separated evidence aggregation without duplicates or fabricated provenance."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from typing import Any, Mapping, Optional

from app.modules.bidder.intelligence.schemas import (
    BehavioralIndicator,
    EligibilityAssessment,
    EvidenceCategory,
    EvidenceItem,
    ModelSignal,
    RelationshipObservation,
)


def _ev_id(bidder_key: str, category: str, indicator_code: str) -> str:
    digest = hashlib.sha1(f"{bidder_key}|{category}|{indicator_code}".encode("utf-8")).hexdigest()[:12]
    return f"ev_{digest}"


def aggregate_evidence(
    *,
    eligibility: EligibilityAssessment,
    ml_signals: list[ModelSignal],
    behavioral_indicators: list[BehavioralIndicator],
    relationship_observations: list[RelationshipObservation],
    feature_row: Mapping[str, Any],
    sample_award_ids: Optional[list[str]] = None,
) -> list[EvidenceItem]:
    """Combine verified observations, model outputs, identity bounds, and missing-data notes."""
    now_iso = datetime.now(timezone.utc).isoformat()
    key = eligibility.bidder_entity_key
    res_status = eligibility.entity_resolution_status
    award_ids = list(sample_award_ids or [])

    items: list[EvidenceItem] = []
    seen_index: dict[str, int] = {}

    def _add(
        *,
        category: EvidenceCategory,
        indicator_code: str,
        title: str,
        description: str,
        severity: str,
        source_dataset: str,
        limitations: str,
        observed_value: Any = None,
        reference_value: Any = None,
        source_feature: Optional[str] = None,
        model_name: Optional[str] = None,
        model_version: Optional[str] = None,
        confidence_label: str = "moderate",
        record_ids: Optional[list[str]] = None,
    ) -> None:
        eid = _ev_id(key, category, indicator_code)
        new_recs = list(record_ids or [])
        if eid in seen_index:
            # Merge supporting source record IDs rather than dropping provenance on collision
            existing = items[seen_index[eid]]
            merged_recs = list(dict.fromkeys(existing.source_record_ids + new_recs))
            items[seen_index[eid]] = existing.model_copy(update={"source_record_ids": merged_recs})
            return
        seen_index[eid] = len(items)
        items.append(
            EvidenceItem(
                evidence_id=eid,
                bidder_entity_key=key,
                evidence_category=category,
                indicator_code=indicator_code,
                title=title,
                description=description,
                observed_value=observed_value,
                reference_value=reference_value,
                severity=severity,  # type: ignore[arg-type]
                source_dataset=source_dataset,
                source_feature=source_feature,
                source_record_ids=new_recs,
                model_name=model_name,
                model_version=model_version,
                entity_resolution_status=res_status,
                confidence_label=confidence_label,  # type: ignore[arg-type]
                limitations=limitations,
                created_at=now_iso,
            )
        )

    # 1. Identity & Eligibility Evidence
    if eligibility.is_placeholder:
        _add(
            category="data_quality_issue",
            indicator_code="IDENTITY_PLACEHOLDER_KEY",
            title="Placeholder Bidder Identifier",
            description=(
                f"Source identifier '{key}' matched placeholder filter ({eligibility.placeholder_reason}); "
                "records likely represent unstandardized portal text rather than one vendor."
            ),
            observed_value=key,
            severity="moderate",
            source_dataset="stage3_features:bidder_features",
            source_feature="bidder_entity_key",
            confidence_label="high",
            limitations="Profile excluded from high-priority legal entity alerts without discarding raw source data.",
        )
    elif res_status == "resolved":
        _add(
            category="observed_fact",
            indicator_code="IDENTITY_VERIFIED_CIN",
            title="Verified MCA Registered Company Match",
            description=f"Bidder profile matched confirmed CIN '{eligibility.verified_cin}'.",
            observed_value=eligibility.verified_cin,
            severity="info",
            source_dataset="stage3_features:bidder_features",
            source_feature="bidder_entity_key, matched_cin",
            confidence_label="high",
            limitations="MCA registered_companies.csv does not include director names.",
        )
    elif res_status == "needs_review":
        _add(
            category="identity_uncertainty",
            indicator_code="IDENTITY_NEEDS_REVIEW",
            title="Unverified Candidate CIN (Needs Review)",
            description=(
                "Entity matched ambiguously to a candidate MCA company; legal identity has NOT been verified."
            ),
            observed_value=eligibility.candidate_cin_unverified,
            severity="low",
            source_dataset="stage3_features:bidder_features",
            source_feature="bidder_entity_key, matched_cin",
            confidence_label="uncertain",
            limitations="Candidate CIN must not be treated as confirmed ownership or legal attribution.",
        )
    else:
        _add(
            category="identity_uncertainty",
            indicator_code="IDENTITY_UNRESOLVED_SOURCE_STRING",
            title="Unresolved Legal Entity Identity",
            description=(
                "Bidder entity has no verified MCA CIN; analysis applies only to the normalized source bidder string."
            ),
            observed_value=key,
            severity="low",
            source_dataset="stage3_features:bidder_features",
            source_feature="bidder_entity_key",
            confidence_label="uncertain",
            limitations="Multiple unmerged source spellings could belong to the same underlying firm or distinct sole proprietors.",
        )

    # 2. ML Signals (preserving model provenance and distinguishing experimental / missing states)
    for sig in ml_signals:
        if sig.signal_state in ("unavailable", "invalid", "restricted"):
            _add(
                category="missing_evidence",
                indicator_code=f"ML_SIGNAL_{sig.model_name.upper()}_{sig.signal_state.upper()}",
                title=f"{sig.model_name} Signal {sig.signal_state.title()}",
                description="; ".join(sig.notes) or f"Signal for {sig.model_name}:{sig.model_version} is {sig.signal_state}.",
                severity="info",
                source_dataset="stage5_registry:bidder_intelligence",
                model_name=sig.model_name,
                model_version=sig.model_version,
                confidence_label="uncertain",
                limitations="Missing or invalid model predictions are never coerced to zero or normal behaviour.",
            )
            continue

        conf_lbl = "low" if sig.role == "experimental_secondary" else ("high" if sig.role == "primary" else "moderate")
        sev = "info"
        if sig.is_anomaly:
            sev = "elevated" if sig.role == "primary" else ("moderate" if sig.role == "supporting" else "low")
        status_word = "flagged unusual feature profile" if sig.is_anomaly else "within normal peer cutoff"
        _add(
            category="statistical_anomaly",
            indicator_code=f"ML_SIGNAL_{sig.model_name.upper()}",
            title=f"{sig.model_name} ({sig.model_version}) Assessment",
            description=(
                f"{sig.model_name} ({sig.role.replace('_', ' ')}) {status_word}: "
                f"score={sig.anomaly_score}, threshold={sig.threshold}."
            ),
            observed_value=sig.anomaly_score,
            reference_value=sig.threshold,
            severity=sev,
            source_dataset=f"stage5_model:{sig.model_name}:{sig.model_version}",
            source_feature=",".join(
                c.get("feature_name", "") for c in sig.feature_contributions[:3] if isinstance(c, dict)
            ) or None,
            model_name=sig.model_name,
            model_version=sig.model_version,
            confidence_label=conf_lbl,
            limitations=(
                "Measures statistical deviation from Stage 3 peers; NOT fraud probability or proof of collusion."
                + (" Experimental local-density model with moderate seed stability." if sig.role == "experimental_secondary" else "")
            ),
        )

    # 3. Behavioral Indicators
    for ind in behavioral_indicators:
        cat: EvidenceCategory = (
            "missing_evidence"
            if ind.indicator_code.endswith("_MISSING")
            else ("data_quality_issue" if ind.indicator_code == "FINANCIAL_ZERO_OR_SMALL_CONVENTION" else "behavioural_indicator")
        )
        _add(
            category=cat,
            indicator_code=f"BEHAV_{ind.indicator_code}",
            title=ind.indicator_name,
            description=ind.interpretation,
            observed_value=ind.observed_value,
            reference_value=ind.reference_benchmark,
            severity=ind.severity,
            source_dataset=ind.source_dataset,
            source_feature=ind.source_feature,
            record_ids=award_ids[:5] if ind.dimension == "award_activity" else [],
            confidence_label="low" if ind.dimension == "financial_observations" else "moderate",
            limitations=ind.limitations,
        )

    # 4. Relationship Observations
    for rel in relationship_observations:
        _add(
            category="relationship_indicator",
            indicator_code=f"REL_{rel.observation_id}",
            title=f"Relationship: {rel.relationship_type.replace('_', ' ')}",
            description=rel.interpretation,
            observed_value=rel.related_entity_key or rel.evidence,
            reference_value=rel.relationship_weight_or_confidence,
            severity="moderate" if rel.relationship_type in {"shared_registered_address", "high_co_winner_partner_breadth"} else "low",
            source_dataset=rel.source_dataset,
            source_feature=rel.relationship_type,
            confidence_label="low" if rel.related_entity_resolution_status == "placeholder_unverified" else "moderate",
            limitations=rel.limitations,
        )

    # 5. Missing AOC / Source-Data Coverage Transparency
    if feature_row.get("historical_award_rate") is None:
        _add(
            category="missing_evidence",
            indicator_code="SOURCE_NO_LOSING_BIDDERS",
            title="Losing-Bidder Denominator Unavailable",
            description="historical_award_rate and true bid spreads are unavailable in AOC-only Stage 3 source records.",
            severity="info",
            source_dataset="stage3_features:bidder_features",
            source_feature="historical_award_rate, low_bid_count_share",
            confidence_label="high",
            limitations="Win rates, bid suppression, and price-spread coordination cannot be established from winning AOC data alone.",
        )

    return items
