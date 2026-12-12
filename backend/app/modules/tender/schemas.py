# Owner: Chinmay | Module: Tender
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.shared.enums import TenderPublicationStatus


class TenderCreateRequest(BaseModel):
    """Request schema for creating a new tender."""

    reference_code: str = Field(..., min_length=2, max_length=64)
    title: str = Field(..., min_length=3, max_length=255)
    department: str = Field(..., min_length=2, max_length=150)
    description: Optional[str] = None
    estimated_budget: Decimal = Field(..., gt=0, max_digits=14, decimal_places=2)
    currency: str = Field(default="USD", min_length=3, max_length=10)
    publication_status: TenderPublicationStatus = TenderPublicationStatus.DRAFT
    submission_deadline: Optional[datetime] = None

    @field_validator("reference_code")
    @classmethod
    def validate_reference_code(cls, value: str) -> str:
        """Trim reference_code and reject whitespace-only values."""
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("reference_code must contain at least 2 non-whitespace characters")
        return cleaned

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        """Trim title and reject whitespace-only values."""
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("title must contain at least 3 non-whitespace characters")
        return cleaned

    @field_validator("department")
    @classmethod
    def validate_department(cls, value: str) -> str:
        """Trim department and reject whitespace-only values."""
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("department must contain at least 2 non-whitespace characters")
        return cleaned

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: Optional[str]) -> Optional[str]:
        """Trim description and collapse blank strings to None."""
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        """Normalize currency code to uppercase alphabetic characters."""
        cleaned = value.strip().upper()
        if not cleaned.isalpha() or len(cleaned) < 3:
            raise ValueError("currency must be an alphabetic code of at least 3 characters (e.g. USD)")
        return cleaned

    @field_validator("submission_deadline")
    @classmethod
    def normalize_deadline_utc(cls, value: Optional[datetime]) -> Optional[datetime]:
        """Ensure submission_deadline is timezone-aware UTC."""
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class TenderResponse(BaseModel):
    """Public representation of a tender."""

    id: UUID
    reference_code: str
    title: str
    department: str
    description: Optional[str] = None
    estimated_budget: Decimal
    currency: str
    publication_status: TenderPublicationStatus
    submission_deadline: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TenderDocumentResponse(BaseModel):
    """Response schema for an uploaded tender document."""

    id: UUID
    tender_id: UUID
    file_name: str
    file_path: str
    mime_type: str
    file_size_bytes: int
    checksum_sha256: str
    version_number: int = 1
    uploaded_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TenderAnalyzeRequest(BaseModel):
    """Optional parameters when running Tender Intelligence pre-publication analysis."""

    category: Optional[str] = Field(default=None, min_length=2, max_length=120)
    allow_synthetic: Optional[bool] = None
    min_benchmark_sample_size: Optional[int] = Field(default=None, ge=1, le=50)

    @field_validator("category")
    @classmethod
    def normalize_category(cls, value: Optional[str]) -> Optional[str]:
        """Trim category and collapse blank values to None."""
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class TenderAnalysisResponse(BaseModel):
    """Response schema for explainable, point-in-time tender pre-publication risk analysis."""

    id: UUID
    tender_id: UUID
    risk_score: Optional[float] = None
    risk_classification: str = "insufficient_data"
    analysis_status: str = "insufficient_data"
    evaluated_components: list[str] = Field(default_factory=list)
    unavailable_components: list[str] = Field(default_factory=list)
    unavailable_reasons: dict[str, str] = Field(default_factory=dict)
    analysis_coverage: float = 0.0
    allow_synthetic: bool = False
    synthetic_data_used: bool = False
    tender_context: dict[str, Any] = Field(default_factory=dict)
    provenance: dict[str, Any] = Field(default_factory=dict)
    restrictive_clauses: list[dict[str, Any]]
    similarity_flags: list[dict[str, Any]]
    price_deviation_pct: Optional[float] = None
    summary: str
    findings: list[dict[str, Any]] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    price_analysis: dict[str, Any] = Field(default_factory=dict)
    similarity_analysis: dict[str, Any] = Field(default_factory=dict)
    scoring_weights: dict[str, Any] = Field(default_factory=dict)
    disclaimer: str = ""
    analyzed_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TenderFindingDecisionRequest(BaseModel):
    """Officer decision on an individual Tender Intelligence finding."""

    decision: Literal[
        "accepted",
        "revision_requested",
        "clarification_requested",
        "assigned",
        "escalated",
        "dismissed",
    ]
    comment: Optional[str] = None
    assigned_to: Optional[UUID] = None


