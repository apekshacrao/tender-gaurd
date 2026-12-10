# Owner: Apeksha | Module: Contracts
from decimal import Decimal


def detect_cost_overrun(original_value: Decimal, current_value: Decimal) -> tuple[float, bool]:
    """Return (cost_overrun_percentage, is_flagged) when overrun exceeds 15%."""
    if original_value <= 0:
        return 0.0, False
    overrun_pct = float(((current_value - original_value) / original_value) * Decimal("100"))
    rounded = round(overrun_pct, 2)
    return rounded, rounded > 15.0
