# Owner: Apeksha | Module: Contracts
from datetime import datetime, timezone

from app.modules.contracts.models import Contract, ContractChange
from app.shared.enums import ContractStatus
from app.shared.utils import utc_now


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def summarize_deadline_revisions(changes: list[ContractChange]) -> tuple[int, int, int]:
    """Return recorded date updates, and later/earlier movements between successive updates."""
    dated_changes = [change for change in changes if change.new_end_date is not None]
    dated_changes.sort(key=lambda change: _as_utc(change.created_at))
    dates = [_as_utc(change.new_end_date) for change in dated_changes if change.new_end_date is not None]

    extensions = sum(current > previous for previous, current in zip(dates, dates[1:]))
    reductions = sum(current < previous for previous, current in zip(dates, dates[1:]))
    return len(dates), extensions, reductions


def analyze_deadline_slippage(
    contract: Contract,
    changes: list[ContractChange],
    as_of: datetime | None = None,
) -> bool:
    """Flag repeated deadline updates, late completion, or an active contract past its expected date."""
    revision_count, _, _ = summarize_deadline_revisions(changes)
    if revision_count >= 2:
        return True

    if contract.expected_end_date is None:
        return False

    expected_end_date = _as_utc(contract.expected_end_date)
    if contract.actual_end_date is not None:
        return _as_utc(contract.actual_end_date) > expected_end_date

    return (
        contract.status == ContractStatus.ACTIVE
        and _as_utc(as_of or utc_now()) > expected_end_date
    )
