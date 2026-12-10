# Owner: Sushanth | Module: Investigation
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session, joinedload

from app.modules.investigation.models import (
    CaseAssignment,
    Evidence,
    InvestigationCase,
    InvestigationLog,
)


class InvestigationRepository:
    """Data-access operations for investigation cases, evidence, assignments, and logs."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_case_number(self, case_number: str) -> Optional[InvestigationCase]:
        return (
            self.db.query(InvestigationCase)
            .filter(InvestigationCase.case_number == case_number)
            .first()
        )

    def get_by_id(self, case_id: UUID) -> Optional[InvestigationCase]:
        return (
            self.db.query(InvestigationCase)
            .options(
                joinedload(InvestigationCase.evidence_items),
                joinedload(InvestigationCase.assignments),
                joinedload(InvestigationCase.logs),
            )
            .filter(InvestigationCase.id == case_id)
            .first()
        )

    def list_cases(self, offset: int = 0, limit: int = 20) -> tuple[list[InvestigationCase], int]:
        query = self.db.query(InvestigationCase).order_by(InvestigationCase.opened_at.desc())
        return query.offset(offset).limit(limit).all(), query.count()

    def create_case(self, case: InvestigationCase) -> InvestigationCase:
        self.db.add(case)
        self.db.commit()
        self.db.refresh(case)
        return case

    def save_case(self, case: InvestigationCase) -> InvestigationCase:
        self.db.add(case)
        self.db.commit()
        self.db.refresh(case)
        return case

    def create_assignment(self, assignment: CaseAssignment) -> CaseAssignment:
        self.db.add(assignment)
        self.db.commit()
        self.db.refresh(assignment)
        return assignment

    def create_evidence(self, evidence: Evidence) -> Evidence:
        self.db.add(evidence)
        self.db.commit()
        self.db.refresh(evidence)
        return evidence

    def create_log(self, log_entry: InvestigationLog) -> InvestigationLog:
        self.db.add(log_entry)
        self.db.commit()
        self.db.refresh(log_entry)
        return log_entry
