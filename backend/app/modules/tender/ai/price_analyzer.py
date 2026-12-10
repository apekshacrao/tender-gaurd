# Owner: Chinmay | Module: Tender
from decimal import Decimal


def analyze_price_baseline(estimated_budget: Decimal, benchmark_budget: Decimal | None = None) -> float:
    """Calculate percentage deviation of tender estimated budget from benchmark."""
    if not benchmark_budget or benchmark_budget <= 0:
        return 0.0
    deviation = ((estimated_budget - benchmark_budget) / benchmark_budget) * Decimal("100")
    return round(float(deviation), 2)
