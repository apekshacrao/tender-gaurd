# Owner: Chinmay | Module: Tender
from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_db, get_pagination
from app.modules.tender.schemas import (
    TenderAnalysisResponse,
    TenderCreateRequest,
    TenderDocumentResponse,
    TenderResponse,
)
from app.modules.tender.service import TenderService
from app.shared.schemas import APIResponse, PaginatedResponse

router = APIRouter()


@router.post(
    "/",
    response_model=APIResponse[TenderResponse],
    status_code=status.HTTP_201_CREATED,
)
def create_tender(
    payload: TenderCreateRequest,
    db: Session = Depends(get_db),
) -> APIResponse[TenderResponse]:
    """Create a new procurement tender."""
    tender = TenderService(db).create_tender(payload)
    return APIResponse.ok(data=tender, message="Tender created successfully")


@router.get("/", response_model=APIResponse[PaginatedResponse[TenderResponse]])
def list_tenders(
    pagination: PaginationParams = Depends(get_pagination),
    db: Session = Depends(get_db),
) -> APIResponse[PaginatedResponse[TenderResponse]]:
    """List tenders with pagination."""
    data = TenderService(db).list_tenders(pagination.page, pagination.page_size)
    return APIResponse.ok(data=data, message="Tenders retrieved")


@router.get("/{tender_id}", response_model=APIResponse[TenderResponse])
def get_tender(
    tender_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[TenderResponse]:
    """Get tender details by UUID."""
    tender = TenderService(db).get_tender(tender_id)
    return APIResponse.ok(data=tender, message="Tender retrieved")


@router.post(
    "/{tender_id}/documents",
    response_model=APIResponse[TenderDocumentResponse],
    status_code=status.HTTP_201_CREATED,
)
async def upload_tender_document(
    tender_id: UUID,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> APIResponse[TenderDocumentResponse]:
    """Upload and parse a tender RFP document."""
    doc = await TenderService(db).upload_document(tender_id, file)
    return APIResponse.ok(data=doc, message="Tender document uploaded")


@router.post("/{tender_id}/analyze", response_model=APIResponse[TenderAnalysisResponse])
def analyze_tender(
    tender_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[TenderAnalysisResponse]:
    """Run AI risk analysis on a tender."""
    analysis = TenderService(db).analyze_tender(tender_id)
    return APIResponse.ok(data=analysis, message="Tender analysis completed")


@router.get("/{tender_id}/analysis", response_model=APIResponse[TenderAnalysisResponse])
def get_tender_analysis(
    tender_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[TenderAnalysisResponse]:
    """Retrieve the latest AI analysis for a tender."""
    analysis = TenderService(db).get_analysis(tender_id)
    return APIResponse.ok(data=analysis, message="Tender analysis retrieved")
