# Owner: Apeksha | Module: Contracts
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

import app.modules.contracts.service as service_module
from app.modules.contracts.models import Contract, ContractChange
from app.modules.contracts.repository import ContractsRepository
from app.modules.contracts.schemas import (
    ContractChangeCreateRequest,
    ContractCreateRequest,
)
from app.modules.contracts.service import ContractsService
from app.shared.enums import ContractStatus
from app.shared.exceptions import BadRequestException, ConflictException, NotFoundException


def make_contract_record(
    *,
    contract_id: UUID | None = None,
    contract_number: str = "CTR-100",
    current_value: Decimal = Decimal("100.00"),
    original_value: Decimal = Decimal("100.00"),
    expected_end_date: datetime | None = None,
) -> SimpleNamespace:
    now = datetime(2026, 3, 10, tzinfo=timezone.utc)
    return SimpleNamespace(
        id=contract_id if contract_id is not None else uuid4(),
        contract_number=contract_number,
        tender_id=uuid4(),
        company_id=uuid4(),
        title="Road resurfacing",
        original_value=original_value,
        current_value=current_value,
        currency="INR",
        start_date=now,
        expected_end_date=expected_end_date,
        actual_end_date=None,
        status=ContractStatus.ACTIVE,
        health_score=100.0,
        created_at=now,
        updated_at=now,
    )


class FakeContractsRepository:
    def __init__(self) -> None:
        self.contracts_by_number: dict[str, object] = {}
        self.contracts_by_id: dict[UUID, object] = {}
        self.contracts: list[object] = []
        self.saved_contracts: list[object] = []
        self.changes_by_contract: dict[UUID, list[object]] = {}
        self.total_changes = 0
        self.list_result: tuple[list[object], int] = ([], 0)
        self.list_call: tuple[int, int] | None = None
        self.contract_create_error: Exception | None = None
        self.number_lookup_responses: list[object | None] = []
        self.applied_changes: list[tuple[object, object]] = []

    def get_by_number(self, contract_number: str):
        if self.number_lookup_responses:
            return self.number_lookup_responses.pop(0)
        return self.contracts_by_number.get(contract_number)

    def get_by_id(self, contract_id: UUID):
        return self.contracts_by_id.get(contract_id)

    def create_contract(self, contract: Contract) -> Contract:
        if self.contract_create_error is not None:
            raise self.contract_create_error

        now = datetime(2026, 3, 10, tzinfo=timezone.utc)
        contract.id = uuid4()
        contract.status = ContractStatus.ACTIVE
        contract.health_score = 100.0
        contract.created_at = now
        contract.updated_at = now
        return contract

    def list_contracts(self, offset: int = 0, limit: int = 20):
        self.list_call = (offset, limit)
        return self.list_result

    def list_all_contracts(self):
        return self.contracts

    def save_contract(self, contract: object):
        self.saved_contracts.append(contract)
        return contract

    def count_all_changes(self) -> int:
        return self.total_changes

    def create_change(self, change: ContractChange) -> ContractChange:
        now = datetime(2026, 3, 10, tzinfo=timezone.utc)
        if getattr(change, "id", None) is None:
            change.id = uuid4()
        if getattr(change, "created_at", None) is None:
            change.created_at = now
        self.changes_by_contract.setdefault(change.contract_id, []).append(change)
        return change

    def get_change_by_id(self, contract_id, change_id):
        for ch in self.changes_by_contract.get(contract_id, []):
            if ch.id == change_id:
                return ch
        return None

    def apply_change(self, contract: object, change: ContractChange) -> ContractChange:
        self.applied_changes.append((contract, change))
        now = datetime(2026, 3, 10, tzinfo=timezone.utc)
        if getattr(change, "id", None) is None:
            change.id = uuid4()
        if getattr(change, "created_at", None) is None:
            change.created_at = now
        return change

    def list_changes(self, contract_id):
        return self.changes_by_contract.get(contract_id, [])


def make_service(
    monkeypatch: pytest.MonkeyPatch,
    repository: FakeContractsRepository,
) -> ContractsService:
    monkeypatch.setattr(
        service_module,
        "ContractsRepository",
        lambda db: repository,
    )
    return ContractsService(db=object())


