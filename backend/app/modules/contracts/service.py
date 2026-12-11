# Owner: Apeksha | Module: Contracts
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.contracts.ai.cost_anomaly import INDIVIDUAL_COST_CHANGE_RATE
from app.modules.contracts.analytics import compute_procurement_health
from app.modules.contracts.contract_monitor import evaluate_contract_health
from app.modules.contracts.models import Contract, ContractChange
from app.modules.contracts.repository import ContractsRepository
from app.modules.contracts.schemas import (
    ContractAnalysisResponse,
    ContractChangeCreateRequest,
    ContractChangeResponse,
    ContractCreateRequest,
    ContractResponse,
    ProcurementHealthResponse,
)
from app.shared.exceptions import BadRequestException, ConflictException, NotFoundException
from app.shared.schemas import PaginatedResponse
from app.shared.utils import utc_now


class ContractsService:
    """Business logic for post-award contract tracking, change orders, and health analytics."""

    def __init__(self, db: Session) -> None:
        self.repo = ContractsRepository(db)

    def create_contract(self, payload: ContractCreateRequest) -> ContractResponse:
        """Register an awarded contract."""
        if self.repo.get_by_number(payload.contract_number):
            raise ConflictException(f"Contract '{payload.contract_number}' already exists")

        contract = Contract(
            contract_number=payload.contract_number,
            tender_id=payload.tender_id,
            company_id=payload.company_id,
            title=payload.title,
            original_value=payload.original_value,
            current_value=payload.original_value,
            currency=payload.currency,
            start_date=payload.start_date or utc_now(),
            expected_end_date=payload.expected_end_date,
        )
        try:
            created = self.repo.create_contract(contract)
        except IntegrityError as exc:
            if self.repo.get_by_number(payload.contract_number):
                raise ConflictException(f"Contract '{payload.contract_number}' already exists") from exc
            raise
        return ContractResponse.model_validate(created)

    def list_contracts(self, page: int, page_size: int) -> PaginatedResponse[ContractResponse]:
        """List awarded contracts with pagination."""
        offset = (page - 1) * page_size
        items, total = self.repo.list_contracts(offset=offset, limit=page_size)
        return PaginatedResponse(
            items=[ContractResponse.model_validate(c) for c in items],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_contract(self, contract_id: UUID) -> ContractResponse:
        """Retrieve a contract by UUID."""
        contract = self.repo.get_by_id(contract_id)
        if not contract:
            raise NotFoundException(f"Contract {contract_id} not found")
        return ContractResponse.model_validate(contract)

    def add_change(self, contract_id: UUID, payload: ContractChangeCreateRequest) -> ContractChangeResponse:
        """Record a contract change order and update current value / expected end date."""
        contract = self.repo.get_by_id(contract_id)
        if not contract:
            raise NotFoundException(f"Contract {contract_id} not found")

        new_value = contract.current_value + payload.cost_delta
        if new_value < 0:
            raise BadRequestException("Contract current value cannot be negative")

        risk_flagged = payload.cost_delta > (contract.original_value * INDIVIDUAL_COST_CHANGE_RATE)

        change = ContractChange(
            contract_id=contract_id,
            change_type=payload.change_type,
            description=payload.description,
            cost_delta=payload.cost_delta,
            new_end_date=payload.new_end_date,
            approved_by=payload.approved_by,
            risk_flagged=risk_flagged,
        )
        contract.current_value = new_value
        if payload.new_end_date is not None:
            contract.expected_end_date = payload.new_end_date

        saved_change = self.repo.apply_change(contract, change)
        return ContractChangeResponse.model_validate(saved_change)

    def get_history(self, contract_id: UUID) -> list[ContractChangeResponse]:
        """Retrieve modification history for a contract."""
        if not self.repo.get_by_id(contract_id):
            raise NotFoundException(f"Contract {contract_id} not found")
        changes = self.repo.list_changes(contract_id)
        return [ContractChangeResponse.model_validate(c) for c in changes]

    def analyze_contract(self, contract_id: UUID) -> ContractAnalysisResponse:
        """Run AI anomaly detection on a contract and persist its updated health score."""
        contract = self.repo.get_by_id(contract_id)
        if not contract:
            raise NotFoundException(f"Contract {contract_id} not found")

        changes = self.repo.list_changes(contract_id)
        analysis = evaluate_contract_health(contract, changes)
        contract.health_score = analysis.health_score
        self.repo.save_contract(contract)
        return analysis

    def get_health_analytics(self) -> ProcurementHealthResponse:
        """Compute aggregate procurement health KPIs across all contracts."""
        contracts = self.repo.list_all_contracts()
        total_changes = self.repo.count_all_changes()
        return compute_procurement_health(contracts, total_changes)
