# Owner: Vishal | Module: Bidder Analytical API
"""FastAPI dependency providers for Stage 4 analytical Parquet repositories and services."""

from __future__ import annotations

from fastapi import Depends

from app.modules.bidder.analytical_repository import AnalyticalBidderRepository
from app.modules.bidder.analytical_service import AnalyticalBidderService
from app.modules.company.repository import CompanyProfileRepository
from app.modules.company.service import CompanyService
from app.modules.procurement.parquet_store import AnalyticalDataPaths
from app.modules.procurement.repository import (
    AwardRepository,
    DataMetadataRepository,
    ProcurementTenderRepository,
)
from app.modules.procurement.service import ProcurementService


def get_analytical_data_paths() -> AnalyticalDataPaths:
    """Resolve Stage 3 analytical data paths from settings (overridable in tests)."""
    return AnalyticalDataPaths.from_settings()


def get_company_service(
    paths: AnalyticalDataPaths = Depends(get_analytical_data_paths),
) -> CompanyService:
    """Provide a CompanyService backed by configured Stage 3 Parquet/SQLite paths."""
    return CompanyService(CompanyProfileRepository(paths))


def get_analytical_bidder_service(
    paths: AnalyticalDataPaths = Depends(get_analytical_data_paths),
) -> AnalyticalBidderService:
    """Provide an AnalyticalBidderService backed by configured Stage 3 paths."""
    return AnalyticalBidderService(
        repo=AnalyticalBidderRepository(paths),
        company_repo=CompanyProfileRepository(paths),
    )


def get_procurement_service(
    paths: AnalyticalDataPaths = Depends(get_analytical_data_paths),
) -> ProcurementService:
    """Provide a ProcurementService backed by configured Stage 3 paths."""
    return ProcurementService(
        tender_repo=ProcurementTenderRepository(paths),
        award_repo=AwardRepository(paths),
        meta_repo=DataMetadataRepository(paths),
    )
