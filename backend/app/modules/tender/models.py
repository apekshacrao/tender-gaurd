# Owner: Chinmay | Module: Tender
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import DateTime, Enum as SAEnum, Float, ForeignKey, Integer, JSON, Numeric, String, Text, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now
from app.shared.enums import TenderPublicationStatus


class Tender(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Public procurement tender record."""

    __tablename__ = "tenders"

    reference_code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    department: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    estimated_budget: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    publication_status: Mapped[TenderPublicationStatus] = mapped_column(
        SAEnum(TenderPublicationStatus, name="tender_publication_status"),
        default=TenderPublicationStatus.DRAFT,
        nullable=False,
    )
    submission_deadline: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[Optional[UUID]] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True)

    documents: Mapped[list["TenderDocument"]] = relationship(
        back_populates="tender", cascade="all, delete-orphan"
    )
    analyses: Mapped[list["TenderAnalysis"]] = relationship(
        back_populates="tender", cascade="all, delete-orphan"
    )


class TenderDocument(Base, UUIDPrimaryKeyMixin):
    """Uploaded tender document and extracted text."""

    __tablename__ = "tender_documents"

    tender_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), default="application/pdf", nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    extracted_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    tender: Mapped["Tender"] = relationship(back_populates="documents")


class TenderAnalysis(Base, UUIDPrimaryKeyMixin):
    """Point-in-time AI risk assessment snapshot for a tender."""

    __tablename__ = "tender_analyses"

    tender_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    risk_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=None)
    restrictive_clauses: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    similarity_flags: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    price_deviation_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=None)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    report_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, server_default=text("'{}'"), nullable=False
    )
    analyzed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    tender: Mapped["Tender"] = relationship(back_populates="analyses")
