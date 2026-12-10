# Owner: Sushanth | Module: Investigation
from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.shared.enums import InvestigationStatus


class CaseCreateRequest(BaseModel):
    """Payload to open a new investigation case."""

    case_number: Optional[str] = Field(default=None, max_length=64)
    alert_id: Optional[UUID] = None
    tender_id: Optional[UUID] = None
    title: str = Field(..., min_length=3, max_length=255)
    description: Optional[str] = None
    priority: str = Field(default="medium", max_length=32)


class CaseAssignRequest(BaseModel):
    """Payload to assign an investigator to a case."""

    investigator_id: UUID
    assigned_by: Optional[UUID] = None
    role: str = Field(default="lead_investigator", max_length=64)


class CaseLogCreateRequest(BaseModel):
    """Payload to append an investigation audit log entry."""

    actor_id: Optional[UUID] = None
    action: str = Field(..., min_length=2, max_length=120)
    notes: str = Field(..., min_length=1)


class CaseStatusUpdateRequest(BaseModel):
    """Payload to transition an investigation case status."""

    status: InvestigationStatus
    notes: Optional[str] = None


class EvidenceResponse(BaseModel):
    """Public evidence item metadata."""

    id: UUID
    case_id: UUID
    title: str
    evidence_type: str
    file_path: Optional[str] = None
    checksum_sha256: Optional[str] = None
    uploaded_by: Optional[UUID] = None
    notes: Optional[str] = None
    collected_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CaseAssignmentResponse(BaseModel):
    """Public case assignment record."""

    id: UUID
    case_id: UUID
    investigator_id: UUID
    assigned_by: Optional[UUID] = None
    role: str
    assigned_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InvestigationLogResponse(BaseModel):
    """Public investigation log entry."""

    id: UUID
    case_id: UUID
    actor_id: Optional[UUID] = None
    action: str
    notes: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InvestigationCaseResponse(BaseModel):
    """Summary representation of an investigation case."""

    id: UUID
    case_number: str
    alert_id: Optional[UUID] = None
    tender_id: Optional[UUID] = None
    title: str
    description: Optional[str] = None
    priority: str
    status: InvestigationStatus
    ai_summary: Optional[str] = None
    opened_at: datetime
    closed_at: Optional[datetime] = None
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InvestigationCaseDetailResponse(InvestigationCaseResponse):
    """Full investigation case including evidence, assignments, and logs."""

    evidence_items: list[EvidenceResponse] = Field(default_factory=list)
    assignments: list[CaseAssignmentResponse] = Field(default_factory=list)
    logs: list[InvestigationLogResponse] = Field(default_factory=list)
