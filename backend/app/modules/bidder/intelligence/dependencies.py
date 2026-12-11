# Owner: Vishal | Module: Bidder Intelligence (Stage 6)
"""FastAPI dependency providers for the Stage 6 Bidder Intelligence engine."""

from __future__ import annotations

from fastapi import Depends

from app.modules.bidder.analytical_repository import AnalyticalBidderRepository
from app.modules.bidder.dependencies import get_analytical_data_paths
from app.modules.bidder.intelligence.service import BidderIntelligenceService
from app.modules.bidder.ml.registry import ModelRegistry
from app.modules.procurement.parquet_store import AnalyticalDataPaths


def get_model_registry() -> ModelRegistry:
    """Resolve Stage 5 / 5.1 model registry (overridable in tests)."""
    return ModelRegistry()


def get_bidder_intelligence_service(
    paths: AnalyticalDataPaths = Depends(get_analytical_data_paths),
    registry: ModelRegistry = Depends(get_model_registry),
) -> BidderIntelligenceService:
    """Provide a BidderIntelligenceService wired to configured data paths and model registry."""
    return BidderIntelligenceService(
        paths=paths,
        repo=AnalyticalBidderRepository(paths),
        registry=registry,
    )