def test_create_contract_initializes_current_value_and_default_start_date(monkeypatch) -> None:
    repository = FakeContractsRepository()
    service = make_service(monkeypatch, repository)
    fixed_now = datetime(2026, 4, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(service_module, "utc_now", lambda: fixed_now)
    payload = ContractCreateRequest(
        contract_number="CTR-NEW",
        tender_id=uuid4(),
        company_id=uuid4(),
        title="Road resurfacing",
        original_value=Decimal("125000.50"),
        expected_end_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
    )

    created = service.create_contract(payload)

    assert created.original_value == Decimal("125000.50")
    assert created.current_value == Decimal("125000.50")
    assert created.start_date == fixed_now
    assert created.expected_end_date == payload.expected_end_date
    assert created.status is ContractStatus.ACTIVE


def test_create_contract_preserves_supplied_start_date(monkeypatch) -> None:
    service = make_service(monkeypatch, FakeContractsRepository())
    supplied_date = datetime(2026, 1, 15, tzinfo=timezone.utc)
    payload = ContractCreateRequest(
        contract_number="CTR-DATED",
        tender_id=uuid4(),
        company_id=uuid4(),
        title="Road resurfacing",
        original_value=Decimal("10.00"),
        start_date=supplied_date,
    )

    created = service.create_contract(payload)

    assert created.start_date == supplied_date


def test_create_contract_rejects_existing_contract_number(monkeypatch) -> None:
    repository = FakeContractsRepository()
    repository.contracts_by_number["CTR-100"] = make_contract_record()
    service = make_service(monkeypatch, repository)
    payload = ContractCreateRequest(
        contract_number="CTR-100",
        tender_id=uuid4(),
        company_id=uuid4(),
        title="Road resurfacing",
        original_value=Decimal("10.00"),
    )

    with pytest.raises(ConflictException):
        service.create_contract(payload)


def test_create_contract_maps_duplicate_integrity_error_to_conflict(monkeypatch) -> None:
    repository = FakeContractsRepository()
    repository.contract_create_error = IntegrityError("insert", {}, Exception("unique"))
    repository.number_lookup_responses = [
        None,
        make_contract_record(contract_number="CTR-RACE"),
    ]
    service = make_service(monkeypatch, repository)
    payload = ContractCreateRequest(
        contract_number="CTR-RACE",
        tender_id=uuid4(),
        company_id=uuid4(),
        title="Road resurfacing",
        original_value=Decimal("10.00"),
    )

    with pytest.raises(ConflictException):
        service.create_contract(payload)


def test_create_contract_reraises_unrelated_integrity_error(monkeypatch) -> None:
    repository = FakeContractsRepository()
    integrity_error = IntegrityError("insert", {}, Exception("foreign key"))
    repository.contract_create_error = integrity_error
    service = make_service(monkeypatch, repository)
    payload = ContractCreateRequest(
        contract_number="CTR-INVALID-REF",
        tender_id=uuid4(),
        company_id=uuid4(),
        title="Road resurfacing",
        original_value=Decimal("10.00"),
    )

    with pytest.raises(IntegrityError) as raised:
        service.create_contract(payload)

    assert raised.value is integrity_error


def test_list_contracts_passes_pagination_and_returns_total(monkeypatch) -> None:
    repository = FakeContractsRepository()
    repository.list_result = ([make_contract_record()], 21)
    service = make_service(monkeypatch, repository)

    page = service.list_contracts(page=3, page_size=5)

    assert repository.list_call == (10, 5)
    assert page.total == 21
    assert page.page == 3
    assert page.page_size == 5
    assert len(page.items) == 1


def test_get_contract_returns_response_for_existing_record(monkeypatch) -> None:
    repository = FakeContractsRepository()
    contract = make_contract_record()
    repository.contracts_by_id[contract.id] = contract
    service = make_service(monkeypatch, repository)

    response = service.get_contract(contract.id)

    assert response.id == contract.id


def test_get_contract_returns_not_found_for_missing_id(monkeypatch) -> None:
    service = make_service(monkeypatch, FakeContractsRepository())

    with pytest.raises(NotFoundException):
        service.get_contract(uuid4())


def test_add_change_applies_positive_cost_and_updates_deadline(monkeypatch) -> None:
    repository = FakeContractsRepository()
    contract = make_contract_record(current_value=Decimal("100.00"))
    repository.contracts_by_id[contract.id] = contract
    service = make_service(monkeypatch, repository)
    new_deadline = datetime(2026, 8, 1, tzinfo=timezone.utc)
    payload = ContractChangeCreateRequest(
        change_type="scope_update",
        description="Add resurfacing work.",
        cost_delta=Decimal("20.00"),
        new_end_date=new_deadline,
        approved_by="Procurement Director",
    )

    change = service.add_change(contract.id, payload)
    assert contract.current_value == Decimal("100.00")
    assert change.approval_status == "pending"

    from app.modules.contracts.schemas import ContractChangeDecisionRequest
    decided = service.decide_change(
        contract.id,
        change.id,
        ContractChangeDecisionRequest(decision="approved", reason="Approved by director"),
    )

    assert contract.current_value == Decimal("120.00")
    assert contract.expected_end_date == new_deadline
    assert decided.cost_delta == Decimal("20.00")
    assert decided.approval_status == "approved"
    assert repository.applied_changes[0][0] is contract
    assert repository.applied_changes[0][1].risk_flagged is True


def test_add_change_supports_negative_delta_without_negative_balance(monkeypatch) -> None:
    repository = FakeContractsRepository()
    contract = make_contract_record(current_value=Decimal("100.00"))
    repository.contracts_by_id[contract.id] = contract
    service = make_service(monkeypatch, repository)
    payload = ContractChangeCreateRequest(
        change_type="scope_reduction",
        description="Reduce resurfacing work.",
        cost_delta=Decimal("-25.00"),
    )

    change = service.add_change(contract.id, payload)
    from app.modules.contracts.schemas import ContractChangeDecisionRequest
    service.decide_change(
        contract.id,
        change.id,
        ContractChangeDecisionRequest(decision="approved", reason="Scope reduction approved"),
    )

    assert contract.current_value == Decimal("75.00")
    assert contract.expected_end_date is None
    assert change.cost_delta == Decimal("-25.00")
    assert change.risk_flagged is False


def test_add_change_allows_zero_balance(monkeypatch) -> None:
    repository = FakeContractsRepository()
    contract = make_contract_record(current_value=Decimal("25.00"))
    repository.contracts_by_id[contract.id] = contract
    service = make_service(monkeypatch, repository)
    payload = ContractChangeCreateRequest(
        change_type="closeout",
        description="Reduce the remaining value to zero.",
        cost_delta=Decimal("-25.00"),
    )

    change = service.add_change(contract.id, payload)
    from app.modules.contracts.schemas import ContractChangeDecisionRequest
    service.decide_change(
        contract.id,
        change.id,
        ContractChangeDecisionRequest(decision="approved", reason="Closeout approved"),
    )

    assert contract.current_value == Decimal("0.00")


def test_add_change_rejects_negative_result_without_persisting(monkeypatch) -> None:
    repository = FakeContractsRepository()
    contract = make_contract_record(current_value=Decimal("25.00"))
    repository.contracts_by_id[contract.id] = contract
    service = make_service(monkeypatch, repository)
    payload = ContractChangeCreateRequest(
        change_type="scope_reduction",
        description="Reduce contract value below zero.",
        cost_delta=Decimal("-25.01"),
    )

    with pytest.raises(BadRequestException):
        service.add_change(contract.id, payload)

    assert contract.current_value == Decimal("25.00")
    assert repository.applied_changes == []


def test_add_change_returns_not_found_for_unknown_contract(monkeypatch) -> None:
    repository = FakeContractsRepository()
    service = make_service(monkeypatch, repository)
    payload = ContractChangeCreateRequest(
        change_type="scope_update",
        description="Record an update.",
    )

    with pytest.raises(NotFoundException):
        service.add_change(uuid4(), payload)

    assert repository.applied_changes == []


def test_get_history_preserves_repository_chronological_order(monkeypatch) -> None:
    repository = FakeContractsRepository()
    contract = make_contract_record()
    repository.contracts_by_id[contract.id] = contract
    earlier = make_change_record(contract.id, created_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
    later = make_change_record(contract.id, created_at=datetime(2026, 2, 1, tzinfo=timezone.utc))
    repository.changes_by_contract[contract.id] = [earlier, later]
    service = make_service(monkeypatch, repository)

    history = service.get_history(contract.id)

    assert [item.created_at for item in history] == [
        datetime(2026, 1, 1, tzinfo=timezone.utc),
        datetime(2026, 2, 1, tzinfo=timezone.utc),
    ]


def test_get_history_raises_not_found_for_unknown_contract(monkeypatch) -> None:
    service = make_service(monkeypatch, FakeContractsRepository())

    with pytest.raises(NotFoundException):
        service.get_history(uuid4())


def test_analyze_contract_persists_the_explained_health_score(monkeypatch) -> None:
    repository = FakeContractsRepository()
    contract = make_contract_record(
        original_value=Decimal("100.00"),
        current_value=Decimal("125.00"),
    )
    repository.contracts_by_id[contract.id] = contract
    service = make_service(monkeypatch, repository)

    analysis = service.analyze_contract(contract.id)

    assert analysis.contract_id == contract.id
    assert analysis.health_score == 75.0
    assert contract.health_score == 75.0
    assert repository.saved_contracts == [contract]


def make_change_record(contract_id: UUID, *, created_at: datetime) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        contract_id=contract_id,
        change_type="scope_update",
        description="Record a change.",
        cost_delta=Decimal("0.00"),
        new_end_date=None,
        approved_by=None,
        risk_flagged=False,
        created_at=created_at,
    )


class RecordingSession:
    def __init__(self, failure: BaseException | None = None) -> None:
        self.added: list[object] = []
        self.committed_batches: list[list[object]] = []
        self.rollback_count = 0
        self.refreshed: list[object] = []
        self.failure = failure

    def add(self, instance: object) -> None:
        self.added.append(instance)

    def commit(self) -> None:
        self.committed_batches.append(list(self.added))
        if self.failure is not None:
            raise self.failure

    def rollback(self) -> None:
        self.rollback_count += 1

    def refresh(self, instance: object) -> None:
        self.refreshed.append(instance)


def test_repository_persists_change_and_contract_in_one_commit() -> None:
    session = RecordingSession()
    repository = ContractsRepository(session)
    contract = make_contract_record()
    change = ContractChange(
        contract_id=contract.id,
        change_type="scope_update",
        description="Record a change.",
        cost_delta=Decimal("10.00"),
    )

    saved = repository.apply_change(contract, change)

    assert saved is change
    assert len(session.committed_batches) == 1
    assert session.committed_batches[0] == [contract, change]
    assert session.rollback_count == 0
    assert session.refreshed == [change]


def test_repository_rolls_back_and_reraises_change_persistence_failure() -> None:
    failure = SQLAlchemyError("commit failed")
    session = RecordingSession(failure=failure)
    repository = ContractsRepository(session)
    contract = make_contract_record()
    change = ContractChange(
        contract_id=contract.id,
        change_type="scope_update",
        description="Record a change.",
        cost_delta=Decimal("10.00"),
    )

    with pytest.raises(SQLAlchemyError) as raised:
        repository.apply_change(contract, change)

    assert raised.value is failure
    assert session.rollback_count == 1
    assert session.refreshed == []


def test_repository_rolls_back_and_reraises_contract_creation_failure() -> None:
    failure = IntegrityError("insert", {}, Exception("unique"))
    session = RecordingSession(failure=failure)
    repository = ContractsRepository(session)
    contract = Contract(
        contract_number="CTR-100",
        tender_id=uuid4(),
        company_id=uuid4(),
        title="Road resurfacing",
        original_value=Decimal("10.00"),
        current_value=Decimal("10.00"),
    )

    with pytest.raises(IntegrityError) as raised:
        repository.create_contract(contract)

    assert raised.value is failure
    assert session.rollback_count == 1
