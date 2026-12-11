# Owner: Apeksha | Module: Contracts
from uuid import UUID

from fastapi import APIRouter, Depends, status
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
from app.modules.contracts.schemas import (
    ContractAnalysisResponse,
    ContractChangeCreateRequest,
    ContractChangeDecisionRequest,
    ContractChangeResponse,
    ContractCreateRequest,
    ContractPerformanceReportResponse,
    ContractResponse,
    ProcurementHealthResponse,
)
from app.modules.contracts.service import ContractsService
from app.shared.schemas import APIResponse, PaginatedResponse

router = APIRouter()


@router.post(
    "/",
    response_model=APIResponse[ContractResponse],
    status_code=status.HTTP_201_CREATED,
)
def create_contract(
    payload: ContractCreateRequest,
    db: Session = Depends(get_db),
) -> APIResponse[ContractResponse]:
    """Register an awarded procurement contract."""
    contract = ContractsService(db).create_contract(payload)
    return APIResponse.ok(data=contract, message="Contract created")


@router.get("/", response_model=APIResponse[PaginatedResponse[ContractResponse]])
def list_contracts(
    pagination: PaginationParams = Depends(get_pagination),
    db: Session = Depends(get_db),
) -> APIResponse[PaginatedResponse[ContractResponse]]:
    """List awarded contracts."""
    data = ContractsService(db).list_contracts(pagination.page, pagination.page_size)
    return APIResponse.ok(data=data, message="Contracts retrieved")


@router.get("/analytics/health", response_model=APIResponse[ProcurementHealthResponse])
def get_procurement_health(
    db: Session = Depends(get_db),
) -> APIResponse[ProcurementHealthResponse]:
    """Retrieve aggregate procurement health metrics."""
    health = ContractsService(db).get_health_analytics()
    return APIResponse.ok(data=health, message="Procurement health analytics retrieved")


@router.get("/{contract_id}", response_model=APIResponse[ContractResponse])
def get_contract(
    contract_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[ContractResponse]:
    """Retrieve contract details by UUID."""
    contract = ContractsService(db).get_contract(contract_id)
    return APIResponse.ok(data=contract, message="Contract retrieved")


@router.post(
    "/{contract_id}/changes",
    response_model=APIResponse[ContractChangeResponse],
    status_code=status.HTTP_201_CREATED,
)
def add_contract_change(
    contract_id: UUID,
    payload: ContractChangeCreateRequest,
    db: Session = Depends(get_db),
) -> APIResponse[ContractChangeResponse]:
    """Submit a post-award change request (pending approval)."""
    change = ContractsService(db).add_change(contract_id, payload)
    return APIResponse.ok(data=change, message="Contract change request submitted")


@router.post(
    "/{contract_id}/changes/{change_id}/decision",
    response_model=APIResponse[ContractChangeResponse],
)
def decide_contract_change(
    contract_id: UUID,
    change_id: UUID,
    payload: ContractChangeDecisionRequest,
    db: Session = Depends(get_db),
) -> APIResponse[ContractChangeResponse]:
    """Approve, reject, or escalate a contract change request."""
    decided = ContractsService(db).decide_change(contract_id, change_id, payload)
    return APIResponse.ok(data=decided, message="Contract change decision recorded")


@router.get(
    "/{contract_id}/performance-report",
    response_model=APIResponse[ContractPerformanceReportResponse],
)
def get_contract_performance_report(
    contract_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[ContractPerformanceReportResponse]:
    """Retrieve financial oversight & variation performance report for a contract."""
    report = ContractsService(db).get_performance_report(contract_id)
    return APIResponse.ok(data=report, message="Contract performance report retrieved")


@router.get("/{contract_id}/history", response_model=APIResponse[list[ContractChangeResponse]])
def get_contract_history(
    contract_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[list[ContractChangeResponse]]:
    """Retrieve the change order history of a contract."""
    history = ContractsService(db).get_history(contract_id)
    return APIResponse.ok(data=history, message="Contract history retrieved")


@router.post("/{contract_id}/analyze", response_model=APIResponse[ContractAnalysisResponse])
def analyze_contract(
    contract_id: UUID,
    db: Session = Depends(get_db),
) -> APIResponse[ContractAnalysisResponse]:
    """Run AI cost, deadline, and modification anomaly detection on a contract."""
    analysis = ContractsService(db).analyze_contract(contract_id)
    return APIResponse.ok(data=analysis, message="Contract analysis completed")
