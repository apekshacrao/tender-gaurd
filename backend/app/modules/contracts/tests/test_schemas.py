# Owner: Apeksha | Module: Contracts
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import TypeAdapter, ValidationError

from app.modules.contracts.schemas import (
    ContractAnalysisResponse,
    ContractChangeCreateRequest,
    ContractChangeResponse,
    ContractCreateRequest,
    ContractResponse,
    ProcurementHealthResponse,
)
from app.shared.enums import ContractStatus


def valid_contract_payload() -> dict[str, object]:
    return {
        "contract_number": "CTR-100",
        "tender_id": str(uuid4()),
        "company_id": str(uuid4()),
        "title": "Road resurfacing",
        "original_value": "125000.50",
    }


def test_contract_create_accepts_documented_fields_and_defaults() -> None:
    payload = ContractCreateRequest.model_validate(valid_contract_payload())

    assert payload.original_value == Decimal("125000.50")
    assert payload.currency == "INR"
    assert payload.start_date is None
    assert payload.expected_end_date is None


@pytest.mark.parametrize(
    "missing_field",
    ["contract_number", "tender_id", "company_id", "title", "original_value"],
)
def test_contract_create_requires_documented_fields(missing_field: str) -> None:
    payload = valid_contract_payload()
    payload.pop(missing_field)

    with pytest.raises(ValidationError):
        ContractCreateRequest.model_validate(payload)


@pytest.mark.parametrize("field", ["tender_id", "company_id"])
def test_contract_create_rejects_invalid_uuid(field: str) -> None:
    payload = valid_contract_payload()
    payload[field] = "not-a-uuid"

    with pytest.raises(ValidationError):
        ContractCreateRequest.model_validate(payload)


@pytest.mark.parametrize("amount", ["-1.00", "0.00", "not-a-number", "1.001", "1000000000000.00"])
def test_contract_create_rejects_invalid_or_out_of_range_amount(amount: str) -> None:
    payload = valid_contract_payload()
    payload["original_value"] = amount

    with pytest.raises(ValidationError):
        ContractCreateRequest.model_validate(payload)


def test_contract_create_accepts_maximum_documented_money_precision() -> None:
    payload = valid_contract_payload()
    payload["original_value"] = "999999999999.99"

    contract = ContractCreateRequest.model_validate(payload)

    assert contract.original_value == Decimal("999999999999.99")


@pytest.mark.parametrize("currency", ["USD", "CAD", ""])
def test_contract_create_rejects_non_inr_currency(currency: str) -> None:
    payload = valid_contract_payload()
    payload["currency"] = currency

    with pytest.raises(ValidationError, match="Only INR is supported for contracts"):
        ContractCreateRequest.model_validate(payload)


def test_contract_create_normalizes_inr_currency() -> None:
    payload = valid_contract_payload()
    payload["currency"] = " inr "

    contract = ContractCreateRequest.model_validate(payload)

    assert contract.currency == "INR"


def test_contract_create_parses_iso_datetime_and_rejects_invalid_datetime() -> None:
    payload = valid_contract_payload()
    payload["start_date"] = "2026-03-10T09:30:00Z"

    contract = ContractCreateRequest.model_validate(payload)

    assert contract.start_date == datetime(2026, 3, 10, 9, 30, tzinfo=timezone.utc)

    payload["start_date"] = "not-a-date"
    with pytest.raises(ValidationError):
        ContractCreateRequest.model_validate(payload)


def test_contract_modification_accepts_decrease_and_earlier_deadline() -> None:
    modification = ContractChangeCreateRequest.model_validate(
        {
            "change_type": "scope_update",
            "description": "Reduce the resurfacing area.",
            "cost_delta": "-250.00",
            "new_end_date": "2026-05-01T00:00:00Z",
        }
    )

    assert modification.cost_delta == Decimal("-250.00")
    assert modification.new_end_date == datetime(2026, 5, 1, tzinfo=timezone.utc)


def test_contract_modification_defaults_cost_delta_and_allows_optional_deadline() -> None:
    modification = ContractChangeCreateRequest.model_validate(
        {
            "change_type": "documentation",
            "description": "Record an administrative update.",
        }
    )

    assert modification.cost_delta == Decimal("0.00")
    assert modification.new_end_date is None
    assert modification.approved_by is None


