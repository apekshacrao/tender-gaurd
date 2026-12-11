# Owner: Vishal | Module: Bidder
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_db, get_pagination
from app.auth.models import User
from app.core.dependencies import (
    ROLE_ANALYST,
    ROLE_PROCUREMENT_OFFICER,
    ROLE_SUPERVISOR,
    ROLE_VIGILANCE_OFFICER,
    require_roles,
)
from app.modules.bidder.analytical_service import AnalyticalBidderService
from app.modules.bidder.dependencies import get_analytical_bidder_service
from app.modules.bidder.intelligence.router import bidder_intelligence_router
from app.modules.bidder.schemas import (
    BidCreateRequest,
    BidResponse,
    BidderAlertResponse,
    BidderAward,
    BidderFeatureDetail,
    BidderHistory,
    BidderParticipation,
    BidderProfile,
    BidderRelationship,
    BidderSummary,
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


# --- Stage 4 Analytical Bidder Endpoints (Stage 3 Parquet + Feature Store) ---


@router.get("", response_model=APIResponse[PaginatedResponse[BidderSummary]])
def list_bidders(
    q: Optional[str] = Query(default=None, max_length=120, description="Search by bidder name, key, or CIN"),
    resolved_only: Optional[bool] = Query(default=None, description="Filter by CIN resolution status"),
    min_awards: Optional[int] = Query(default=None, ge=0, description="Minimum award count"),
    sort_by: Optional[str] = Query(
        default=None,
        pattern="^(bidder_id|bidder_name|awards_received_count|observed_tenders_count|unique_organisations_count|total_awarded_value|avg_contract_value|last_award_date)$",
    ),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    pagination: PaginationParams = Depends(get_pagination),
    service: AnalyticalBidderService = Depends(get_analytical_bidder_service),
) -> APIResponse[PaginatedResponse[BidderSummary]]:
    """List analytical bidders backed by Stage 3 `bidder_features.parquet`."""
    data = service.list_bidders(
        page=pagination.page,
        page_size=pagination.page_size,
        search=q,
        resolved_only=resolved_only,
        min_awards=min_awards,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    return APIResponse.ok(data=data, message="Bidders retrieved")


@router.get(
    "/{bidder_id}/participations",
    response_model=APIResponse[PaginatedResponse[BidderParticipation]],
)
def get_bidder_participations(
    bidder_id: str,
    tender_id: Optional[str] = Query(default=None, max_length=128),
    date_from: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    date_to: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    sort_by: Optional[str] = Query(
        default="contract_date",
        pattern="^(contract_date|aoc_date|contract_value|tender_id)$",
    ),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    pagination: PaginationParams = Depends(get_pagination),
    service: AnalyticalBidderService = Depends(get_analytical_bidder_service),
) -> APIResponse[PaginatedResponse[BidderParticipation]]:
    """List observed participation records for a bidder (selected/winning AOC scope)."""
    data = service.list_bidder_participations(
        bidder_id,
        page=pagination.page,
        page_size=pagination.page_size,
        tender_id=tender_id,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    return APIResponse.ok(data=data, message="Bidder participations retrieved")


@router.get(
    "/{bidder_id}/awards",
    response_model=APIResponse[PaginatedResponse[BidderAward]],
)
def get_bidder_awards(
    bidder_id: str,
    tender_id: Optional[str] = Query(default=None, max_length=128),
    organisation: Optional[str] = Query(default=None, max_length=120),
    date_from: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    date_to: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    sort_by: Optional[str] = Query(
        default="contract_date",
        pattern="^(contract_date|aoc_date|contract_value|tender_id)$",
    ),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    pagination: PaginationParams = Depends(get_pagination),
    service: AnalyticalBidderService = Depends(get_analytical_bidder_service),
) -> APIResponse[PaginatedResponse[BidderAward]]:
    """List Award-of-Contract records won by the specified bidder."""
    data = service.list_bidder_awards(
        bidder_id,
        page=pagination.page,
        page_size=pagination.page_size,
        tender_id=tender_id,
        organisation=organisation,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    return APIResponse.ok(data=data, message="Bidder awards retrieved")


@router.get("/{bidder_id}/history", response_model=APIResponse[BidderHistory])
def get_bidder_history(
    bidder_id: str,
    limit: int = Query(default=20, ge=1, le=100, description="Max recent records per section"),
    service: AnalyticalBidderService = Depends(get_analytical_bidder_service),
) -> APIResponse[BidderHistory]:
    """Retrieve a consolidated profile, participation, and award history view for a bidder."""
    history = service.get_bidder_history(bidder_id, limit=limit)
    return APIResponse.ok(data=history, message="Bidder history retrieved")


@router.get(
    "/{bidder_id}/relationships",
    response_model=APIResponse[PaginatedResponse[BidderRelationship]],
)
def get_bidder_relationships(
    bidder_id: str,
    relationship_type: Optional[str] = Query(default=None, max_length=64),
    pagination: PaginationParams = Depends(get_pagination),
    service: AnalyticalBidderService = Depends(get_analytical_bidder_service),
) -> APIResponse[PaginatedResponse[BidderRelationship]]:
    """List evidence-backed structural relationships for a bidder (analytical signals, not collusion claims)."""
    data = service.list_bidder_relationships(
        bidder_id,
        page=pagination.page,
        page_size=pagination.page_size,
        relationship_type=relationship_type,
    )
    return APIResponse.ok(data=data, message="Bidder relationships retrieved")


@router.get("/{bidder_id}/features", response_model=APIResponse[BidderFeatureDetail])
def get_bidder_features(
    bidder_id: str,
    service: AnalyticalBidderService = Depends(get_analytical_bidder_service),
) -> APIResponse[BidderFeatureDetail]:
    """Retrieve read-only Stage 3 engineered bidder features with dictionary metadata and caveats."""
    features = service.get_bidder_features(bidder_id)
    return APIResponse.ok(data=features, message="Bidder engineered features retrieved")


router.include_router(bidder_intelligence_router)


@router.get("/{bidder_id}", response_model=APIResponse[BidderProfile])
def get_bidder_profile(
    bidder_id: str,
    service: AnalyticalBidderService = Depends(get_analytical_bidder_service),
) -> APIResponse[BidderProfile]:
    """Retrieve an analytical bidder profile by entity key or normalized CIN."""
    profile = service.get_bidder_profile(bidder_id)
    return APIResponse.ok(data=profile, message="Bidder profile retrieved")
