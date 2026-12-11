# Owner: Vishal | Module: Bidder Intelligence (Stage 6)
"""Pydantic contracts for Stage 6 bidder eligibility, ML signals, evidence, explainability, and review priority."""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

EligibilityStatus = Literal[
    "eligible",
    "eligible_with_restrictions",
    "limited_data",
    "excluded_placeholder",
    "insufficient_evidence",
]

ModelSignalState = Literal[
    "available",
    "unavailable",
    "invalid",
    "experimental",
    "restricted",
]

EvidenceCategory = Literal[
    "observed_fact",
    "statistical_anomaly",
    "behavioural_indicator",
    "relationship_indicator",
    "identity_uncertainty",
    "data_quality_issue",
    "missing_evidence",
]

PriorityLevel = Literal[
    "low",
    "moderate",
    "elevated",
    "high",
    "insufficient_data",
]


class EligibilityAssessment(BaseModel):
    """Identity-quality and analytical eligibility outcome for a bidder profile."""

    bidder_entity_key: str
    bidder_display_name: Optional[str] = None
    entity_resolution_status: str  # "resolved" | "needs_review" | "unresolved"
    is_valid_key: bool
    is_placeholder: bool
    placeholder_reason: Optional[str] = None
    is_verified_cin_entity: bool
    verified_cin: Optional[str] = None
    candidate_cin_unverified: Optional[str] = None
    eligibility_status: EligibilityStatus
    populated_feature_count: int
    total_primary_features: int
    data_completeness: float
    can_generate_behavioural_profile: bool
    can_attribute_legal_entity: bool
    restrictions: list[str] = Field(default_factory=list)


class ModelSignal(BaseModel):
    """Provenance-preserving wrapper around one Stage 5 / 5.1 unsupervised anomaly detector output."""

    model_name: str
    model_version: str
    role: Literal["primary", "supporting", "experimental_secondary"]
    model_status: str
    signal_state: ModelSignalState
    feature_schema_version: Optional[str] = None
    anomaly_score: Optional[float] = None
    threshold: Optional[float] = None
    is_anomaly: Optional[bool] = None
    scored_at: Optional[str] = None
    score_convention: str = "higher_means_more_anomalous"
    feature_contributions: list[dict[str, Any]] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class ModelAgreementSummary(BaseModel):
    """Structured summary of agreement/disagreement across permitted detectors."""

    status: str
    available_models: list[str] = Field(default_factory=list)
    flagged_by: list[str] = Field(default_factory=list)
    primary_flagged: Optional[bool] = None
    supporting_flagged: Optional[bool] = None
    experimental_flagged: Optional[bool] = None
    consensus_note: str


class BehavioralIndicator(BaseModel):
    """Evidence-backed behavioural observation derived from Stage 3 bidder features."""

    indicator_code: str
    dimension: str
    indicator_name: str
    observed_value: Optional[Any] = None
    reference_benchmark: Optional[str] = None
    severity: Literal["info", "low", "moderate", "elevated"]
    is_flagged: bool
    interpretation: str
    source_dataset: str = "stage3_features:bidder_features"
    source_feature: str
    limitations: str


class RelationshipObservation(BaseModel):
    """Supported structural relationship or procurement network observation."""

    observation_id: str
    source_bidder_key: str
    related_entity_key: Optional[str] = None
    related_entity_resolution_status: Optional[str] = None
    relationship_type: str
    relationship_weight_or_confidence: Optional[float] = None
    evidence: dict[str, Any] = Field(default_factory=dict)
    source_dataset: str
    interpretation: str
    limitations: str


class EvidenceItem(BaseModel):
    """Individually traceable Stage 6 analytical or data-quality evidence record."""

    evidence_id: str
    bidder_entity_key: str
    evidence_category: EvidenceCategory
    indicator_code: str
    title: str
    description: str
    observed_value: Optional[Any] = None
    reference_value: Optional[Any] = None
    severity: Literal["info", "low", "moderate", "elevated"]
    source_dataset: str
    source_feature: Optional[str] = None
    source_record_ids: list[str] = Field(default_factory=list)
    model_name: Optional[str] = None
    model_version: Optional[str] = None
    entity_resolution_status: str
    confidence_label: Literal["high", "moderate", "low", "uncertain"]
    limitations: str
    created_at: str


