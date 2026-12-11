# Owner: Vishal | Module: Company Registry API
"""Service layer for Stage 3 MCA registered company profiles."""

from __future__ import annotations

from typing import Optional

from app.modules.company.repository import CompanyProfileRepository
from app.modules.company.schemas import CompanyProfile, CompanySummary
from app.shared.exceptions import BadRequestException, NotFoundException, TenderGuardException
from app.shared.schemas import PaginatedResponse


class DataUnavailableException(TenderGuardException):
    """Raised when a required Stage 3 analytical dataset is not available on disk."""

    def __init__(self, message: str = "Analytical dataset is currently unavailable") -> None:
        super().__init__(
            message=message,
            code="DATA_SOURCE_UNAVAILABLE",
            status_code=503,
        )


def _to_summary(row: dict) -> CompanySummary:
    return CompanySummary(
        company_id=str(row.get("cin_normalized") or ""),
        company_name=row.get("company_name_raw"),
        company_name_clean=row.get("company_name_clean"),
        company_status=row.get("company_status"),
        registered_state=row.get("registered_state_clean"),
        date_of_registration=row.get("date_of_registration_iso"),
        authorized_capital=row.get("authorized_cap_num"),
        paidup_capital=row.get("paidup_capital_num"),
    )


class CompanyService:
    """Coordinates read-only queries against Stage 3 company profile datasets."""

    def __init__(self, repo: Optional[CompanyProfileRepository] = None) -> None:
        self.repo = repo or CompanyProfileRepository()

    def list_companies(
        self,
        *,
        page: int,
        page_size: int,
        search: Optional[str] = None,
        state: Optional[str] = None,
        company_status: Optional[str] = None,
        sort_by: Optional[str] = None,
        sort_order: str = "asc",
    ) -> PaginatedResponse[CompanySummary]:
        if not self.repo.is_available():
            raise DataUnavailableException("Registered companies dataset is not currently available")
        if sort_order.lower() not in {"asc", "desc"}:
            raise BadRequestException("sort_order must be 'asc' or 'desc'")

        offset = (page - 1) * page_size
        rows, total = self.repo.list_companies(
            offset=offset,
            limit=page_size,
            search=search,
            state=state,
            company_status=company_status,
            sort_by=sort_by,
            sort_order=sort_order,
        )
        return PaginatedResponse(
            items=[_to_summary(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_company(self, company_id: str) -> CompanyProfile:
        if not self.repo.is_available():
            raise DataUnavailableException("Registered companies dataset is not currently available")
        cleaned = company_id.strip()
        if not cleaned or len(cleaned) > 64:
            raise BadRequestException("Invalid company identifier")

        row = self.repo.get_company_by_cin(cleaned)
        if not row:
            raise NotFoundException(f"Registered company '{cleaned}' was not found")

        return CompanyProfile(
            company_id=str(row.get("cin_normalized") or cleaned.upper()),
            company_name=row.get("company_name_raw"),
            company_name_clean=row.get("company_name_clean"),
            company_status=row.get("company_status"),
            registered_state=row.get("registered_state_clean"),
            date_of_registration=row.get("date_of_registration_iso"),
            authorized_capital=row.get("authorized_cap_num"),
            paidup_capital=row.get("paidup_capital_num"),
            company_name_match_key=row.get("company_name_match_key"),
            registered_office_address=row.get("registered_office_address_clean"),
        )
