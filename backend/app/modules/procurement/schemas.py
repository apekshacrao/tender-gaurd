# Owner: Vishal | Module: Procurement API
"""Pydantic response schemas for Stage 4 historical tender, award, and data metadata APIs."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class TenderSummary(BaseModel):
    """Lightweight historical procurement tender listing item (Stage 3 Parquet)."""

    internal_id: str
    tender_id: Optional[str] = None
    reference_number: Optional[str] = None
    title: Optional[str] = None
    organisation_name: Optional[str] = None
    location: Optional[str] = None
    tender_category: Optional[str] = None
    status: Optional[str] = None
    published_date: Optional[str] = None
    closing_date: Optional[str] = None
    emd_amount: Optional[float] = None
    emd_currency: Optional[str] = None
    has_tender_details: bool = False
    data_source: str = "stage3_parquet:integrated_tenders"


class TenderDetail(TenderSummary):
    """Detailed historical procurement tender record (Stage 3 Parquet)."""

    tender_type: Optional[str] = None
    product_category: Optional[str] = None
    product_sub_category: Optional[str] = None
    work_description: Optional[str] = None
    organisation_type: Optional[str] = None
    authority_name: Optional[str] = None
    authority_address: Optional[str] = None
    tender_fee_amount: Optional[float] = None
    tender_fee_currency: Optional[str] = None
    bid_submission_start: Optional[str] = None
    bid_submission_end: Optional[str] = None
    bid_opening_date: Optional[str] = None
    detail_url: Optional[str] = None
    tender_id_conflict: bool = False
    is_quarantined: bool = False


class AwardSummary(BaseModel):
    """Lightweight Award-of-Contract (AOC) summary item (Stage 3 Parquet)."""

    internal_id: str
    tender_id: Optional[str] = None
    tender_ref_no: Optional[str] = None
    title: Optional[str] = None
    organisation_name: Optional[str] = None
    tender_type: Optional[str] = None
    contract_date: Optional[str] = None
    aoc_date: Optional[str] = None
    contract_value_amount: Optional[float] = None
    contract_value_raw: Optional[str] = None
    number_of_bids_received: Optional[int] = None
    selected_bidder_name: Optional[str] = None
    matched_cin: Optional[str] = None
    resolution_status: Optional[str] = None
    matched_tender_listing: Optional[bool] = None
    data_source: str = "stage3_parquet:award_records"


class AwardDetail(AwardSummary):
    """Detailed Award-of-Contract record including entity-linking provenance."""

    tender_description: Optional[str] = None
    published_date: Optional[str] = None
    award_published_date: Optional[str] = None
    completion_period_raw: Optional[str] = None
    selected_bidder_match_key: Optional[str] = None
    selected_bidder_address: Optional[str] = None
    matched_company_name: Optional[str] = None
    match_method: Optional[str] = None
    match_confidence: Optional[float] = None
    match_evidence: Optional[dict[str, Any]] = None
    detail_url: Optional[str] = None


class TenderParticipant(BaseModel):
    """Observed participant or award recipient record for a tender."""

    bidder_id: str
    display_name: Optional[str] = None
    matched_cin: Optional[str] = None
    participant_role: str  # "selected_winning_bidder" | "awarded_entity" | "known_operational_bidder"
    resolution_status: Optional[str] = None
    contract_value_amount: Optional[float] = None
    contract_date: Optional[str] = None
    source_record_id: Optional[str] = None
    data_source: str


class TenderParticipantsResponse(BaseModel):
    """Explicit separation between known operational bidders, selected winners, and awarded entities."""

    tender_id: str
    known_participants: list[TenderParticipant] = Field(default_factory=list)
    selected_winning_bidders: list[TenderParticipant] = Field(default_factory=list)
    awarded_entities: list[TenderParticipant] = Field(default_factory=list)
    total_observed: int = 0
    completeness_note: str = (
        "Stage 3 tenders_aoc award records capture selected/winning bidders only, not losing bidders. "
        "Absence of other bidders in this response does not imply a single-bidder tender unless corroborated."
    )


class DataSourceStatus(BaseModel):
    """Availability status of a single logical dataset without exposing internal paths."""

    name: str
    layer: str  # "postgresql" | "stage3_integrated" | "stage3_features"
    available: bool
    record_count: Optional[int] = None
    part_count: int = 0
    detail: Optional[str] = None


class DataAvailability(BaseModel):
    """Summary of PostgreSQL and Stage 3 Parquet analytical dataset availability."""

    overall_ready: bool
    postgresql_available: bool
    sources: list[DataSourceStatus] = Field(default_factory=list)


class DatasetStat(BaseModel):
    """Cached dataset statistic entry."""

    name: str
    layer: str
    record_count: int
    part_count: int = 0
    available: bool = True
    notes: Optional[str] = None


class DataStatistics(BaseModel):
    """Fast O(1) procurement dataset statistics backed by cached Stage 3 metadata & Parquet footers."""

    data_version: str
    acquisition_status: str
    last_processed_at: Optional[str] = None
    total_source_rows_acquired: Optional[int] = None
    datasets: list[DatasetStat] = Field(default_factory=list)
    entity_resolution_summary: dict[str, int] = Field(default_factory=dict)
    ml_readiness_summary: dict[str, Any] = Field(default_factory=dict)


class APIHealth(BaseModel):
    """Detailed API health and dependency readiness payload."""

    status: str  # "healthy" | "degraded"
    version: str = "0.1.0"
    postgresql_connected: bool
    analytical_data_ready: bool
    feature_version: str = "v1"