@pytest.mark.parametrize(
    "payload",
    [
        {"description": "Missing type."},
        {"change_type": "revision"},
        {"change_type": "revision", "description": ""},
        {"change_type": "revision", "description": "Bad amount.", "cost_delta": "1.001"},
        {"change_type": "revision", "description": "Bad date.", "new_end_date": "not-a-date"},
    ],
)
def test_contract_modification_rejects_invalid_or_missing_fields(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ContractChangeCreateRequest.model_validate(payload)


def test_contract_response_serializes_orm_attributes_and_shared_status() -> None:
    contract_id = uuid4()
    tender_id = uuid4()
    company_id = uuid4()
    now = datetime(2026, 3, 10, tzinfo=timezone.utc)
    orm_contract = SimpleNamespace(
        id=contract_id,
        contract_number="CTR-100",
        tender_id=tender_id,
        company_id=company_id,
        title="Road resurfacing",
        original_value=Decimal("125000.50"),
        current_value=Decimal("125000.50"),
        currency="INR",
        start_date=now,
        expected_end_date=None,
        actual_end_date=None,
        status=ContractStatus.ACTIVE,
        health_score=100.0,
        created_at=now,
        updated_at=now,
    )

    response = ContractResponse.model_validate(orm_contract)

    assert response.id == contract_id
    assert response.tender_id == tender_id
    assert response.status is ContractStatus.ACTIVE
    assert response.model_dump()["original_value"] == Decimal("125000.50")


@pytest.mark.parametrize("money_field", ["original_value", "current_value"])
def test_contract_response_rejects_invalid_money_precision(money_field: str) -> None:
    response_data = {
        "id": uuid4(),
        "contract_number": "CTR-100",
        "tender_id": uuid4(),
        "company_id": uuid4(),
        "title": "Road resurfacing",
        "original_value": "100.00",
        "current_value": "100.00",
        "currency": "INR",
        "start_date": datetime(2026, 3, 10, tzinfo=timezone.utc),
        "status": "active",
        "health_score": 100.0,
        "created_at": datetime(2026, 3, 10, tzinfo=timezone.utc),
        "updated_at": datetime(2026, 3, 10, tzinfo=timezone.utc),
    }
    response_data[money_field] = "100.001"

    with pytest.raises(ValidationError):
        ContractResponse.model_validate(response_data)


def test_contract_response_rejects_unknown_status() -> None:
    response_data = {
        "id": uuid4(),
        "contract_number": "CTR-100",
        "tender_id": uuid4(),
        "company_id": uuid4(),
        "title": "Road resurfacing",
        "original_value": "100.00",
        "current_value": "100.00",
        "currency": "INR",
        "start_date": datetime(2026, 3, 10, tzinfo=timezone.utc),
        "status": "unknown",
        "health_score": 100.0,
        "created_at": datetime(2026, 3, 10, tzinfo=timezone.utc),
        "updated_at": datetime(2026, 3, 10, tzinfo=timezone.utc),
    }

    with pytest.raises(ValidationError):
        ContractResponse.model_validate(response_data)


def test_contract_change_response_serializes_and_validates_money_precision() -> None:
    now = datetime(2026, 3, 10, tzinfo=timezone.utc)
    change = SimpleNamespace(
        id=uuid4(),
        contract_id=uuid4(),
        change_type="scope_update",
        description="Reduce the resurfacing area.",
        cost_delta=Decimal("-250.00"),
        new_end_date=None,
        approved_by=None,
        risk_flagged=False,
        created_at=now,
    )

    response = ContractChangeResponse.model_validate(change)

    assert response.cost_delta == Decimal("-250.00")
    assert response.created_at == now

    change.cost_delta = Decimal("1.001")
    with pytest.raises(ValidationError):
        ContractChangeResponse.model_validate(change)


def test_contract_history_validates_list_of_change_responses() -> None:
    now = datetime(2026, 3, 10, tzinfo=timezone.utc)
    change_data = {
        "id": uuid4(),
        "contract_id": uuid4(),
        "change_type": "scope_update",
        "description": "Reduce the resurfacing area.",
        "cost_delta": "-250.00",
        "new_end_date": None,
        "approved_by": None,
        "risk_flagged": False,
        "created_at": now,
    }

    history = TypeAdapter(list[ContractChangeResponse]).validate_python([change_data])

    assert len(history) == 1
    assert history[0].cost_delta == Decimal("-250.00")

    change_data["contract_id"] = "not-a-uuid"
    with pytest.raises(ValidationError):
        TypeAdapter(list[ContractChangeResponse]).validate_python([change_data])


def test_contract_analysis_and_health_schemas_validate_existing_response_shapes() -> None:
    analysis = ContractAnalysisResponse.model_validate(
        {
            "contract_id": uuid4(),
            "health_score": 85.0,
            "cost_overrun_pct": 12.5,
            "deadline_risk": False,
            "suspicious_modifications": 0,
            "findings": [],
        }
    )
    health = ProcurementHealthResponse.model_validate(
        {
            "total_contracts": 2,
            "active_contracts": 1,
            "high_risk_contracts": 0,
            "average_health_score": 92.5,
            "total_original_value": "125000.50",
            "total_current_value": "125000.50",
            "total_change_orders": 1,
        }
    )

    assert analysis.contract_id
    assert health.total_original_value == Decimal("125000.50")

    health_data = health.model_dump()
    health_data["total_original_value"] = "1000000000000.00"
    assert (
        ProcurementHealthResponse.model_validate(health_data).total_original_value
        == Decimal("1000000000000.00")
    )
