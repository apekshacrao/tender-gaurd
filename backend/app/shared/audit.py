# Owner: Shared | Module: Audit Trail
from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import DateTime, String, Text, Uuid
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.api.deps import PaginationParams, get_db, get_pagination
from app.database.base import Base, UUIDPrimaryKeyMixin, utc_now
from app.shared.schemas import APIResponse, PaginatedResponse


class AuditEvent(Base, UUIDPrimaryKeyMixin):
    """Append-only centralized audit event across all procurement lifecycle modules."""

    __tablename__ = "audit_events"

    actor_id: Mapped[Optional[UUID]] = mapped_column(Uuid(as_uuid=True), nullable=True)
    department: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    previous_state: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    new_state: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    correlation_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )


class AuditEventResponse(BaseModel):
    id: UUID
    actor_id: Optional[UUID] = None
    department: Optional[str] = None
    action: str
    entity_type: str
    entity_id: str
    previous_state: Optional[str] = None
    new_state: Optional[str] = None
    reason: Optional[str] = None
    correlation_id: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


def record_audit_event(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str | UUID,
    actor_id: Optional[UUID] = None,
    department: Optional[str] = None,
    previous_state: Optional[str] = None,
    new_state: Optional[str] = None,
    reason: Optional[str] = None,
    correlation_id: Optional[str] = None,
) -> AuditEvent:
    """Persist an append-only audit event without raising on missing optional metadata."""
    event = AuditEvent(
        actor_id=actor_id,
        department=department,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        previous_state=previous_state,
        new_state=new_state,
        reason=reason,
        correlation_id=correlation_id,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


audit_router = APIRouter(prefix="/audit", tags=["Audit Trail"])


@audit_router.get("/events", response_model=APIResponse[PaginatedResponse[AuditEventResponse]])
def list_audit_events(
    entity_type: Optional[str] = Query(default=None),
    entity_id: Optional[str] = Query(default=None),
    action: Optional[str] = Query(default=None),
    pagination: PaginationParams = Depends(get_pagination),
    db: Session = Depends(get_db),
) -> APIResponse[PaginatedResponse[AuditEventResponse]]:
    """Read-only paginated listing of centralized procurement audit events."""
    query = db.query(AuditEvent)
    if entity_type:
        query = query.filter(AuditEvent.entity_type == entity_type)
    if entity_id:
        query = query.filter(AuditEvent.entity_id == entity_id)
    if action:
        query = query.filter(AuditEvent.action == action)

    total = query.count()
    items = (
        query.order_by(AuditEvent.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
        .all()
    )
    return APIResponse.ok(
        data=PaginatedResponse(
            items=[AuditEventResponse.model_validate(item) for item in items],
            total=total,
            page=pagination.page,
            page_size=pagination.page_size,
        ),
        message="Audit events retrieved",
    )