class TenderFindingReviewResponse(BaseModel):
    """Persisted finding-level review state."""

    id: UUID
    tender_id: UUID
    analysis_id: UUID
    finding_key: str
    category: str
    severity: str
    evidence: str
    explanation: str
    recommendation: str
    review_status: str
    officer_comment: Optional[str] = None
    assigned_to: Optional[UUID] = None
    reviewed_by: Optional[UUID] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TenderStatusUpdateRequest(BaseModel):
    """Authorized officer publication decision."""

    publication_status: TenderPublicationStatus
    reason: str = Field(..., min_length=3, max_length=1000)


class TenderApprovalHistoryResponse(BaseModel):
    """Traceable status transition & publication decision entry."""

    id: UUID
    tender_id: UUID
    actor_id: Optional[UUID] = None
    from_status: str
    to_status: str
    action: str
    reason: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TenderRevisionComparisonResponse(BaseModel):
    """Diff and re-analysis comparison between consecutive document versions."""

    id: UUID
    tender_id: UUID
    previous_document_id: UUID
    new_document_id: UUID
    added_lines: list[str]
    removed_lines: list[str]
    modified_clauses: list[str]
    remaining_flags: list[str]
    resolved_flags: list[str]
    new_flags: list[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TenderPublicationReviewResponse(BaseModel):
    """Structured publication-readiness report for a tender."""

    tender: TenderResponse
    latest_analysis: Optional[TenderAnalysisResponse] = None
    documents: list[TenderDocumentResponse] = Field(default_factory=list)
    finding_reviews: list[TenderFindingReviewResponse] = Field(default_factory=list)
    revision_comparisons: list[TenderRevisionComparisonResponse] = Field(default_factory=list)
    approval_history: list[TenderApprovalHistoryResponse] = Field(default_factory=list)


class ExtractedBidderItem(BaseModel):
    company_name: str
    owner_name: Optional[str] = None
    experience_years: Optional[float] = None
    registration_number: Optional[str] = None
    ip_address: Optional[str] = None
    past_bids_count: Optional[int] = None
    legitimacy_status: str = "verified"
    legitimacy_note: str = ""
    historical_ml_summary: Optional[str] = None
    historical_graph_degree: int = 0
    historical_rotation_partners: int = 0


class SharedIPClusterItem(BaseModel):
    ip_address: str
    cluster_type: str
    companies: list[str] = Field(default_factory=list)
    proof: str


class AwarenessNoticeItem(BaseModel):
    company_name: str
    category: str
    severity: str
    title: str
    proof: str


class FilteredFakeCompanyItem(BaseModel):
    company_name: str
    reason: str
    proof: str


class TenderWorkflowIngestResponse(BaseModel):
    """Unified single-file pre-bid extraction, shared-IP, Ollama/ML legitimacy, and awareness response."""

    tender: TenderResponse
    analysis: TenderAnalysisResponse
    legitimacy_engine: str
    bidding_start_at: datetime
    bidding_duration_minutes: int
    upload_frozen: bool = False
    extracted_bidders: list[ExtractedBidderItem] = Field(default_factory=list)
    eligible_bidders: list[ExtractedBidderItem] = Field(default_factory=list)
    shared_ip_clusters: list[SharedIPClusterItem] = Field(default_factory=list)
    filtered_fake_companies: list[FilteredFakeCompanyItem] = Field(default_factory=list)
    awareness_notices: list[AwarenessNoticeItem] = Field(default_factory=list)


class LiveBidTickRequest(BaseModel):
    """Optional explicit live bid payload; omit for deterministic GeM-style simulation tick."""

    company_name: Optional[str] = None
    bid_amount: Optional[float] = Field(default=None, gt=0)


class LiveBiddingStateResponse(BaseModel):
    """Complete pre-bid filtration, time-lock, live GeM bidding sequence, leader anomaly graph, and final report."""

    tender: TenderResponse
    status: str  # scheduled | live | ended
    upload_frozen: bool
    bidding_start_at: str
    bidding_duration_minutes: int
    seconds_until_start: int
    seconds_remaining: int
    prebid: dict[str, Any] = Field(default_factory=dict)
    live: dict[str, Any] = Field(default_factory=dict)
