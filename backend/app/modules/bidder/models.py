# Owner: Vishal | Module: Bidder
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import DateTime, Enum as SAEnum, Float, ForeignKey, JSON, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now
from app.shared.enums import AlertStatus, BidStatus, VerificationStatus


class Company(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Registered vendor / bidding company."""

    __tablename__ = "companies"

    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    registration_number: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    tax_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    director_names: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    verification_status: Mapped[VerificationStatus] = mapped_column(
        SAEnum(VerificationStatus, name="verification_status"),
        default=VerificationStatus.UNVERIFIED,
        nullable=False,
    )
    risk_rating: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)


class CompanyRelationship(Base, UUIDPrimaryKeyMixin):
    """Detected structural or behavioral relationship between two companies."""

    __tablename__ = "company_relationships"

    source_company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relationship_type: Mapped[str] = mapped_column(String(100), nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    evidence_meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Bid(Base, UUIDPrimaryKeyMixin):
    """Vendor bid submitted against a tender."""

    __tablename__ = "bids"

    tender_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    bid_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    status: Mapped[BidStatus] = mapped_column(
        SAEnum(BidStatus, name="bid_status"),
        default=BidStatus.SUBMITTED,
        nullable=False,
    )
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    document_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class BidderAlert(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Collusion, shell-network, or bid-rigging alert."""

    __tablename__ = "bidder_alerts"

    tender_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    alert_type: Mapped[str] = mapped_column(String(100), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), default="medium", nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[AlertStatus] = mapped_column(
        SAEnum(AlertStatus, name="alert_status"),
        default=AlertStatus.NEW,
        nullable=False,
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    implicated_companies: Mapped[list["BidderAlertCompany"]] = relationship(
        back_populates="alert", cascade="all, delete-orphan"
    )


class BidderAlertCompany(Base, UUIDPrimaryKeyMixin):
    """Association linking a BidderAlert to each implicated company."""

    __tablename__ = "bidder_alert_companies"

    alert_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("bidder_alerts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    involvement_role: Mapped[str] = mapped_column(String(64), default="suspect", nullable=False)

    alert: Mapped["BidderAlert"] = relationship(back_populates="implicated_companies")
