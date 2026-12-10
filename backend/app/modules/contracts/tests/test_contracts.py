# Owner: Apeksha | Module: Contracts
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.modules.contracts.ai.cost_anomaly import (
    analyze_cost_change_flags,
    detect_cost_overrun,
)
from app.modules.contracts.ai.deadline_analyzer import (
    analyze_deadline_slippage,
    summarize_deadline_revisions,
)
from app.modules.contracts.contract_monitor import evaluate_contract_health
from app.modules.contracts.models import Contract, ContractChange
from app.shared.enums import ContractStatus


def test_detect_cost_overrun_flags_above_threshold() -> None:
    overrun_pct, flagged = detect_cost_overrun(Decimal("100000.00"), Decimal("125000.00"))
    assert overrun_pct == 25.0
    assert flagged is True


@pytest.mark.parametrize(
    ("original_value", "current_value", "expected_pct", "expected_flag"),
    [
        (Decimal("1000.00"), Decimal("1150.00"), 15.0, False),
        (Decimal("1000.00"), Decimal("1150.04"), 15.0, True),
        (Decimal("1000.00"), Decimal("900.00"), -10.0, False),
        (Decimal("0.00"), Decimal("100.00"), 0.0, False),
        (Decimal("-1.00"), Decimal("100.00"), 0.0, False),
    ],
)
def test_detect_cost_overrun_uses_exact_threshold_and_handles_reductions(
    original_value: Decimal,
    current_value: Decimal,
    expected_pct: float,
    expected_flag: bool,
) -> None:
    overrun_pct, flagged = detect_cost_overrun(original_value, current_value)

    assert overrun_pct == expected_pct
    assert flagged is expected_flag


def test_detect_cost_overrun_handles_large_values_and_unchanged_values() -> None:
    large_overrun = detect_cost_overrun(
        Decimal("800000000000.00"),
        Decimal("920000000000.01"),
    )
    unchanged = detect_cost_overrun(Decimal("1000.00"), Decimal("1000.00"))

    assert large_overrun == (15.0, True)
    assert unchanged == (0.0, False)


def test_analyze_cost_change_flags_uses_existing_strict_individual_threshold() -> None:
    original_value = Decimal("1000.00")
    changes = [
        make_change(cost_delta=Decimal("100.00")),
        make_change(cost_delta=Decimal("100.01")),
        make_change(cost_delta=Decimal("-250.00")),
    ]

    flagged = analyze_cost_change_flags(original_value, changes)

    assert flagged == [changes[1]]


def test_evaluate_contract_health_penalizes_overrun() -> None:
    contract = Contract(
        id=uuid4(),
        contract_number="CTR-100",
        tender_id=uuid4(),
        company_id=uuid4(),
        title="Highway Resurfacing",
        original_value=Decimal("100000.00"),
        current_value=Decimal("130000.00"),
        expected_end_date=datetime(2027, 1, 1, tzinfo=timezone.utc),
    )
    result = evaluate_contract_health(contract, [])
    assert result.cost_overrun_pct == 30.0
    assert result.health_score < 100.0
    assert len(result.findings) == 1


def test_evaluate_contract_health_does_not_penalize_cost_reduction() -> None:
    contract = Contract(
        id=uuid4(),
        contract_number="CTR-101",
        tender_id=uuid4(),
        company_id=uuid4(),
        title="Highway Resurfacing",
        original_value=Decimal("1000.00"),
        current_value=Decimal("900.00"),
        expected_end_date=datetime(2027, 1, 1, tzinfo=timezone.utc),
    )

    result = evaluate_contract_health(contract, [])

    assert result.cost_overrun_pct == -10.0
    assert result.health_score == 100.0
    assert result.findings == []


def test_health_analysis_explains_missing_deadline_data_without_penalty() -> None:
    result = evaluate_contract_health(make_contract(), [])

    assert result.deadline_risk is False
    assert result.health_score == 100.0
    assert result.findings == [
        "Deadline slippage was not assessed because the expected end date is missing."
    ]


def test_evaluate_contract_health_detects_cumulative_smaller_increases() -> None:
    contract = make_contract(
        original_value=Decimal("1000.00"),
        current_value=Decimal("1180.00"),
    )
    changes = [
        make_change(cost_delta=Decimal("60.00")),
        make_change(cost_delta=Decimal("60.00")),
        make_change(cost_delta=Decimal("60.00")),
    ]

    result = evaluate_contract_health(contract, changes)

    assert result.cost_overrun_pct == 18.0
    assert result.health_score == 67.0
    assert result.suspicious_modifications == 3
    assert any("Cumulative cost increased by 18.0%" in finding for finding in result.findings)


