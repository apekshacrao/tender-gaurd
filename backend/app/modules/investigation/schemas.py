# Owner: Sushanth | Module: Investigation
from datetime import datetime
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.shared.enums import InvestigationStatus, VerificationStatus


class SupportingEvidencePayload(BaseModel):
    type: str
    reference_id: Optional[UUID] = None
    description: str


class BidderAlertPayload(BaseModel):
    alert_id: UUID
    tender_id: UUID
    alert_type: str
    risk_score: float = Field(ge=0, le=100)
    involved_company_ids: list[UUID] = Field(default_factory=list)
    detected_patterns: list[str] = Field(default_factory=list)
    supporting_evidence: list[SupportingEvidencePayload] = Field(default_factory=list)
    created_at: datetime


class ContractAlertPayload(BaseModel):
    contract_id: UUID
    tender_id: UUID
    company_id: UUID
    alert_type: str
    risk_score: float = Field(ge=0, le=100)
    detected_changes: dict[str, Any] = Field(default_factory=dict)
    supporting_evidence: list[SupportingEvidencePayload] = Field(default_factory=list)
    created_at: datetime


class CaseCreateRequest(BaseModel):
    source_module: Literal["bidder", "contracts"]
    source_alert_id: UUID
    tender_id: UUID
    case_title: str
    priority: Literal["low", "medium", "high", "critical"] = "high"
    initial_evidence: list[SupportingEvidencePayload] = Field(default_factory=list)


class CaseAssignRequest(BaseModel):
    officer_id: UUID
    remarks: Optional[str] = "Assigned for vigilance review"


class EvidenceCreateRequest(BaseModel):
    evidence_type: str
    description: str
    source_reference: Optional[str] = None
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED


class EvidenceVerifyRequest(BaseModel):
    verification_status: VerificationStatus
    officer_id: UUID
    remarks: Optional[str] = None


class LogCreateRequest(BaseModel):
    officer_id: UUID
    action: str
    remarks: Optional[str] = None


class StatusUpdateRequest(BaseModel):
    case_status: InvestigationStatus
    officer_id: UUID
    remarks: Optional[str] = None


class EvidenceOut(BaseModel):
    id: UUID
    case_id: UUID
    evidence_type: str
    description: str
    source_reference: Optional[str] = None
    verification_status: VerificationStatus
    added_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AssignmentOut(BaseModel):
    id: UUID
    case_id: UUID
    officer_id: UUID
    assigned_at: datetime

    model_config = ConfigDict(from_attributes=True)


class LogOut(BaseModel):
    id: UUID
    case_id: UUID
    officer_id: UUID
    action: str
    remarks: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CaseOut(BaseModel):
    id: UUID
    source_module: str
    source_alert_id: UUID
    tender_id: UUID
    case_title: str
    priority: str
    assigned_to: Optional[UUID] = None
    case_status: InvestigationStatus
    created_at: datetime
    updated_at: datetime
    evidence_items: list[EvidenceOut] = Field(default_factory=list)
    assignments: list[AssignmentOut] = Field(default_factory=list)
    logs: list[LogOut] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)
