# Owner: Chinmay | Module: Tender
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Body, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_db, get_pagination
from app.auth.models import User
from app.core.dependencies import (
    ROLE_ANALYST,
    ROLE_PROCUREMENT_OFFICER,
    ROLE_REVIEWER,
    ROLE_SUPERVISOR,
    require_roles,
)
from app.modules.tender.schemas import (
    LiveBidTickRequest,
    LiveBiddingStateResponse,
    TenderAnalysisResponse,
    TenderAnalyzeRequest,
    TenderCreateRequest,
    TenderDocumentResponse,
    TenderFindingDecisionRequest,
    TenderFindingReviewResponse,
    TenderPublicationReviewResponse,
    TenderResponse,
    TenderStatusUpdateRequest,
    TenderWorkflowIngestResponse,
)
from app.modules.tender.service import TenderService
from app.shared.schemas import APIResponse, PaginatedResponse

router = APIRouter()


@router.post(
    "/ingest-workflow",
    response_model=APIResponse[TenderWorkflowIngestResponse],
    status_code=status.HTTP_201_CREATED,
)
async def ingest_tender_workflow(
    tender_file: UploadFile = File(...),
    reference_code: Optional[str] = Form(default=None),
    title: Optional[str] = Form(default=None),
    department: Optional[str] = Form(default=None),
    estimated_value: Optional[str] = Form(default=None),
    description: Optional[str] = Form(default=None),
    bidding_start_at: Optional[str] = Form(default=None),
    bidding_duration_minutes: Optional[int] = Form(default=None),
    db: Session = Depends(get_db),
) -> APIResponse[TenderWorkflowIngestResponse]:
    """Ingest 1 PDF/DOCX/CSV with tender + bidder + IP details, run pre-bid filtration & awareness, and schedule bidding."""
    result = await TenderService(db).ingest_workflow(
        tender_file=tender_file,
        reference_code=reference_code,
        title=title,
        department=department,
        estimated_value=estimated_value,
        description=description,
        bidding_start_at=bidding_start_at,
        bidding_duration_minutes=bidding_duration_minutes,
    )
    return APIResponse.ok(data=result, message="Pre-bid filtration & awareness workflow completed")


@router.get("/{tender_id}/live-bidding", response_model=APIResponse[LiveBiddingStateResponse])
def get_live_bidding_state(
    tender_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[LiveBiddingStateResponse]:
    """Retrieve pre-bid filtration, time-lock status, live GeM bidding sequence, and leader anomaly graph."""
    state = TenderService(db).get_live_bidding_state(tender_id)
    return APIResponse.ok(data=state, message="Live bidding state retrieved")


@router.post("/{tender_id}/live-bidding/tick", response_model=APIResponse[LiveBiddingStateResponse])
def record_live_bidding_tick(
    tender_id: UUID,
    payload: Optional[LiveBidTickRequest] = Body(default=None),
    db: Session = Depends(get_db),
) -> APIResponse[LiveBiddingStateResponse]:
    """Advance one live GeM-style bid tick and update the leading-company anomaly graph."""
    state = TenderService(db).record_live_bidding_tick(
        tender_id,
        company_name=payload.company_name if payload else None,
        bid_amount=payload.bid_amount if payload else None,
    )
    return APIResponse.ok(data=state, message="Live bid recorded")


@router.post("/{tender_id}/live-bidding/finalize", response_model=APIResponse[LiveBiddingStateResponse])
def finalize_live_bidding(
    tender_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[LiveBiddingStateResponse]:
    """Finalize live bidding, produce post-bidding vigilance report, and persist flagged alerts."""
    state = TenderService(db).finalize_live_bidding(tender_id)
    return APIResponse.ok(data=state, message="Post-bidding vigilance report finalized")


@router.get("/{tender_id}/report/pdf")
def get_consolidated_tender_pdf_report(
    tender_id: UUID,
    disposition: str = Query(default="inline", pattern="^(inline|attachment)$"),
    db: Session = Depends(get_db),
) -> Response:
    """Generate and stream the official A4 TenderGuard procurement vigilance PDF report."""
    from app.modules.tender.pdf_report import build_consolidated_tender_pdf

    pdf_bytes, filename = build_consolidated_tender_pdf(db, tender_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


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
    payload: Optional[TenderAnalyzeRequest] = Body(default=None),
    db: Session = Depends(get_db),
) -> APIResponse[TenderAnalysisResponse]:
    """Run AI risk analysis on a tender."""
    analysis = TenderService(db).analyze_tender(
        tender_id,
        category=payload.category if payload else None,
        allow_synthetic=payload.allow_synthetic if payload else None,
        min_benchmark_sample_size=payload.min_benchmark_sample_size if payload else None,
    )
    return APIResponse.ok(data=analysis, message="Tender analysis completed")


@router.get("/{tender_id}/analysis", response_model=APIResponse[TenderAnalysisResponse])
def get_tender_analysis(
    tender_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[TenderAnalysisResponse]:
    """Retrieve the latest AI analysis for a tender."""
    analysis = TenderService(db).get_analysis(tender_id)
    return APIResponse.ok(data=analysis, message="Tender analysis retrieved")


@router.get("/{tender_id}/review", response_model=APIResponse[TenderPublicationReviewResponse])
def get_tender_publication_review(
    tender_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[TenderPublicationReviewResponse]:
    """Retrieve the structured publication-readiness report, finding reviews, diffs, and approval history."""
    review = TenderService(db).get_publication_review(tender_id)
    return APIResponse.ok(data=review, message="Publication review retrieved")


@router.post(
    "/{tender_id}/findings/{finding_id}/decision",
    response_model=APIResponse[TenderFindingReviewResponse],
)
def decide_tender_finding(
    tender_id: UUID,
    finding_id: UUID,
    payload: TenderFindingDecisionRequest,
    db: Session = Depends(get_db),
) -> APIResponse[TenderFindingReviewResponse]:
    """Record an officer's review decision on an individual Tender Intelligence finding."""
    decision = TenderService(db).record_finding_decision(
        tender_id, finding_id, payload, actor_id=None
    )
    return APIResponse.ok(data=decision, message="Finding decision recorded")


@router.patch("/{tender_id}/status", response_model=APIResponse[TenderResponse])
def update_tender_publication_status(
    tender_id: UUID,
    payload: TenderStatusUpdateRequest,
    db: Session = Depends(get_db),
) -> APIResponse[TenderResponse]:
    """Record an authorized publication status decision for a tender."""
    updated = TenderService(db).update_publication_status(
        tender_id, payload, actor_id=None
    )
    return APIResponse.ok(data=updated, message="Tender publication status updated")
