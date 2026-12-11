# Owner: Apeksha | Module: Contracts
from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import Boolean, DateTime, Enum as SAEnum, Float, ForeignKey, Integer, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now
from app.modules.contracts.currency import SUPPORTED_CONTRACT_CURRENCY
from app.shared.enums import ContractStatus


class Contract(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Awarded public procurement contract."""

    __tablename__ = "contracts"

    contract_number: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    tender_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    original_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    current_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default=SUPPORTED_CONTRACT_CURRENCY, nullable=False)
    start_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expected_end_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    actual_end_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[ContractStatus] = mapped_column(
        SAEnum(ContractStatus, name="contract_status"),
        default=ContractStatus.ACTIVE,
        nullable=False,
    )
    health_score: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)

    changes: Mapped[list["ContractChange"]] = relationship(
        back_populates="contract", cascade="all, delete-orphan"
    )


class ContractChange(Base, UUIDPrimaryKeyMixin):
    """Post-award modification, cost overrun, or deadline extension."""

    __tablename__ = "contract_changes"

    contract_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("contracts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    change_type: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    cost_delta: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    proposed_revised_value: Mapped[Optional[Decimal]] = mapped_column(Numeric(14, 2), nullable=True)
    variation_pct: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2), nullable=True)
    new_end_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    approval_status: Mapped[str] = mapped_column(String(40), default="pending", nullable=False)
    requested_by: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    approved_by: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    decision_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    supporting_doc_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    supporting_doc_checksum: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    risk_flagged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    contract: Mapped["Contract"] = relationship(back_populates="changes")


class ProcurementMetric(Base, UUIDPrimaryKeyMixin):
    """Aggregated procurement integrity and contract health KPI snapshot."""

    __tablename__ = "procurement_metrics"

    period_label: Mapped[str] = mapped_column(String(64), nullable=False)
    department: Mapped[str] = mapped_column(String(150), default="ALL", nullable=False)
    total_tenders: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    flagged_tenders: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_contracts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    high_risk_contracts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    average_health_score: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)
    total_spend: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
