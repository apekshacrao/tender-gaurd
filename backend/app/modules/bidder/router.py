# Owner: Vishal | Module: Bidder
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_db, get_pagination
from app.modules.bidder.schemas import (
    BidCreateRequest,
    BidResponse,
    BidderAlertResponse,
    CompanyCreateRequest,
    CompanyResponse,
    TenderBidAnalysisResponse,
)
from app.modules.bidder.service import BidderService
from app.shared.schemas import APIResponse, PaginatedResponse

router = APIRouter()


@router.post(
    "/companies",
    response_model=APIResponse[CompanyResponse],
    status_code=status.HTTP_201_CREATED,
)
def create_company(
    payload: CompanyCreateRequest,
    db: Session = Depends(get_db),
) -> APIResponse[CompanyResponse]:
    """Register a vendor company."""
    company = BidderService(db).create_company(payload)
    return APIResponse.ok(data=company, message="Company registered")


@router.get("/companies", response_model=APIResponse[PaginatedResponse[CompanyResponse]])
def list_companies(
    pagination: PaginationParams = Depends(get_pagination),
    db: Session = Depends(get_db),
) -> APIResponse[PaginatedResponse[CompanyResponse]]:
    """List vendor companies."""
    data = BidderService(db).list_companies(pagination.page, pagination.page_size)
    return APIResponse.ok(data=data, message="Companies retrieved")


@router.get("/companies/{company_id}", response_model=APIResponse[CompanyResponse])
def get_company(
    company_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[CompanyResponse]:
    """Retrieve a vendor company by UUID."""
    company = BidderService(db).get_company(company_id)
    return APIResponse.ok(data=company, message="Company retrieved")


@router.post(
    "/bids",
    response_model=APIResponse[BidResponse],
    status_code=status.HTTP_201_CREATED,
)
def submit_bid(
    payload: BidCreateRequest,
    db: Session = Depends(get_db),
) -> APIResponse[BidResponse]:
    """Submit a bid for a tender."""
    bid = BidderService(db).submit_bid(payload)
    return APIResponse.ok(data=bid, message="Bid submitted")


@router.get("/tenders/{tender_id}/bids", response_model=APIResponse[list[BidResponse]])
def list_tender_bids(
    tender_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[list[BidResponse]]:
    """List all bids submitted against a tender."""
    bids = BidderService(db).list_tender_bids(tender_id)
    return APIResponse.ok(data=bids, message="Tender bids retrieved")


@router.post("/tenders/{tender_id}/analyze", response_model=APIResponse[TenderBidAnalysisResponse])
def analyze_tender_bids(
    tender_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[TenderBidAnalysisResponse]:
    """Analyze bids for a tender to detect cartels and collusion."""
    result = BidderService(db).analyze_tender_bids(tender_id)
    return APIResponse.ok(data=result, message="Bidder analysis completed")


@router.get("/alerts", response_model=APIResponse[PaginatedResponse[BidderAlertResponse]])
def list_alerts(
    pagination: PaginationParams = Depends(get_pagination),
    db: Session = Depends(get_db),
) -> APIResponse[PaginatedResponse[BidderAlertResponse]]:
    """List bidder and cartel alerts."""
    data = BidderService(db).list_alerts(pagination.page, pagination.page_size)
    return APIResponse.ok(data=data, message="Bidder alerts retrieved")


@router.get("/alerts/{alert_id}", response_model=APIResponse[BidderAlertResponse])
def get_alert(
    alert_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[BidderAlertResponse]:
    """Retrieve a specific bidder alert."""
    alert = BidderService(db).get_alert(alert_id)
    return APIResponse.ok(data=alert, message="Bidder alert retrieved")
