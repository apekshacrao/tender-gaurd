# Owner: Apeksha | Module: Contracts
from datetime import datetime
from decimal import Decimal
from typing import Optional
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
    approved_by: Optional[str] = Field(default=None, max_length=150)


class ContractChangeResponse(BaseModel):
    """Public contract change order record."""

    id: UUID
    contract_id: UUID
    change_type: str
    description: str
    cost_delta: Decimal = Field(..., max_digits=14, decimal_places=2)
    new_end_date: Optional[datetime] = None
    approved_by: Optional[str] = None
    risk_flagged: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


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
