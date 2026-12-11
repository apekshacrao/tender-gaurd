# Owner: Vishal | Module: Procurement API
"""FastAPI routers for Stage 3 historical tenders, awards, participants, and data metadata."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_db, get_pagination
from app.modules.bidder.dependencies import get_procurement_service
from app.modules.procurement.schemas import (
    APIHealth,
    AwardDetail,
    AwardSummary,
    DataAvailability,
    DataStatistics,
    TenderDetail,
    TenderParticipantsResponse,
    TenderSummary,
)
from app.modules.procurement.service import ProcurementService
from app.shared.schemas import APIResponse, PaginatedResponse

procurement_tenders_router = APIRouter()
tender_subroutes_router = APIRouter()
awards_router = APIRouter()
data_router = APIRouter()


@procurement_tenders_router.get("", response_model=APIResponse[PaginatedResponse[TenderSummary]])
def list_historical_tenders(
    q: Optional[str] = Query(default=None, max_length=120, description="Search tender ID, ref no, or title"),
    tender_id: Optional[str] = Query(default=None, max_length=128, description="Exact tender ID filter"),
    organisation: Optional[str] = Query(default=None, max_length=120, description="Organisation substring"),
    state: Optional[str] = Query(default=None, max_length=80, description="Location/state substring"),
    status: Optional[str] = Query(default=None, max_length=64, description="Tender status filter"),
    published_from: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    published_to: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    sort_by: Optional[str] = Query(
        default=None,
        pattern="^(published_date|closing_date|emd_amount|title|tender_id)$",
    ),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    pagination: PaginationParams = Depends(get_pagination),
    service: ProcurementService = Depends(get_procurement_service),
) -> APIResponse[PaginatedResponse[TenderSummary]]:
    """List historical procurement tenders from Stage 3 `integrated_tenders` Parquet files."""
    data = service.list_tenders(
        page=pagination.page,
        page_size=pagination.page_size,
        search=q,
        tender_id=tender_id,
        organisation=organisation,
        state=state,
        status=status,
        published_from=published_from,
        published_to=published_to,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    return APIResponse.ok(data=data, message="Historical tenders retrieved")


@procurement_tenders_router.get("/{tender_id}", response_model=APIResponse[TenderDetail])
def get_historical_tender(
    tender_id: str,
    service: ProcurementService = Depends(get_procurement_service),
) -> APIResponse[TenderDetail]:
    """Retrieve a historical procurement tender by `tender_id` or `internal_id`."""
    detail = service.get_tender(tender_id)
    return APIResponse.ok(data=detail, message="Historical tender retrieved")


@procurement_tenders_router.get(
    "/{tender_id}/awards",
    response_model=APIResponse[PaginatedResponse[AwardSummary]],
)
def get_historical_tender_awards(
    tender_id: str,
    pagination: PaginationParams = Depends(get_pagination),
    service: ProcurementService = Depends(get_procurement_service),
) -> APIResponse[PaginatedResponse[AwardSummary]]:
    """List Stage 3 Award-of-Contract records associated with a historical tender."""
    data = service.list_tender_awards(tender_id, pagination.page, pagination.page_size)
    return APIResponse.ok(data=data, message="Tender awards retrieved")


@procurement_tenders_router.get(
    "/{tender_id}/participants",
    response_model=APIResponse[TenderParticipantsResponse],
)
def get_historical_tender_participants(
    tender_id: str,
    db: Session = Depends(get_db),
    service: ProcurementService = Depends(get_procurement_service),
) -> APIResponse[TenderParticipantsResponse]:
    """List observed participants and selected winning bidders for a historical tender."""
    data = service.get_tender_participants(tender_id, db=db)
    return APIResponse.ok(data=data, message="Tender participants retrieved")


@tender_subroutes_router.get(
    "/{tender_id}/awards",
    response_model=APIResponse[PaginatedResponse[AwardSummary]],
)
def get_tender_awards_bridge(
    tender_id: str,
    pagination: PaginationParams = Depends(get_pagination),
    service: ProcurementService = Depends(get_procurement_service),
) -> APIResponse[PaginatedResponse[AwardSummary]]:
    """List Stage 3 Award-of-Contract records for a tender ID."""
    data = service.list_tender_awards(tender_id, pagination.page, pagination.page_size)
    return APIResponse.ok(data=data, message="Tender awards retrieved")


@tender_subroutes_router.get(
    "/{tender_id}/participants",
    response_model=APIResponse[TenderParticipantsResponse],
)
def get_tender_participants_bridge(
    tender_id: str,
    db: Session = Depends(get_db),
    service: ProcurementService = Depends(get_procurement_service),
) -> APIResponse[TenderParticipantsResponse]:
    """List known operational bidders and Stage 3 selected/awarded entities for a tender."""
    data = service.get_tender_participants(tender_id, db=db)
    return APIResponse.ok(data=data, message="Tender participants retrieved")


@awards_router.get("", response_model=APIResponse[PaginatedResponse[AwardSummary]])
def list_awards(
    q: Optional[str] = Query(default=None, max_length=120, description="Search award/tender/bidder"),
    tender_id: Optional[str] = Query(default=None, max_length=128),
    organisation: Optional[str] = Query(default=None, max_length=120),
    bidder_id: Optional[str] = Query(default=None, max_length=128),
    resolution_status: Optional[str] = Query(
        default=None,
        pattern="^(resolved|needs_review|unresolved)$",
    ),
    date_from: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    date_to: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    sort_by: Optional[str] = Query(
        default=None,
        pattern="^(contract_date|aoc_date|contract_value|bids_received|internal_id)$",
    ),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    pagination: PaginationParams = Depends(get_pagination),
    service: ProcurementService = Depends(get_procurement_service),
) -> APIResponse[PaginatedResponse[AwardSummary]]:
    """List Award-of-Contract records from Stage 3 `award_records` Parquet files."""
    data = service.list_awards(
        page=pagination.page,
        page_size=pagination.page_size,
        search=q,
        tender_id=tender_id,
        organisation=organisation,
        bidder_id=bidder_id,
        resolution_status=resolution_status,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    return APIResponse.ok(data=data, message="Award records retrieved")


@awards_router.get("/{award_id}", response_model=APIResponse[AwardDetail])
def get_award(
    award_id: str,
    service: ProcurementService = Depends(get_procurement_service),
) -> APIResponse[AwardDetail]:
    """Retrieve a single Award-of-Contract record by `internal_id`."""
    detail = service.get_award(award_id)
    return APIResponse.ok(data=detail, message="Award record retrieved")


@data_router.get("/health", response_model=APIResponse[APIHealth])
def get_data_health(
    db: Session = Depends(get_db),
    service: ProcurementService = Depends(get_procurement_service),
) -> APIResponse[APIHealth]:
    """Report PostgreSQL and Stage 3 analytical data readiness without exposing paths."""
    health = service.get_api_health(db=db)
    return APIResponse.ok(data=health, message="API health status retrieved")


@data_router.get("/availability", response_model=APIResponse[DataAvailability])
def get_data_availability(
    db: Session = Depends(get_db),
    service: ProcurementService = Depends(get_procurement_service),
) -> APIResponse[DataAvailability]:
    """Report availability of PostgreSQL and Stage 3 Parquet sources."""
    data = service.get_availability(db=db)
    return APIResponse.ok(data=data, message="Data availability retrieved")


@data_router.get("/statistics", response_model=APIResponse[DataStatistics])
def get_data_statistics(
    service: ProcurementService = Depends(get_procurement_service),
) -> APIResponse[DataStatistics]:
    """Return cached Stage 3 dataset statistics and Parquet footer record counts."""
    stats = service.get_statistics()
    return APIResponse.ok(data=stats, message="Data statistics retrieved")
