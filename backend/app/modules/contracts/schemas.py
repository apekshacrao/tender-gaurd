# Owner: Apeksha | Module: Contracts
from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.contracts.currency import SUPPORTED_CONTRACT_CURRENCY, normalize_contract_currency
from app.shared.enums import ContractStatus


class ContractCreateRequest(BaseModel):
    """Payload to register an awarded contract."""

    contract_number: str = Field(..., min_length=2, max_length=64)
    tender_id: UUID
    company_id: UUID
    title: str = Field(..., min_length=3, max_length=255)
    original_value: Decimal = Field(..., gt=0, max_digits=14, decimal_places=2)
    currency: str = Field(default=SUPPORTED_CONTRACT_CURRENCY, max_length=10)
    start_date: Optional[datetime] = None
    expected_end_date: Optional[datetime] = None

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        return normalize_contract_currency(value)


class ContractResponse(BaseModel):
    """Public contract summary."""

    id: UUID
    contract_number: str
    tender_id: UUID
    company_id: UUID
    title: str
    original_value: Decimal = Field(..., max_digits=14, decimal_places=2)
    current_value: Decimal = Field(..., max_digits=14, decimal_places=2)
    currency: str
    start_date: datetime
    expected_end_date: Optional[datetime] = None
    actual_end_date: Optional[datetime] = None
    status: ContractStatus
    health_score: float
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        return normalize_contract_currency(value)


class ContractChangeCreateRequest(BaseModel):
    """Payload to record a post-award contract change order."""

    change_type: str = Field(..., min_length=2, max_length=64)
    description: str = Field(..., min_length=3)
    cost_delta: Decimal = Field(
        default=Decimal("0.00"),
        max_digits=14,
        decimal_places=2,
    )
    new_end_date: Optional[datetime] = None
    requested_by: Optional[str] = Field(default=None, max_length=150)
    approved_by: Optional[str] = Field(default=None, max_length=150)
    supporting_doc_name: Optional[str] = Field(default=None, max_length=255)
    supporting_doc_checksum: Optional[str] = Field(default=None, max_length=64)


class ContractChangeDecisionRequest(BaseModel):
    """Reviewer decision on a pending contract change request."""

    decision: Literal[
        "approved",
        "rejected",
        "clarification_requested",
        "returned_for_revision",
        "escalated",
    ]
    reason: str = Field(..., min_length=3, max_length=1000)
    decided_by: Optional[str] = Field(default=None, max_length=150)


class ContractChangeResponse(BaseModel):
    """Public contract change order record."""

    id: UUID
    contract_id: UUID
    change_type: str
    description: str
    cost_delta: Decimal = Field(..., max_digits=14, decimal_places=2)
    proposed_revised_value: Optional[Decimal] = Field(default=None, max_digits=14, decimal_places=2)
    variation_pct: Optional[Decimal] = Field(default=None, max_digits=8, decimal_places=2)
    new_end_date: Optional[datetime] = None
    approval_status: str = "pending"
    requested_by: Optional[str] = None
    approved_by: Optional[str] = None
    decision_reason: Optional[str] = None
    decided_at: Optional[datetime] = None
    supporting_doc_name: Optional[str] = None
    supporting_doc_checksum: Optional[str] = None
    risk_flagged: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ContractPerformanceReportResponse(BaseModel):
    """Structured financial oversight and performance report for an awarded contract."""

    contract: ContractResponse
    original_value: Decimal = Field(..., decimal_places=2)
    current_approved_value: Decimal = Field(..., decimal_places=2)
    cumulative_approved_variation: Decimal = Field(..., decimal_places=2)
    cumulative_variation_pct: Decimal = Field(..., decimal_places=2)
    approved_changes: list[ContractChangeResponse] = Field(default_factory=list)
    pending_changes: list[ContractChangeResponse] = Field(default_factory=list)
    rejected_changes: list[ContractChangeResponse] = Field(default_factory=list)
    deadline_extensions_count: int = 0
    oversight_alerts: list[str] = Field(default_factory=list)


class ContractAnalysisResponse(BaseModel):
    """AI anomaly analysis result for a contract."""

    contract_id: UUID
    health_score: float
    cost_overrun_pct: float
    deadline_risk: bool
    suspicious_modifications: int
    findings: list[str]


class ProcurementHealthResponse(BaseModel):
    """Executive procurement health dashboard metrics."""

    total_contracts: int
    active_contracts: int
    high_risk_contracts: int
    average_health_score: float
    total_original_value: Decimal = Field(..., decimal_places=2)
    total_current_value: Decimal = Field(..., decimal_places=2)
    total_change_orders: int
