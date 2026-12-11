# Owner: Apeksha | Module: Contracts
from decimal import Decimal

from app.modules.contracts.currency import SUPPORTED_CONTRACT_CURRENCY
from app.modules.contracts.models import Contract
from app.modules.contracts.schemas import ProcurementHealthResponse
from app.shared.enums import ContractStatus
from app.shared.exceptions import BadRequestException


def compute_procurement_health(
    contracts: list[Contract],
    total_changes: int,
) -> ProcurementHealthResponse:
    """Aggregate portfolio-wide contract health KPIs."""
    unsupported_currencies = sorted(
        {
            contract.currency.strip().upper()
            for contract in contracts
            if contract.currency.strip().upper() != SUPPORTED_CONTRACT_CURRENCY
        }
    )
    if unsupported_currencies:
        raise BadRequestException(
            "Procurement health analytics supports INR contracts only; "
            f"unsupported currencies: {', '.join(unsupported_currencies)}"
        )

    total_contracts = len(contracts)
    active_contracts = sum(1 for c in contracts if c.status == ContractStatus.ACTIVE)
    high_risk_contracts = sum(1 for c in contracts if c.health_score < 60.0)
    avg_health = (
        round(sum(c.health_score for c in contracts) / total_contracts, 2)
        if total_contracts > 0
        else 100.0
    )
    total_original = sum((c.original_value for c in contracts), Decimal("0.00"))
    total_current = sum((c.current_value for c in contracts), Decimal("0.00"))

    return ProcurementHealthResponse(
        total_contracts=total_contracts,
        active_contracts=active_contracts,
        high_risk_contracts=high_risk_contracts,
        average_health_score=avg_health,
        total_original_value=total_original,
        total_current_value=total_current,
        total_change_orders=total_changes,
    )