def test_deadline_analysis_distinguishes_recorded_extensions_and_reductions() -> None:
    contract = make_contract(
        expected_end_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
        status=ContractStatus.ACTIVE,
    )
    first_change = make_change(
        new_end_date=datetime(2026, 8, 1, tzinfo=timezone.utc),
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    second_change = make_change(
        new_end_date=datetime(2026, 7, 1, tzinfo=timezone.utc),
        created_at=datetime(2026, 2, 1, tzinfo=timezone.utc),
    )

    summary = summarize_deadline_revisions([first_change, second_change])

    assert summary == (2, 0, 1)
    assert analyze_deadline_slippage(
        contract,
        [first_change, second_change],
        as_of=datetime(2026, 3, 1, tzinfo=timezone.utc),
    )


def test_deadline_analysis_flags_only_a_single_observed_extension_as_not_repeated() -> None:
    contract = make_contract(
        expected_end_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
        status=ContractStatus.ACTIVE,
    )
    change = make_change(
        new_end_date=datetime(2026, 8, 1, tzinfo=timezone.utc),
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )

    assert summarize_deadline_revisions([change]) == (1, 0, 0)
    assert not analyze_deadline_slippage(
        contract,
        [change],
        as_of=datetime(2026, 3, 1, tzinfo=timezone.utc),
    )


def test_deadline_revision_summary_counts_a_later_recorded_date() -> None:
    earlier = make_change(
        new_end_date=datetime(2026, 8, 1, tzinfo=timezone.utc),
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    later = make_change(
        new_end_date=datetime(2026, 9, 1, tzinfo=timezone.utc),
        created_at=datetime(2026, 2, 1, tzinfo=timezone.utc),
    )

    assert summarize_deadline_revisions([earlier, later]) == (2, 1, 0)


@pytest.mark.parametrize(
    ("expected_end_date", "actual_end_date", "as_of", "expected_risk"),
    [
        (
            datetime(2026, 3, 10, tzinfo=timezone.utc),
            None,
            datetime(2026, 3, 9, tzinfo=timezone.utc),
            False,
        ),
        (
            datetime(2026, 3, 10, tzinfo=timezone.utc),
            None,
            datetime(2026, 3, 11, tzinfo=timezone.utc),
            True,
        ),
        (
            datetime(2026, 3, 10, tzinfo=timezone.utc),
            datetime(2026, 3, 12, tzinfo=timezone.utc),
            datetime(2026, 3, 13, tzinfo=timezone.utc),
            True,
        ),
    ],
)
def test_deadline_analysis_checks_active_overdue_and_actual_completion(
    expected_end_date: datetime,
    actual_end_date: datetime | None,
    as_of: datetime,
    expected_risk: bool,
) -> None:
    contract = make_contract(
        expected_end_date=expected_end_date,
        actual_end_date=actual_end_date,
        status=ContractStatus.ACTIVE,
    )

    assert analyze_deadline_slippage(contract, [], as_of=as_of) is expected_risk


def test_health_findings_explain_individual_flags_deadline_and_score_contributions() -> None:
    contract = make_contract(
        original_value=Decimal("1000.00"),
        current_value=Decimal("1200.00"),
        expected_end_date=datetime(2026, 11, 1, tzinfo=timezone.utc),
        status=ContractStatus.ACTIVE,
    )
    changes = [
        make_change(
            cost_delta=Decimal("150.00"),
            new_end_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
            created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        ),
        make_change(
            cost_delta=Decimal("25.00"),
            new_end_date=datetime(2026, 11, 1, tzinfo=timezone.utc),
            created_at=datetime(2026, 2, 1, tzinfo=timezone.utc),
        ),
        make_change(
            cost_delta=Decimal("25.00"),
            created_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
        ),
    ]

    result = evaluate_contract_health(
        contract,
        changes,
        as_of=datetime(2026, 4, 1, tzinfo=timezone.utc),
    )

    assert result.health_score == 45.0
    assert any("exceeded the existing 10% of original-value rule" in item for item in result.findings)
    assert any("0 later and 1 earlier movements" in item for item in result.findings)
    assert any("Applied a 20.00-point health penalty" in item for item in result.findings)
    assert any("Applied a 15.00-point health penalty" in item for item in result.findings)


def test_health_score_retains_existing_penalty_caps() -> None:
    contract = make_contract(
        original_value=Decimal("1000.00"),
        current_value=Decimal("2000.00"),
        expected_end_date=datetime(2026, 11, 1, tzinfo=timezone.utc),
        status=ContractStatus.ACTIVE,
    )
    changes = [
        make_change(
            cost_delta=Decimal("200.00"),
            new_end_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
            created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        ),
        make_change(
            cost_delta=Decimal("200.00"),
            new_end_date=datetime(2026, 11, 1, tzinfo=timezone.utc),
            created_at=datetime(2026, 2, 1, tzinfo=timezone.utc),
        ),
        make_change(cost_delta=Decimal("200.00")),
        make_change(cost_delta=Decimal("200.00")),
        make_change(cost_delta=Decimal("200.00")),
    ]

    result = evaluate_contract_health(
        contract,
        changes,
        as_of=datetime(2026, 4, 1, tzinfo=timezone.utc),
    )

    assert result.health_score == 10.0
    assert 0.0 <= result.health_score <= 100.0


def make_contract(
    *,
    original_value: Decimal = Decimal("1000.00"),
    current_value: Decimal = Decimal("1000.00"),
    expected_end_date: datetime | None = None,
    actual_end_date: datetime | None = None,
    status: ContractStatus = ContractStatus.ACTIVE,
) -> Contract:
    return Contract(
        id=uuid4(),
        contract_number="CTR-TEST",
        tender_id=uuid4(),
        company_id=uuid4(),
        title="Test contract",
        original_value=original_value,
        current_value=current_value,
        currency="INR",
        expected_end_date=expected_end_date,
        actual_end_date=actual_end_date,
        status=status,
        health_score=100.0,
    )


def make_change(
    *,
    cost_delta: Decimal = Decimal("0.00"),
    new_end_date: datetime | None = None,
    created_at: datetime = datetime(2026, 1, 1, tzinfo=timezone.utc),
) -> ContractChange:
    return ContractChange(
        id=uuid4(),
        contract_id=uuid4(),
        change_type="scope_update",
        description="Recorded test change.",
        cost_delta=cost_delta,
        new_end_date=new_end_date,
        risk_flagged=False,
        created_at=created_at,
    )
