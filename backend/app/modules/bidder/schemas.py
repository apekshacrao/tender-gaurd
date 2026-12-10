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
