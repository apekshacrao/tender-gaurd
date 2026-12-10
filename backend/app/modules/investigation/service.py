# Owner: Sushanth | Module: Investigation
from typing import Optional
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.modules.investigation.ai.alert_explainer import explain_alert_context
from app.modules.investigation.case_generator import generate_case_number
from app.modules.investigation.evidence_manager import store_evidence_file
from app.modules.investigation.models import (
    CaseAssignment,
    Evidence,
    InvestigationCase,
    InvestigationLog,
)
from app.modules.investigation.repository import InvestigationRepository
from app.modules.investigation.schemas import (
    CaseAssignmentResponse,
    CaseAssignRequest,
    CaseCreateRequest,
    CaseLogCreateRequest,
    CaseStatusUpdateRequest,
    EvidenceResponse,
    InvestigationCaseDetailResponse,
    InvestigationCaseResponse,
    InvestigationLogResponse,
)
from app.shared.enums import InvestigationStatus
from app.shared.exceptions import ConflictException, NotFoundException
from app.shared.schemas import PaginatedResponse
from app.shared.utils import utc_now


class InvestigationService:
    """Business logic for case lifecycle, assignments, evidence vault, and audit logs."""

    def __init__(self, db: Session) -> None:
        self.repo = InvestigationRepository(db)

    def create_case(self, payload: CaseCreateRequest) -> InvestigationCaseResponse:
        """Open a new investigation case and generate an initial AI context summary."""
        case_number = payload.case_number or generate_case_number()
        if self.repo.get_by_case_number(case_number):
            raise ConflictException(f"Case number '{case_number}' already exists")

        ai_summary = explain_alert_context(payload.title, payload.alert_id, payload.description)
        case = InvestigationCase(
            case_number=case_number,
            alert_id=payload.alert_id,
            tender_id=payload.tender_id,
            title=payload.title,
            description=payload.description,
            priority=payload.priority,
            ai_summary=ai_summary,
        )
        created = self.repo.create_case(case)
        return InvestigationCaseResponse.model_validate(created)

    def list_cases(self, page: int, page_size: int) -> PaginatedResponse[InvestigationCaseResponse]:
        """List investigation cases with pagination."""
        offset = (page - 1) * page_size
        items, total = self.repo.list_cases(offset=offset, limit=page_size)
        return PaginatedResponse(
            items=[InvestigationCaseResponse.model_validate(c) for c in items],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_case(self, case_id: UUID) -> InvestigationCaseDetailResponse:
        """Retrieve full case details including evidence, assignments, and logs."""
        case = self.repo.get_by_id(case_id)
        if not case:
            raise NotFoundException(f"Investigation case {case_id} not found")
        return InvestigationCaseDetailResponse.model_validate(case)

    def assign_investigator(self, case_id: UUID, payload: CaseAssignRequest) -> CaseAssignmentResponse:
        """Assign an investigator to a case and move status from OPEN to ASSIGNED."""
        case = self.repo.get_by_id(case_id)
        if not case:
            raise NotFoundException(f"Investigation case {case_id} not found")

        assignment = CaseAssignment(
            case_id=case_id,
            investigator_id=payload.investigator_id,
            assigned_by=payload.assigned_by,
            role=payload.role,
        )
        saved = self.repo.create_assignment(assignment)
        if case.status == InvestigationStatus.OPEN:
            case.status = InvestigationStatus.ASSIGNED
            self.repo.save_case(case)
        return CaseAssignmentResponse.model_validate(saved)

    async def add_evidence(
        self,
        case_id: UUID,
        title: str,
        evidence_type: str,
        notes: Optional[str],
        uploaded_by: Optional[UUID],
        file: Optional[UploadFile],
    ) -> EvidenceResponse:
        """Attach an evidence item (and optional file) to an investigation case."""
        if not self.repo.get_by_id(case_id):
            raise NotFoundException(f"Investigation case {case_id} not found")

        file_path, checksum = await store_evidence_file(case_id, file)
        evidence = Evidence(
            case_id=case_id,
            title=title,
            evidence_type=evidence_type,
            file_path=file_path,
            checksum_sha256=checksum,
            uploaded_by=uploaded_by,
            notes=notes,
        )
        saved = self.repo.create_evidence(evidence)
        return EvidenceResponse.model_validate(saved)

    def add_log(self, case_id: UUID, payload: CaseLogCreateRequest) -> InvestigationLogResponse:
        """Append an immutable audit log entry to an investigation case."""
        if not self.repo.get_by_id(case_id):
            raise NotFoundException(f"Investigation case {case_id} not found")

        log_entry = InvestigationLog(
            case_id=case_id,
            actor_id=payload.actor_id,
            action=payload.action,
            notes=payload.notes,
        )
        saved = self.repo.create_log(log_entry)
        return InvestigationLogResponse.model_validate(saved)

    def update_status(self, case_id: UUID, payload: CaseStatusUpdateRequest) -> InvestigationCaseResponse:
        """Transition case status and record a status-change audit entry."""
        case = self.repo.get_by_id(case_id)
        if not case:
            raise NotFoundException(f"Investigation case {case_id} not found")

        previous_status = case.status
        case.status = payload.status
        if payload.status in (InvestigationStatus.CLOSED, InvestigationStatus.DISMISSED):
            case.closed_at = utc_now()
        saved = self.repo.save_case(case)

        self.repo.create_log(
            InvestigationLog(
                case_id=case_id,
                action="status_transition",
                notes=payload.notes or f"Transitioned from {previous_status.value} to {payload.status.value}",
            )
        )
        return InvestigationCaseResponse.model_validate(saved)
