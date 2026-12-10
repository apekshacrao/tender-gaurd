# Owner: Apeksha | Module: Contracts
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_db, get_pagination
from app.modules.contracts.schemas import (
    ContractAnalysisResponse,
    ContractChangeCreateRequest,
    ContractChangeResponse,
    ContractCreateRequest,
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
    """Record a post-award change order on a contract."""
    change = ContractsService(db).add_change(contract_id, payload)
    return APIResponse.ok(data=change, message="Contract change recorded")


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
