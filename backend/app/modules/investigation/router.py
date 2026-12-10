# Owner: Sushanth | Module: Investigation
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_db, get_pagination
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
from app.modules.investigation.service import InvestigationService
from app.shared.schemas import APIResponse, PaginatedResponse

router = APIRouter()


@router.post(
    "/cases",
    response_model=APIResponse[InvestigationCaseResponse],
    status_code=status.HTTP_201_CREATED,
)
def create_case(
    payload: CaseCreateRequest,
    db: Session = Depends(get_db),
) -> APIResponse[InvestigationCaseResponse]:
    """Open a new investigation case."""
    case = InvestigationService(db).create_case(payload)
    return APIResponse.ok(data=case, message="Investigation case opened")


@router.get("/cases", response_model=APIResponse[PaginatedResponse[InvestigationCaseResponse]])
def list_cases(
    pagination: PaginationParams = Depends(get_pagination),
    db: Session = Depends(get_db),
) -> APIResponse[PaginatedResponse[InvestigationCaseResponse]]:
    """List investigation cases."""
    data = InvestigationService(db).list_cases(pagination.page, pagination.page_size)
    return APIResponse.ok(data=data, message="Investigation cases retrieved")


@router.get("/cases/{case_id}", response_model=APIResponse[InvestigationCaseDetailResponse])
def get_case(
    case_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[InvestigationCaseDetailResponse]:
    """Get full details for an investigation case."""
    case = InvestigationService(db).get_case(case_id)
    return APIResponse.ok(data=case, message="Investigation case retrieved")


@router.post(
    "/cases/{case_id}/assign",
    response_model=APIResponse[CaseAssignmentResponse],
    status_code=status.HTTP_201_CREATED,
)
def assign_investigator(
    case_id: UUID,
    payload: CaseAssignRequest,
    db: Session = Depends(get_db),
) -> APIResponse[CaseAssignmentResponse]:
    """Assign an investigator to a case."""
    assignment = InvestigationService(db).assign_investigator(case_id, payload)
    return APIResponse.ok(data=assignment, message="Investigator assigned")


@router.post(
    "/cases/{case_id}/evidence",
    response_model=APIResponse[EvidenceResponse],
    status_code=status.HTTP_201_CREATED,
)
async def add_case_evidence(
    case_id: UUID,
    title: str = Form(...),
    evidence_type: str = Form(default="document"),
    notes: Optional[str] = Form(default=None),
    uploaded_by: Optional[UUID] = Form(default=None),
    file: Optional[UploadFile] = File(default=None),
    db: Session = Depends(get_db),
) -> APIResponse[EvidenceResponse]:
    """Upload or register evidence for an investigation case."""
    evidence = await InvestigationService(db).add_evidence(
        case_id=case_id,
        title=title,
        evidence_type=evidence_type,
        notes=notes,
        uploaded_by=uploaded_by,
        file=file,
    )
    return APIResponse.ok(data=evidence, message="Evidence attached to case")


@router.post(
    "/cases/{case_id}/logs",
    response_model=APIResponse[InvestigationLogResponse],
    status_code=status.HTTP_201_CREATED,
)
def add_case_log(
    case_id: UUID,
    payload: CaseLogCreateRequest,
    db: Session = Depends(get_db),
) -> APIResponse[InvestigationLogResponse]:
    """Append an audit log entry to an investigation case."""
    log_entry = InvestigationService(db).add_log(case_id, payload)
    return APIResponse.ok(data=log_entry, message="Investigation log recorded")


@router.patch("/cases/{case_id}/status", response_model=APIResponse[InvestigationCaseResponse])
def update_case_status(
    case_id: UUID,
    payload: CaseStatusUpdateRequest,
    db: Session = Depends(get_db),
) -> APIResponse[InvestigationCaseResponse]:
    """Transition the workflow status of an investigation case."""
    case = InvestigationService(db).update_status(case_id, payload)
    return APIResponse.ok(data=case, message="Case status updated")
