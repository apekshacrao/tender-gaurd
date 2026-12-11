# Owner: Vishal | Module: Company Registry API
"""FastAPI router exposing Stage 3 MCA registered company profiles."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.api.deps import PaginationParams, get_pagination
from app.modules.bidder.dependencies import get_company_service
from app.modules.company.schemas import CompanyProfile, CompanySummary
from app.modules.company.service import CompanyService
from app.shared.schemas import APIResponse, PaginatedResponse

router = APIRouter()


@router.get("", response_model=APIResponse[PaginatedResponse[CompanySummary]])
def list_registered_companies(
    q: Optional[str] = Query(default=None, max_length=120, description="Search by company name or CIN"),
    state: Optional[str] = Query(default=None, max_length=64, description="Filter by registered state"),
    status: Optional[str] = Query(default=None, max_length=64, description="Filter by company status"),
    sort_by: Optional[str] = Query(
        default=None,
        pattern="^(company_id|company_name|date_of_registration|authorized_capital|paidup_capital|registered_state)$",
        description="Optional sort column",
    ),
    sort_order: str = Query(default="asc", pattern="^(asc|desc)$"),
    pagination: PaginationParams = Depends(get_pagination),
    service: CompanyService = Depends(get_company_service),
) -> APIResponse[PaginatedResponse[CompanySummary]]:
    """List MCA registered companies from Stage 3 `company_profiles` Parquet files."""
    data = service.list_companies(
        page=pagination.page,
        page_size=pagination.page_size,
        search=q,
        state=state,
        company_status=status,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    return APIResponse.ok(data=data, message="Registered companies retrieved")


@router.get("/{company_id}", response_model=APIResponse[CompanyProfile])
def get_registered_company(
    company_id: str,
    service: CompanyService = Depends(get_company_service),
) -> APIResponse[CompanyProfile]:
    """Retrieve a registered company profile by normalized CIN."""
    profile = service.get_company(company_id)
    return APIResponse.ok(data=profile, message="Registered company profile retrieved")
