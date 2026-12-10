# Owner: Sushanth | Module: Investigation
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_db, get_pagination
from app.modules.investigation.schemas import (
    BidderAlertPayload,
    CaseAssignRequest,
    CaseCreateRequest,
    CaseOut,
    ContractAlertPayload,
    EvidenceCreateRequest,
    EvidenceOut,
    EvidenceVerifyRequest,
    LogCreateRequest,
    LogOut,
    StatusUpdateRequest,
)
from app.modules.investigation.service import InvestigationService
from app.shared.enums import InvestigationStatus
from app.shared.schemas import APIResponse, PaginatedResponse

router = APIRouter()


@router.post(
    "/cases",
    response_model=APIResponse[CaseOut],
    status_code=status.HTTP_201_CREATED,
)
def create_case(
    payload: CaseCreateRequest,
    db: Session = Depends(get_db),
) -> APIResponse[CaseOut]:
    case = InvestigationService(db).create_case(payload)
    return APIResponse.ok(data=case, message="Investigation case opened")


@router.post(
    "/alerts/bidder",
    response_model=APIResponse[CaseOut],
    status_code=status.HTTP_201_CREATED,
)
def ingest_bidder_alert(
    alert: BidderAlertPayload,
    db: Session = Depends(get_db),
) -> APIResponse[CaseOut]:
    case = InvestigationService(db).ingest_bidder_alert(alert)
    return APIResponse.ok(data=case, message="Bidder alert processed")


@router.post(
    "/alerts/contracts",
    response_model=APIResponse[CaseOut],
    status_code=status.HTTP_201_CREATED,
)
def ingest_contract_alert(
    alert: ContractAlertPayload,
    db: Session = Depends(get_db),
) -> APIResponse[CaseOut]:
    case = InvestigationService(db).ingest_contract_alert(alert)
    return APIResponse.ok(data=case, message="Contract alert processed")


@router.get(
    "/cases",
    response_model=APIResponse[PaginatedResponse[CaseOut]],
)
def list_cases(
    status_filter: Optional[InvestigationStatus] = Query(default=None, alias="status"),
    priority: Optional[str] = Query(default=None),
    pagination: PaginationParams = Depends(get_pagination),
    db: Session = Depends(get_db),
) -> APIResponse[PaginatedResponse[CaseOut]]:
    data = InvestigationService(db).list_cases(
        status=status_filter,
        priority=priority,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    page = PaginatedResponse[CaseOut](**data)
    return APIResponse.ok(data=page, message="Investigation cases retrieved")


@router.get(
    "/cases/{case_id}",
    response_model=APIResponse[CaseOut],
)
def get_case(
    case_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[CaseOut]:
    case = InvestigationService(db).get_case(case_id)
    return APIResponse.ok(data=case, message="Investigation case retrieved")


@router.post(
    "/cases/{case_id}/assign",
    response_model=APIResponse[CaseOut],
)
def assign_officer(
    case_id: UUID,
    payload: CaseAssignRequest,
    db: Session = Depends(get_db),
) -> APIResponse[CaseOut]:
    case = InvestigationService(db).assign_officer(case_id, payload)
    return APIResponse.ok(data=case, message="Officer assigned")


@router.post(
    "/cases/{case_id}/evidence",
    response_model=APIResponse[EvidenceOut],
    status_code=status.HTTP_201_CREATED,
)
def add_evidence(
    case_id: UUID,
    payload: EvidenceCreateRequest,
    db: Session = Depends(get_db),
) -> APIResponse[EvidenceOut]:
    evidence = InvestigationService(db).add_evidence(case_id, payload)
    return APIResponse.ok(data=evidence, message="Evidence attached to case")


@router.post(
    "/cases/{case_id}/evidence/{evidence_id}/verify",
    response_model=APIResponse[EvidenceOut],
)
def verify_evidence(
    case_id: UUID,
    evidence_id: UUID,
    payload: EvidenceVerifyRequest,
    db: Session = Depends(get_db),
) -> APIResponse[EvidenceOut]:
    evidence = InvestigationService(db).verify_evidence(
        case_id, evidence_id, payload
    )
    return APIResponse.ok(data=evidence, message="Evidence verification updated")


@router.post(
    "/cases/{case_id}/logs",
    response_model=APIResponse[LogOut],
    status_code=status.HTTP_201_CREATED,
)
def add_log(
    case_id: UUID,
    payload: LogCreateRequest,
    db: Session = Depends(get_db),
) -> APIResponse[LogOut]:
    log_entry = InvestigationService(db).add_log(case_id, payload)
    return APIResponse.ok(data=log_entry, message="Investigation log recorded")


@router.patch(
    "/cases/{case_id}/status",
    response_model=APIResponse[CaseOut],
)
def update_status(
    case_id: UUID,
    payload: StatusUpdateRequest,
    db: Session = Depends(get_db),
) -> APIResponse[CaseOut]:
    case = InvestigationService(db).update_status(case_id, payload)
    return APIResponse.ok(data=case, message="Case status updated")


@router.get(
    "/cases/{case_id}/ai-brief",
    response_model=APIResponse[dict[str, str]],
)
def get_ai_brief(
    case_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[dict[str, str]]:
    brief = InvestigationService(db).get_ai_brief(case_id)
    return APIResponse.ok(data=brief, message="AI brief generated")


@router.get(
    "/cases/{case_id}/dossier",
    response_model=APIResponse[dict[str, object]],
)
def get_dossier_report(
    case_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[dict[str, object]]:
    dossier = InvestigationService(db).get_dossier_report(case_id)
    return APIResponse.ok(data=dossier, message="Vigilance dossier generated")
