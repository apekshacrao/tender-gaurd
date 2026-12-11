# Owner: Apeksha | Module: Contracts
from decimal import Decimal
from uuid import uuid4

import pytest

from app.modules.contracts.analytics import compute_procurement_health
from app.modules.contracts.models import Contract
from app.shared.enums import ContractStatus
from app.shared.exceptions import BadRequestException


def test_compute_procurement_health_aggregates_documented_metrics() -> None:
    contracts = [
        make_contract(
            status=ContractStatus.ACTIVE,
            health_score=100.0,
            original_value=Decimal("100.00"),
            current_value=Decimal("110.00"),
        ),
        make_contract(
            status=ContractStatus.COMPLETED,
            health_score=59.0,
            original_value=Decimal("200.00"),
            current_value=Decimal("180.00"),
        ),
        make_contract(
            status=ContractStatus.SUSPENDED,
            health_score=60.0,
            original_value=Decimal("50.00"),
            current_value=Decimal("55.00"),
        ),
    ]

    result = compute_procurement_health(contracts, total_changes=7)

    assert result.total_contracts == 3
    assert result.active_contracts == 1
    assert result.high_risk_contracts == 1
    assert result.average_health_score == 73.0
    assert result.total_original_value == Decimal("350.00")
    assert result.total_current_value == Decimal("345.00")
    assert result.total_change_orders == 7


def test_compute_procurement_health_returns_empty_portfolio_defaults() -> None:
    result = compute_procurement_health([], total_changes=0)

    assert result.total_contracts == 0
    assert result.active_contracts == 0
    assert result.high_risk_contracts == 0
    assert result.average_health_score == 100.0
    assert result.total_original_value == Decimal("0.00")
    assert result.total_current_value == Decimal("0.00")
    assert result.total_change_orders == 0


def test_compute_procurement_health_rejects_non_inr_contract_values() -> None:
    contracts = [
        make_contract(
            status=ContractStatus.ACTIVE,
            health_score=100.0,
            original_value=Decimal("100.00"),
            current_value=Decimal("110.00"),
            currency="INR",
        ),
        make_contract(
            status=ContractStatus.COMPLETED,
            health_score=90.0,
            original_value=Decimal("200.00"),
            current_value=Decimal("180.00"),
            currency="USD",
        ),
    ]

    with pytest.raises(BadRequestException, match="unsupported currencies: USD"):
        compute_procurement_health(contracts, total_changes=1)


def make_contract(
    *,
    status: ContractStatus,
    health_score: float,
    original_value: Decimal,
    current_value: Decimal,
    currency: str = "INR",
) -> Contract:
    return Contract(
        id=uuid4(),
        contract_number=f"CTR-{uuid4().hex[:8]}",
        tender_id=uuid4(),
        company_id=uuid4(),
        title="Analytics test contract",
        original_value=original_value,
        current_value=current_value,
        currency=currency,
        status=status,
        health_score=health_score,
    )