class SensitivityObservationSummary(BaseModel):
    """Transformed-space coordinate sensitivity summary (strictly non-causal)."""

    model_name: str
    model_version: str
    description: str = "Feature sensitivity observations in the transformed model input space (non-causal)."
    top_features: list[dict[str, Any]] = Field(default_factory=list)


class IntelligenceExplanation(BaseModel):
    """Human-readable analyst explanation with identity qualification and caveats."""

    intelligence_summary: str
    key_indicators: list[str] = Field(default_factory=list)
    supporting_observations: list[str] = Field(default_factory=list)
    model_summary: str
    identity_confidence_explanation: str
    data_completeness_summary: str
    sensitivity_observations: Optional[SensitivityObservationSummary] = None
    analyst_next_steps: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class PriorityFactorBreakdown(BaseModel):
    """Auditable weighted contribution to the heuristic investigation-priority score."""

    dimension: str
    raw_points: float
    max_points: float
    weight_pct: float
    rationale: str


class InvestigationPriorityAssessment(BaseModel):
    """Transparent rule-based human review priority (explicitly NOT a fraud probability)."""

    investigation_priority: PriorityLevel
    priority_heuristic_score: float = Field(..., ge=0.0, le=100.0)
    priority_label_meaning: str
    formula_description: str
    factor_breakdown: list[PriorityFactorBreakdown] = Field(default_factory=list)
    assigned_rationale: str
    applied_restrictions: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "Investigation priority is a transparent review-triage heuristic for analyst attention ONLY; "
        "it is NOT a fraud probability, collusion score, or finding of wrongdoing."
    )


class BehavioralAnalysisResponse(BaseModel):
    """Response model for behavioural intelligence endpoint."""

    bidder_id: str
    entity_resolution_status: str
    eligibility_status: EligibilityStatus
    financial_units_verified: bool = False
    indicators: list[BehavioralIndicator] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    generated_at: str


class RelationshipIntelligenceResponse(BaseModel):
    """Response model for relationship & network intelligence endpoint."""

    bidder_id: str
    entity_resolution_status: str
    eligibility_status: EligibilityStatus
    graph_degree: Optional[int] = None
    graph_weighted_degree: Optional[float] = None
    connected_component_size: Optional[int] = None
    org_rotation_partner_count: Optional[int] = None
    observations: list[RelationshipObservation] = Field(default_factory=list)
    total_relationship_edges: int = 0
    page: int = 1
    page_size: int = 20
    limitations: list[str] = Field(default_factory=list)
    generated_at: str


class BidderIntelligenceResponse(BaseModel):
    """Complete Stage 6 explainable, identity-aware bidder intelligence assessment."""

    bidder_id: str
    bidder_display_name: Optional[str] = None
    entity_resolution_status: str
    eligibility: EligibilityAssessment
    intelligence_summary: str
    ml_signals: list[ModelSignal] = Field(default_factory=list)
    model_agreement: ModelAgreementSummary
    behavioral_indicators: list[BehavioralIndicator] = Field(default_factory=list)
    relationship_observations: list[RelationshipObservation] = Field(default_factory=list)
    evidence_items: list[EvidenceItem] = Field(default_factory=list)
    explanation: IntelligenceExplanation
    priority_assessment: InvestigationPriorityAssessment
    data_completeness: float
    model_provenance: dict[str, Any] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    generated_at: str


class IntelligenceOverviewResponse(BaseModel):
    """Aggregate Stage 5.1 / 6 dataset & model readiness statistics (no full-table rescoring)."""

    dataset_rows: int
    entity_resolution_breakdown: dict[str, int] = Field(default_factory=dict)
    permitted_models: dict[str, dict[str, Any]] = Field(default_factory=dict)
    restricted_legacy_models: list[str] = Field(default_factory=list)
    cross_model_summary: dict[str, Any] = Field(default_factory=dict)
    placeholder_profiles_identified: int = 0
    stage6_restrictions: list[str] = Field(default_factory=list)
    generated_at: str
