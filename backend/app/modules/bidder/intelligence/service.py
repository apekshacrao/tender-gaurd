# Owner: Vishal | Module: Bidder Intelligence (Stage 6)
"""Phase 6.7 / H: Unified Bidder Intelligence Service orchestrating Stage 6 components."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Optional

from app.modules.bidder.analytical_repository import AnalyticalBidderRepository
from app.modules.bidder.intelligence.behavior_analyzer import analyze_bidder_behavior
from app.modules.bidder.intelligence.eligibility import assess_bidder_eligibility
from app.modules.bidder.intelligence.evidence_aggregator import aggregate_evidence
from app.modules.bidder.intelligence.explainability import build_intelligence_explanation
from app.modules.bidder.intelligence.feature_index import BidderFeatureIndex
from app.modules.bidder.intelligence.priority_assessor import assess_investigation_priority
from app.modules.bidder.intelligence.relationship_analyzer import analyze_bidder_relationships
from app.modules.bidder.intelligence.schemas import (
    BehavioralAnalysisResponse,
    BidderIntelligenceResponse,
    EvidenceItem,
    IntelligenceOverviewResponse,
    InvestigationPriorityAssessment,
    RelationshipIntelligenceResponse,
)
from app.modules.bidder.intelligence.signal_service import (
    PERMITTED_MODEL_SPECS,
    ValidatedMLSignalService,
)
from app.modules.bidder.ml.inference import load_model
from app.modules.bidder.ml.registry import ModelRegistry
from app.modules.company.service import DataUnavailableException
from app.modules.procurement.parquet_store import AnalyticalDataPaths
from app.shared.exceptions import BadRequestException, NotFoundException
from app.shared.schemas import PaginatedResponse


class BidderIntelligenceService:
    """Orchestrates identity eligibility, Stage 5.1 ML signals, behaviour, relationships, evidence, and priority."""

    def __init__(
        self,
        *,
        paths: Optional[AnalyticalDataPaths] = None,
        repo: Optional[AnalyticalBidderRepository] = None,
        registry: Optional[ModelRegistry] = None,
        signal_service: Optional[ValidatedMLSignalService] = None,
    ) -> None:
        self.paths = paths or AnalyticalDataPaths.from_settings()
        self.repo = repo or AnalyticalBidderRepository(self.paths)
        self.registry = registry or ModelRegistry()
        self.signal_service = signal_service or ValidatedMLSignalService(self.registry)
        self.feature_index = BidderFeatureIndex(self.paths)

    def _require_bidder_row(self, bidder_id: str) -> dict[str, Any]:
        if not self.repo.features_available():
            raise DataUnavailableException("Bidder analytical feature dataset is not currently available")
        cleaned = bidder_id.strip()
        if not cleaned or len(cleaned) > 255:
            raise BadRequestException("Invalid bidder identifier")
        # Try fingerprint-verified SQLite index first (~1ms), automatically falling back to Parquet scan if missing/stale
        row = self.feature_index.lookup(cleaned)
        if row is None:
            row = self.repo.get_bidder_feature_row(cleaned)
        if not row:
            raise NotFoundException(f"Bidder '{cleaned}' was not found")
        return row

    def _has_valid_primary_artifact(self) -> bool:
        try:
            load_model("isolation_forest", "v1.0.0", registry=self.registry)
            return True
        except Exception:
            return False

    def _sample_award_ids(self, bidder_id: str, feature_row: dict[str, Any], limit: int = 5) -> list[str]:
        if not self.repo.awards_reader.is_available():
            return []
        try:
            return self.repo.sample_bidder_award_ids(bidder_id, feature_row, limit=limit)
        except Exception:
            return []

    def get_bidder_intelligence(
        self,
        bidder_id: str,
        *,
        rel_page_size: int = 20,
        include_sample_awards: bool = True,
    ) -> BidderIntelligenceResponse:
        row = self._require_bidder_row(bidder_id)
        pre_elig = assess_bidder_eligibility(row, has_valid_primary_signal=True)

        signals, agreement = self.signal_service.score_bidder_models(
            row,
            entity_resolution_status=pre_elig.entity_resolution_status,
        )
        primary_sig = next((s for s in signals if s.model_name == "isolation_forest"), None)
        has_valid_primary = bool(primary_sig and primary_sig.signal_state == "available")

        eligibility = assess_bidder_eligibility(row, has_valid_primary_signal=has_valid_primary)
        behavioral_indicators = analyze_bidder_behavior(row)
        relationship_obs, _, _ = analyze_bidder_relationships(
            bidder_id,
            row,
            self.repo,
            page=1,
            page_size=rel_page_size,
        )
        award_ids = self._sample_award_ids(bidder_id, row, limit=5) if include_sample_awards else []

        evidence_items = aggregate_evidence(
            eligibility=eligibility,
            ml_signals=signals,
            behavioral_indicators=behavioral_indicators,
            relationship_observations=relationship_obs,
            feature_row=row,
            sample_award_ids=award_ids,
        )
        explanation = build_intelligence_explanation(
            eligibility=eligibility,
            ml_signals=signals,
            agreement=agreement,
            behavioral_indicators=behavioral_indicators,
            relationship_observations=relationship_obs,
            evidence_items=evidence_items,
        )
        priority = assess_investigation_priority(
            eligibility=eligibility,
            ml_signals=signals,
            agreement=agreement,
            behavioral_indicators=behavioral_indicators,
            relationship_observations=relationship_obs,
            feature_row=row,
        )

        provenance = {
            s.model_name: {
                "version": s.model_version,
                "role": s.role,
                "signal_state": s.signal_state,
                "model_status": s.model_status,
                "feature_schema_version": s.feature_schema_version,
            }
            for s in signals
        }

        return BidderIntelligenceResponse(
            bidder_id=eligibility.bidder_entity_key,
            bidder_display_name=eligibility.bidder_display_name,
            entity_resolution_status=eligibility.entity_resolution_status,
            eligibility=eligibility,
            intelligence_summary=explanation.intelligence_summary,
            ml_signals=signals,
            model_agreement=agreement,
            behavioral_indicators=behavioral_indicators,
            relationship_observations=relationship_obs,
            evidence_items=evidence_items,
            explanation=explanation,
            priority_assessment=priority,
            data_completeness=eligibility.data_completeness,
            model_provenance=provenance,
            limitations=explanation.limitations,
            generated_at=datetime.now(timezone.utc).isoformat(),
        )

    def list_bidder_evidence(
        self,
        bidder_id: str,
        *,
        page: int = 1,
        page_size: int = 20,
        category: Optional[str] = None,
        severity: Optional[str] = None,
    ) -> PaginatedResponse[EvidenceItem]:
        full = self.get_bidder_intelligence(bidder_id)
        items = full.evidence_items
        if category:
            items = [i for i in items if i.evidence_category == category]
        if severity:
            items = [i for i in items if i.severity == severity]
        total = len(items)
        start = max(0, (page - 1) * page_size)
        return PaginatedResponse(
            items=items[start : start + page_size],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_bidder_behavior(self, bidder_id: str) -> BehavioralAnalysisResponse:
        row = self._require_bidder_row(bidder_id)
        elig = assess_bidder_eligibility(row, has_valid_primary_signal=self._has_valid_primary_artifact())
        indicators = analyze_bidder_behavior(row)
        return BehavioralAnalysisResponse(
            bidder_id=elig.bidder_entity_key,
            entity_resolution_status=elig.entity_resolution_status,
            eligibility_status=elig.eligibility_status,
            financial_units_verified=False,
            indicators=indicators,
            limitations=elig.restrictions + [
                "Behavioural indicators reflect Stage 3 winning AOC records only without losing-bidder visibility.",
                "Monetary units are unverified (100% null currency metadata in sampled AOC records).",
            ],
            generated_at=datetime.now(timezone.utc).isoformat(),
        )

    def get_bidder_relationships_intelligence(
        self,
        bidder_id: str,
        *,
        page: int = 1,
        page_size: int = 20,
        relationship_type: Optional[str] = None,
    ) -> RelationshipIntelligenceResponse:
        row = self._require_bidder_row(bidder_id)
        elig = assess_bidder_eligibility(row, has_valid_primary_signal=self._has_valid_primary_artifact())
        obs, total_edges, meta = analyze_bidder_relationships(
            bidder_id,
            row,
            self.repo,
            page=page,
            page_size=page_size,
            relationship_type=relationship_type,
        )
        return RelationshipIntelligenceResponse(
            bidder_id=elig.bidder_entity_key,
            entity_resolution_status=elig.entity_resolution_status,
            eligibility_status=elig.eligibility_status,
            graph_degree=meta["graph_degree"],
            graph_weighted_degree=meta["graph_weighted_degree"],
            connected_component_size=meta["connected_component_size"],
            org_rotation_partner_count=meta["org_rotation_partner_count"],
            observations=obs,
            total_relationship_edges=total_edges,
            page=page,
            page_size=page_size,
            limitations=elig.restrictions + [
                meta["giant_component_note"],
                "Director identities are absent in registered_companies.csv; shared directors and corporate ownership are NOT inferred.",
            ],
            generated_at=datetime.now(timezone.utc).isoformat(),
        )

    def get_bidder_priority(self, bidder_id: str) -> InvestigationPriorityAssessment:
        return self.get_bidder_intelligence(bidder_id, include_sample_awards=False).priority_assessment

    def get_overview(self) -> IntelligenceOverviewResponse:
        """Return aggregate Stage 5.1/6 metadata & readiness statistics in O(1) without full-table rescoring."""
        if not self.repo.features_available():
            raise DataUnavailableException("Bidder analytical feature dataset is not currently available")

        total_rows = self.repo.features_reader.total_rows()
        audit_file = self.paths.data_root / "ml" / "stage5" / "stage5_1_closure_audit.json"
        audit_data: dict[str, Any] = {}
        if audit_file.exists():
            try:
                audit_data = json.loads(audit_file.read_text(encoding="utf-8"))
            except Exception:
                audit_data = {}

        reg_info = self.registry.list_models()
        permitted: dict[str, dict[str, Any]] = {}
        for spec in PERMITTED_MODEL_SPECS:
            versions = reg_info.get("models", {}).get(spec.model_name, {})
            ver_present = spec.permitted_version in versions
            permitted[spec.model_name] = {
                "permitted_version": spec.permitted_version,
                "role": spec.role,
                "artifact_registered": ver_present,
                "metadata": versions.get(spec.permitted_version, {}),
            }

        id_audit = audit_data.get("identity_reliability_audit", {})
        subgroups = id_audit.get("subgroups", {})
        res_breakdown = {k: int(v.get("count", 0)) for k, v in subgroups.items() if isinstance(v, dict)}
        cmp_summary = audit_data.get("threshold_and_comparison_audit", {}).get("cross_model_comparison_3pct", {})

        return IntelligenceOverviewResponse(
            dataset_rows=total_rows,
            entity_resolution_breakdown=res_breakdown,
            permitted_models=permitted,
            restricted_legacy_models=["lof:v1.0.0"],
            cross_model_summary=cmp_summary,
            placeholder_profiles_identified=int(id_audit.get("placeholder_or_non_alpha_key_count", 0)),
            stage6_restrictions=[
                "Primary ML signal: isolation_forest:v1.0.0; statistical_baseline:v1.0.0 is supporting benchmark; lof:v1.1.0 is experimental secondary ONLY; lof:v1.0.0 is blocked.",
                "Unresolved and needs_review profiles are never elevated to verified corporate identities.",
                "Financial units in tenders_aoc are unverified (currency column 100% null); zero/<=100 values are not treated as suspicious.",
                "Outputs represent human review priority and statistical deviation ONLY — never fraud or collusion probabilities.",
            ],
            generated_at=datetime.now(timezone.utc).isoformat(),
        )
