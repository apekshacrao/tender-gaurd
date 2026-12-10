# Owner: Chinmay | Module: Tender
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.shared.enums import TenderPublicationStatus


class TenderCreateRequest(BaseModel):
    """Request schema for creating a new tender."""

    reference_code: str = Field(..., min_length=2, max_length=64)
    title: str = Field(..., min_length=3, max_length=255)
    department: str = Field(..., min_length=2, max_length=150)
    description: Optional[str] = None
    estimated_budget: Decimal = Field(..., gt=0)
    currency: str = Field(default="USD", max_length=10)
    publication_status: TenderPublicationStatus = TenderPublicationStatus.DRAFT
    submission_deadline: Optional[datetime] = None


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
    uploaded_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TenderAnalysisResponse(BaseModel):
    """Response schema for tender AI risk analysis."""

    id: UUID
    tender_id: UUID
    risk_score: float
    restrictive_clauses: list[dict[str, Any]]
    similarity_flags: list[dict[str, Any]]
    price_deviation_pct: float
    summary: str
    analyzed_at: datetime

    model_config = ConfigDict(from_attributes=True)
