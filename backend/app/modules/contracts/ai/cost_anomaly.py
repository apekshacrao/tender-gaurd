# Owner: Apeksha | Module: Contracts
from decimal import Decimal

from app.modules.contracts.models import ContractChange


CUMULATIVE_COST_OVERRUN_RATE = Decimal("0.15")
INDIVIDUAL_COST_CHANGE_RATE = Decimal("0.10")


def detect_cost_overrun(original_value: Decimal, current_value: Decimal) -> tuple[float, bool]:
    """Return (cost_overrun_percentage, is_flagged) when overrun exceeds 15%."""
    if original_value <= 0:
        return 0.0, False

    overrun_amount = current_value - original_value
    overrun_pct = float((overrun_amount / original_value) * Decimal("100"))
    rounded = round(overrun_pct, 2)
    return rounded, overrun_amount > original_value * CUMULATIVE_COST_OVERRUN_RATE


def analyze_cost_change_flags(
    original_value: Decimal,
    changes: list[ContractChange],
) -> list[ContractChange]:
    """Return individual positive cost changes exceeding the existing 10% rule."""
    if original_value <= 0:
        return []

    individual_threshold = original_value * INDIVIDUAL_COST_CHANGE_RATE
    return [change for change in changes if change.cost_delta > individual_threshold]
