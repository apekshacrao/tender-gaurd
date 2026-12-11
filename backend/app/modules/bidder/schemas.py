# Owner: Vishal | Module: Bidder
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.shared.enums import AlertStatus, BidStatus, VerificationStatus


class CompanyCreateRequest(BaseModel):
    """Payload to register a bidding company."""

    name: str = Field(..., min_length=2, max_length=255)
    registration_number: str = Field(..., min_length=2, max_length=100)
    tax_id: Optional[str] = Field(default=None, max_length=100)
    address: Optional[str] = Field(default=None, max_length=512)
    director_names: list[str] = Field(default_factory=list)
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED


class CompanyResponse(BaseModel):
    """Public vendor company response."""

    id: UUID
    name: str
    registration_number: str
    tax_id: Optional[str] = None
    address: Optional[str] = None
    director_names: list[str]
    verification_status: VerificationStatus
    risk_rating: float
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BidCreateRequest(BaseModel):
    """Payload to submit a bid for a tender."""

    tender_id: UUID
    company_id: UUID
    bid_amount: Decimal = Field(..., gt=0)
    currency: str = Field(default="USD", max_length=10)
    document_hash: Optional[str] = Field(default=None, max_length=64)
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class BidResponse(BaseModel):
    """Public bid response."""

    id: UUID
    tender_id: UUID
    company_id: UUID
    bid_amount: Decimal
    currency: str
    status: BidStatus
    submitted_at: datetime
    document_hash: Optional[str] = None
    metadata_json: dict[str, Any]

    model_config = ConfigDict(from_attributes=True)


class BidderAlertCompanyResponse(BaseModel):
    """Implicated company summary inside a bidder alert."""

    company_id: UUID
    involvement_role: str

    model_config = ConfigDict(from_attributes=True)


class BidderAlertResponse(BaseModel):
    """Public bidder/cartel alert response."""

    id: UUID
    tender_id: UUID
    alert_type: str
    severity: str
    risk_score: float
    status: AlertStatus
    summary: str
    details: dict[str, Any]
    implicated_companies: list[BidderAlertCompanyResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TenderBidAnalysisResponse(BaseModel):
    """Result summary after running cartel & anomaly detection on a tender's bids."""

    tender_id: UUID
    bids_evaluated: int
    relationships_detected: int
    alerts_generated: list[BidderAlertResponse]


# --- Stage 4 Analytical Bidder Schemas (Stage 3 Parquet + Feature Store) ---


class BidderSummary(BaseModel):
    """Lightweight analytical bidder summary item backed by Stage 3 bidder_features."""

    bidder_id: str
    bidder_display_name: Optional[str] = None
    matched_cin: Optional[str] = None
    awards_received_count: int = 0
    observed_tenders_count: int = 0
    unique_organisations_count: int = 0
    total_awarded_value: Optional[float] = None
    first_award_date: Optional[str] = None
    last_award_date: Optional[str] = None
    resolution_status: str = "unresolved"
    data_source: str = "stage3_features:bidder_features"


class BidderProfile(BidderSummary):
    """Consolidated analytical bidder profile enriched with MCA registration metadata when matched."""

    avg_contract_value: Optional[float] = None
    median_contract_value: Optional[float] = None
    unique_categories_count: int = 0
    recent_awards_count: int = 0
    company_registration_status: Optional[str] = None
    registered_state: Optional[str] = None
    registered_office_address: Optional[str] = None
    date_of_registration: Optional[str] = None
    authorized_capital: Optional[float] = None
    paidup_capital: Optional[float] = None
    data_completeness_note: str = (
        "Analytical profile derived from winning AOC records; losing bids are not recorded in tenders_aoc."
    )


class BidderParticipation(BaseModel):
    """Observed tender participation/award entry for a bidder (explicitly sourced from AOC records)."""

    internal_id: str
    tender_id: Optional[str] = None
    organisation_name: Optional[str] = None
    aoc_date: Optional[str] = None
    contract_date: Optional[str] = None
    contract_value_amount: Optional[float] = None
    number_of_bids_received: Optional[int] = None
    selected_bidder_name: Optional[str] = None
    matched_cin: Optional[str] = None
    resolution_status: Optional[str] = None
    observation_scope: str = "selected_winning_bidder_only"
    data_source: str = "stage3_parquet:bidder_participation"


class BidderAward(BaseModel):
    """Award record won by a bidder with matching provenance."""

    internal_id: str
    tender_id: Optional[str] = None
    tender_ref_no: Optional[str] = None
    title: Optional[str] = None
    organisation_name: Optional[str] = None
    tender_type: Optional[str] = None
    contract_date: Optional[str] = None
    aoc_date: Optional[str] = None
    contract_value_amount: Optional[float] = None
    number_of_bids_received: Optional[int] = None
    selected_bidder_name: Optional[str] = None
    matched_cin: Optional[str] = None
    match_method: Optional[str] = None
    match_confidence: Optional[float] = None
    resolution_status: Optional[str] = None
    data_source: str = "stage3_parquet:award_records"


class BidderHistory(BaseModel):
    """Consolidated bidder profile plus bounded recent participations and awards."""

    profile: BidderProfile
    total_participations: int
    total_awards: int
    recent_participations: list[BidderParticipation] = Field(default_factory=list)
    recent_awards: list[BidderAward] = Field(default_factory=list)
    completeness_note: str = (
        "Historical entries reflect selected/winning bidders from tenders_aoc only and do not represent "
        "complete losing-bid participation across all public tenders."
    )


class BidderRelationship(BaseModel):
    """Evidence-backed structural relationship edge (analytical indicator, never proof of collusion)."""

    source_entity: str
    target_entity: str
    related_entity_id: str
    relationship_type: str
    weight_or_confidence: float
    evidence: dict[str, Any] = Field(default_factory=dict)
    source_record: str
    limitation_note: str = (
        "Structural links (such as shared addresses, similar names, or recurring awarding organisations) "
        "reflect observed data co-occurrence and do NOT establish collusion or shared directors."
    )
    data_source: str = "stage3_features:relationship_edges"


class BidderFeatureDictionaryEntry(BaseModel):
    """Metadata description of an engineered Stage 3 feature."""

    feature_name: str
    description: str
    dtype: str
    source_fields: str
    calculation: str
    missing_handling: str
    time_window: str
    limitations: str


class BidderFeatureDetail(BaseModel):
    """Read-only Stage 3 engineered bidder features with audit & completeness caveats."""

    bidder_id: str
    feature_version: str
    matched_cin: Optional[str] = None
    bidder_display_name: Optional[str] = None
    features: dict[str, Any] = Field(default_factory=dict)
    feature_dictionary: list[BidderFeatureDictionaryEntry] = Field(default_factory=list)
    data_completeness: dict[str, Any] = Field(default_factory=dict)
    feature_audit_notes: list[str] = Field(
        default_factory=lambda: [
            "low_bid_count_share measures only winning AOC contracts where portal-reported 'Number of bids received' <= 2 divided by non-null AOC bid counts; it does not reflect individual losing bid amounts.",
            "historical_award_rate is intentionally null because losing-bidder denominators are absent from tenders_aoc.",
            "No ML risk predictions, anomaly scores, or collusion classifications are computed in Stage 4.",
        ]
    )
    data_source: str = "stage3_features:bidder_features"
