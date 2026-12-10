# Owner: Apeksha | Module: Contracts
from decimal import Decimal
from uuid import uuid4

from app.modules.contracts.ai.cost_anomaly import detect_cost_overrun
from app.modules.contracts.contract_monitor import evaluate_contract_health
from app.modules.contracts.models import Contract


def test_detect_cost_overrun_flags_above_threshold() -> None:
    overrun_pct, flagged = detect_cost_overrun(Decimal("100000.00"), Decimal("125000.00"))
    assert overrun_pct == 25.0
    assert flagged is True


def test_evaluate_contract_health_penalizes_overrun() -> None:
    contract = Contract(
        id=uuid4(),
        contract_number="CTR-100",
        tender_id=uuid4(),
        company_id=uuid4(),
        title="Highway Resurfacing",
        original_value=Decimal("100000.00"),
        current_value=Decimal("130000.00"),
    )
    result = evaluate_contract_health(contract, [])
    assert result.cost_overrun_pct == 30.0
    assert result.health_score < 100.0
    assert len(result.findings) == 1
