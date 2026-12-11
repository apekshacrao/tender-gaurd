# Owner: Sushanth | Module: Investigation
from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status as http_status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.auth.models import User
from app.core.dependencies import (
    ROLE_ANALYST,
    ROLE_SUPERVISOR,
    ROLE_VIGILANCE_OFFICER,
    require_roles,
)
from app.database.session import get_db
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

router = APIRouter(prefix="/investigations", tags=["Investigations"])


@router.post(
    "/cases",
    response_model=APIResponse[CaseOut],
    status_code=http_status.HTTP_201_CREATED,
)
def create_case(
    payload: CaseCreateRequest,
    db: Session = Depends(get_db),
) -> APIResponse[CaseOut]:
    case = InvestigationService(db).create_case(payload)
    return APIResponse.ok(
        data=CaseOut.model_validate(case),
        message="Investigation case created",
    )


@router.get(
    "/cases",
    response_model=APIResponse[PaginatedResponse[CaseOut]],
)
def list_cases(
    status: Optional[InvestigationStatus] = Query(default=None),
    priority: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
) -> APIResponse[PaginatedResponse[CaseOut]]:
    result = InvestigationService(db).list_cases(
        status=status,
        priority=priority,
        page=page,
        page_size=page_size,
    )
    data = PaginatedResponse[CaseOut](
        items=[CaseOut.model_validate(case) for case in result["items"]],
        total=result["total"],
        page=result["page"],
        page_size=result["page_size"],
    )
    return APIResponse.ok(data=data, message="Investigation cases retrieved")


@router.get(
    "/cases/{case_id}",
    response_model=APIResponse[CaseOut],
)
def get_case(
    case_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[CaseOut]:
    case = InvestigationService(db).get_case(case_id)
    return APIResponse.ok(
        data=CaseOut.model_validate(case),
        message="Investigation case retrieved",
    )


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
    return APIResponse.ok(
        data=CaseOut.model_validate(case),
        message="Officer assigned",
    )


@router.post(
    "/cases/{case_id}/evidence",
    response_model=APIResponse[EvidenceOut],
    status_code=http_status.HTTP_201_CREATED,
)
def add_evidence(
    case_id: UUID,
    payload: EvidenceCreateRequest,
    db: Session = Depends(get_db),
) -> APIResponse[EvidenceOut]:
    evidence = InvestigationService(db).add_evidence(case_id, payload)
    return APIResponse.ok(
        data=EvidenceOut.model_validate(evidence),
        message="Evidence attached to case",
    )


@router.post(
    "/cases/{case_id}/evidence/upload",
    response_model=APIResponse[EvidenceOut],
    status_code=http_status.HTTP_201_CREATED,
)
async def upload_case_evidence(
    case_id: UUID,
    file: UploadFile = File(...),
    evidence_type: str = Form(default="document"),
    description: str = Form(default=""),
    source_reference: Optional[str] = Form(default=None),
    linked_finding: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
) -> APIResponse[EvidenceOut]:
    evidence = await InvestigationService(db).attach_evidence_file(
        case_id,
        file=file,
        evidence_type=evidence_type,
        description=description,
        source_reference=source_reference,
        linked_finding=linked_finding,
    )
    return APIResponse.ok(
        data=EvidenceOut.model_validate(evidence),
        message="Evidence file uploaded to case",
    )


@router.get("/cases/{case_id}/evidence/{evidence_id}/download")
def download_case_evidence(
    case_id: UUID,
    evidence_id: UUID,
    db: Session = Depends(get_db),
) -> FileResponse:
    path, file_name, media_type = InvestigationService(db).get_evidence_file(case_id, evidence_id)
    return FileResponse(path=path, filename=file_name, media_type=media_type)


@router.patch(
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
    return APIResponse.ok(
        data=EvidenceOut.model_validate(evidence),
        message="Evidence verification updated",
    )


@router.post(
    "/cases/{case_id}/logs",
    response_model=APIResponse[LogOut],
    status_code=http_status.HTTP_201_CREATED,
)
def add_log(
    case_id: UUID,
    payload: LogCreateRequest,
    db: Session = Depends(get_db),
) -> APIResponse[LogOut]:
    log_entry = InvestigationService(db).add_log(case_id, payload)
    return APIResponse.ok(
        data=LogOut.model_validate(log_entry),
        message="Investigation log recorded",
    )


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
    return APIResponse.ok(
        data=CaseOut.model_validate(case),
        message="Case status updated",
    )


@router.post(
    "/ingest/bidder-alert",
    response_model=APIResponse[CaseOut],
    status_code=http_status.HTTP_201_CREATED,
)
def ingest_bidder_alert(
    alert: BidderAlertPayload,
    db: Session = Depends(get_db),
) -> APIResponse[CaseOut]:
    case = InvestigationService(db).ingest_bidder_alert(alert)
    return APIResponse.ok(
        data=CaseOut.model_validate(case),
        message="Bidder alert ingested",
    )


@router.post(
    "/ingest/contract-alert",
    response_model=APIResponse[CaseOut],
    status_code=http_status.HTTP_201_CREATED,
)
def ingest_contract_alert(
    alert: ContractAlertPayload,
    db: Session = Depends(get_db),
) -> APIResponse[CaseOut]:
    case = InvestigationService(db).ingest_contract_alert(alert)
    return APIResponse.ok(
        data=CaseOut.model_validate(case),
        message="Contract alert ingested",
    )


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
    "/cases/{case_id}/dossier-report",
    response_model=APIResponse[dict[str, Any]],
)
def get_dossier_report(
    case_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[dict[str, Any]]:
    report = InvestigationService(db).get_dossier_report(case_id)
    return APIResponse.ok(data=report, message="Vigilance dossier generated")
