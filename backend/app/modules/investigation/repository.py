# Owner: Sushanth | Module: Investigation
from typing import Any, Optional
from uuid import UUID

from sqlalchemy.orm import Session, joinedload

from app.modules.investigation.models import (
    CaseAssignment,
    Evidence,
    InvestigationCase,
    InvestigationLog,
)
from app.shared.enums import InvestigationStatus


class InvestigationRepository:
    """Data-access operations for investigation cases and related records."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, case_id: UUID) -> Optional[InvestigationCase]:
        return (
            self.db.query(InvestigationCase)
            .options(
                joinedload(InvestigationCase.evidence_items),
                joinedload(InvestigationCase.logs),
            )
            .filter(InvestigationCase.id == case_id)
            .first()
        )

    def get_by_source_alert(
        self, source_module: str, source_alert_id: UUID
    ) -> Optional[InvestigationCase]:
        return (
            self.db.query(InvestigationCase)
            .filter(
                InvestigationCase.source_module == source_module,
                InvestigationCase.source_alert_id == source_alert_id,
                InvestigationCase.case_status.notin_(
                    [InvestigationStatus.CLOSED, InvestigationStatus.DISMISSED]
                ),
            )
            .first()
        )

    def list_cases(
        self,
        status: Optional[InvestigationStatus] = None,
        priority: Optional[str] = None,
        page: int = 1,
        page_size: int = 10,
    ) -> tuple[list[InvestigationCase], int]:
        query = self.db.query(InvestigationCase)
        if status is not None:
            query = query.filter(InvestigationCase.case_status == status)
        if priority is not None:
            query = query.filter(InvestigationCase.priority == priority)

        total_count = query.count()
        items = (
            query.order_by(InvestigationCase.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return items, total_count

    def create_case(
        self, case: InvestigationCase, evidence_list: list[Evidence]
    ) -> InvestigationCase:
        case.evidence_items.extend(evidence_list)
        self.db.add(case)
        self.db.commit()
        self.db.refresh(case)
        return case

    def add_evidence(self, evidence: Evidence) -> Evidence:
        self.db.add(evidence)
        self.db.commit()
        self.db.refresh(evidence)
        return evidence

    def get_evidence_by_id(self, evidence_id: UUID) -> Optional[Evidence]:
        return (
            self.db.query(Evidence)
            .filter(Evidence.id == evidence_id)
            .first()
        )

    def add_assignment_and_log(
        self,
        case: InvestigationCase,
        assignment: CaseAssignment,
        log: InvestigationLog,
    ) -> InvestigationCase:
        assignment.case = case
        log.case = case
        self.db.add_all([case, assignment, log])
        self.db.commit()
        self.db.refresh(case)
        return case

    def add_log(self, log: InvestigationLog) -> InvestigationLog:
        self.db.add(log)
        self.db.commit()
        self.db.refresh(log)
        return log

    def save(self, obj: Any) -> Any:
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return obj
