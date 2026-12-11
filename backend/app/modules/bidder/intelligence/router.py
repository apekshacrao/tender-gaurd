# Owner: Vishal | Module: Bidder Intelligence (Stage 6)
"""FastAPI routers exposing explainable Stage 6 bidder intelligence endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.api.deps import PaginationParams, get_pagination
from app.modules.bidder.intelligence.dependencies import get_bidder_intelligence_service
from app.modules.bidder.intelligence.schemas import (
    BehavioralAnalysisResponse,
    BidderIntelligenceResponse,
    EvidenceItem,
    IntelligenceOverviewResponse,
    InvestigationPriorityAssessment,
    RelationshipIntelligenceResponse,
)
from app.modules.bidder.intelligence.service import BidderIntelligenceService
from app.shared.schemas import APIResponse, PaginatedResponse

bidder_intelligence_router = APIRouter()
intelligence_overview_router = APIRouter()


@bidder_intelligence_router.get(
    "/{bidder_id}/intelligence",
    response_model=APIResponse[BidderIntelligenceResponse],
)
def get_bidder_intelligence(
    bidder_id: str,
    service: BidderIntelligenceService = Depends(get_bidder_intelligence_service),
) -> APIResponse[BidderIntelligenceResponse]:
    """Retrieve complete identity-aware, explainable Stage 6 intelligence for a bidder."""
    data = service.get_bidder_intelligence(bidder_id)
    return APIResponse.ok(data=data, message="Bidder intelligence retrieved")


@bidder_intelligence_router.get(
    "/{bidder_id}/intelligence/evidence",
    response_model=APIResponse[PaginatedResponse[EvidenceItem]],
)
def get_bidder_intelligence_evidence(
    bidder_id: str,
    category: Optional[str] = Query(
        default=None,
        pattern="^(observed_fact|statistical_anomaly|behavioural_indicator|relationship_indicator|identity_uncertainty|data_quality_issue|missing_evidence)$",
    ),
    severity: Optional[str] = Query(default=None, pattern="^(info|low|moderate|elevated)$"),
    pagination: PaginationParams = Depends(get_pagination),
    service: BidderIntelligenceService = Depends(get_bidder_intelligence_service),
) -> APIResponse[PaginatedResponse[EvidenceItem]]:
    """List traceable evidence items backing a bidder's Stage 6 intelligence assessment."""
    data = service.list_bidder_evidence(
        bidder_id,
        page=pagination.page,
        page_size=pagination.page_size,
        category=category,
        severity=severity,
    )
    return APIResponse.ok(data=data, message="Bidder intelligence evidence retrieved")


@bidder_intelligence_router.get(
    "/{bidder_id}/intelligence/behavior",
    response_model=APIResponse[BehavioralAnalysisResponse],
)
def get_bidder_intelligence_behavior(
    bidder_id: str,
    service: BidderIntelligenceService = Depends(get_bidder_intelligence_service),
) -> APIResponse[BehavioralAnalysisResponse]:
    """Retrieve Stage 3 empirical behavioural indicators and restrictions for a bidder."""
    data = service.get_bidder_behavior(bidder_id)
    return APIResponse.ok(data=data, message="Bidder behavioural intelligence retrieved")


@bidder_intelligence_router.get(
    "/{bidder_id}/intelligence/relationships",
    response_model=APIResponse[RelationshipIntelligenceResponse],
)
def get_bidder_intelligence_relationships(
    bidder_id: str,
    relationship_type: Optional[str] = Query(default=None, max_length=64),
    pagination: PaginationParams = Depends(get_pagination),
    service: BidderIntelligenceService = Depends(get_bidder_intelligence_service),
) -> APIResponse[RelationshipIntelligenceResponse]:
    """Retrieve supported structural relationship observations and graph summary for a bidder."""
    data = service.get_bidder_relationships_intelligence(
        bidder_id,
        page=pagination.page,
        page_size=pagination.page_size,
        relationship_type=relationship_type,
    )
    return APIResponse.ok(data=data, message="Bidder relationship intelligence retrieved")


@bidder_intelligence_router.get(
    "/{bidder_id}/intelligence/priority",
    response_model=APIResponse[InvestigationPriorityAssessment],
)
def get_bidder_intelligence_priority(
    bidder_id: str,
    service: BidderIntelligenceService = Depends(get_bidder_intelligence_service),
) -> APIResponse[InvestigationPriorityAssessment]:
    """Retrieve transparent human review-priority assessment (not a fraud probability)."""
    data = service.get_bidder_priority(bidder_id)
    return APIResponse.ok(data=data, message="Bidder investigation priority retrieved")


@intelligence_overview_router.get(
    "/overview",
    response_model=APIResponse[IntelligenceOverviewResponse],
)
def get_intelligence_overview(
    service: BidderIntelligenceService = Depends(get_bidder_intelligence_service),
) -> APIResponse[IntelligenceOverviewResponse]:
    """Retrieve aggregate Stage 5.1/6 model readiness, identity distribution, and restrictions."""
    data = service.get_overview()
    return APIResponse.ok(data=data, message="Intelligence overview retrieved")
