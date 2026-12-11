# Owner: Apeksha | Module: Contracts
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.bidder.models import Company
from app.modules.contracts.ai.cost_anomaly import INDIVIDUAL_COST_CHANGE_RATE
from app.modules.contracts.analytics import compute_procurement_health
from app.modules.contracts.contract_monitor import evaluate_contract_health
from app.modules.contracts.models import Contract, ContractChange
from app.modules.contracts.repository import ContractsRepository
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
from app.modules.tender.models import Tender
from app.shared.audit import record_audit_event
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
        db = getattr(self.repo, "db", None)
        if db is not None:
            if db.get(Tender, payload.tender_id) is None:
                raise NotFoundException(f"Tender {payload.tender_id} not found")
            if db.get(Company, payload.company_id) is None:
                raise NotFoundException(f"Company {payload.company_id} not found")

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
        if db is not None:
            record_audit_event(
                db,
                action="CONTRACT_REGISTERED",
                entity_type="contract",
                entity_id=created.id,
                previous_state=None,
                new_state="active",
                reason=f"{created.contract_number}: {created.title}",
            )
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
        """Submit a contract change request (pending approval; does not mutate baseline until approved)."""
        contract = self.repo.get_by_id(contract_id)
        if not contract:
            raise NotFoundException(f"Contract {contract_id} not found")

        current_approved = Decimal(contract.current_value)
        proposed_revised = (current_approved + Decimal(payload.cost_delta)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if proposed_revised < Decimal("0.00"):
            raise BadRequestException("Proposed revised contract value cannot be negative")

        if current_approved > Decimal("0.00"):
            variation_pct = (
                ((proposed_revised - current_approved) / current_approved) * Decimal("100")
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        else:
            variation_pct = Decimal("0.00")

        risk_flagged = payload.cost_delta > (contract.original_value * INDIVIDUAL_COST_CHANGE_RATE)

        change = ContractChange(
            contract_id=contract_id,
            change_type=payload.change_type,
            description=payload.description,
            cost_delta=payload.cost_delta,
            proposed_revised_value=proposed_revised,
            variation_pct=variation_pct,
            new_end_date=payload.new_end_date,
            approval_status="pending",
            requested_by=payload.requested_by,
            approved_by=payload.approved_by,
            supporting_doc_name=payload.supporting_doc_name,
            supporting_doc_checksum=payload.supporting_doc_checksum,
            risk_flagged=risk_flagged,
        )
        saved_change = self.repo.create_change(change)
        return ContractChangeResponse.model_validate(saved_change)

    def decide_change(
        self,
        contract_id: UUID,
        change_id: UUID,
        payload: ContractChangeDecisionRequest,
    ) -> ContractChangeResponse:
        """Approve, reject, or escalate a pending contract change request."""
        contract = self.repo.get_by_id(contract_id)
        if not contract:
            raise NotFoundException(f"Contract {contract_id} not found")
        change = self.repo.get_change_by_id(contract_id, change_id)
        if not change:
            raise NotFoundException(f"Contract change {change_id} not found")

        if getattr(change, "approval_status", "pending") == "approved":
            raise BadRequestException("Approved contract change cannot be modified.")

        change.approval_status = payload.decision
        change.decision_reason = payload.reason.strip()
        change.decided_at = utc_now()
        if payload.decided_by:
            change.approved_by = payload.decided_by.strip()

        if payload.decision == "approved":
            new_value = (Decimal(contract.current_value) + Decimal(change.cost_delta)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if new_value < Decimal("0.00"):
                raise BadRequestException("Contract current value cannot become negative")
            contract.current_value = new_value
            if change.new_end_date is not None:
                contract.expected_end_date = change.new_end_date
            saved = self.repo.apply_change(contract, change)
        else:
            saved = self.repo.create_change(change)

        if getattr(self.repo, "db", None) is not None:
            record_audit_event(
                self.repo.db,
                action=f"CONTRACT_CHANGE_{payload.decision.upper()}",
                entity_type="contract_change",
                entity_id=saved.id,
                previous_state="pending",
                new_state=payload.decision,
                reason=payload.reason.strip(),
            )
        return ContractChangeResponse.model_validate(saved)

    def get_performance_report(self, contract_id: UUID) -> ContractPerformanceReportResponse:
        """Generate a Decimal-safe contract variation & financial oversight report."""
        contract = self.repo.get_by_id(contract_id)
        if not contract:
            raise NotFoundException(f"Contract {contract_id} not found")

        changes = self.repo.list_changes(contract_id)
        approved = [c for c in changes if getattr(c, "approval_status", "approved") == "approved"]
        pending = [
            c
            for c in changes
            if getattr(c, "approval_status", "pending")
            in ("pending", "clarification_requested", "returned_for_revision", "escalated")
        ]
        rejected = [c for c in changes if getattr(c, "approval_status", "pending") == "rejected"]

        orig = Decimal(contract.original_value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        curr = Decimal(contract.current_value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        cum_var = (curr - orig).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        cum_pct = (
            ((cum_var / orig) * Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if orig > Decimal("0.00")
            else Decimal("0.00")
        )

        extensions_count = sum(1 for c in changes if c.new_end_date is not None)
        alerts: list[str] = []
        if cum_pct >= Decimal("15.00"):
            alerts.append(f"Policy review threshold: cumulative approved variation is {cum_pct}% (>= 15%).")
        if extensions_count >= 2:
            alerts.append(f"Repeated deadline extensions recorded ({extensions_count} extension requests).")
        if len(changes) >= 3:
            alerts.append(f"Multiple contract amendments recorded ({len(changes)} total change requests).")
        if any(not getattr(c, "supporting_doc_name", None) for c in changes):
            alerts.append("One or more change requests lack supporting documentation metadata.")

        return ContractPerformanceReportResponse(
            contract=ContractResponse.model_validate(contract),
            original_value=orig,
            current_approved_value=curr,
            cumulative_approved_variation=cum_var,
            cumulative_variation_pct=cum_pct,
            approved_changes=[ContractChangeResponse.model_validate(c) for c in approved],
            pending_changes=[ContractChangeResponse.model_validate(c) for c in pending],
            rejected_changes=[ContractChangeResponse.model_validate(c) for c in rejected],
            deadline_extensions_count=extensions_count,
            oversight_alerts=alerts,
        )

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
