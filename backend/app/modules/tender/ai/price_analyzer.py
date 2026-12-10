# Owner: Chinmay | Module: Tender
from dataclasses import dataclass
from decimal import Decimal
from statistics import median
from typing import Any, Optional, Protocol, Sequence
from uuid import UUID

MINIMUM_HISTORICAL_BENCHMARK_SAMPLES = 2


@dataclass(frozen=True)
class PriceBenchmarkRecord:
    """Reference price benchmark for a procurement department/category and currency."""

    department: str
    currency: str
    benchmark_amount: Decimal
    sample_size: int
    source_label: str
    category: Optional[str] = None
    is_synthetic: bool = False
    data_source: Optional[str] = None
    source_record_ids: tuple[str, ...] = ()


class PriceBenchmarkProvider(Protocol):
    """Interface for resolving historical or curated procurement price benchmarks."""

    def get_benchmark(
        self,
        *,
        department: str,
        currency: str,
        category: Optional[str] = None,
        exclude_tender_id: Optional[UUID] = None,
    ) -> Optional[PriceBenchmarkRecord]:
        """Return a matching benchmark record or None when unavailable."""


class InMemoryBenchmarkProvider:
    """Benchmark provider backed by explicit in-memory/synthetic benchmark records."""

    def __init__(self, records: Sequence[PriceBenchmarkRecord]) -> None:
        self._records = list(records)

    def get_benchmark(
        self,
        *,
        department: str,
        currency: str,
        category: Optional[str] = None,
        exclude_tender_id: Optional[UUID] = None,
    ) -> Optional[PriceBenchmarkRecord]:
        dept_norm = department.strip().lower()
        curr_norm = currency.strip().upper()
        cat_norm = category.strip().lower() if category else None

        if cat_norm:
            for rec in self._records:
                if (
                    rec.department.strip().lower() == dept_norm
                    and rec.currency.strip().upper() == curr_norm
                    and (rec.category or "").strip().lower() == cat_norm
                ):
                    return rec

        for rec in self._records:
            if (
                rec.department.strip().lower() == dept_norm
                and rec.currency.strip().upper() == curr_norm
                and rec.category is None
            ):
                return rec
        return None


def compute_benchmark_from_amounts(
    amounts: Sequence[Decimal],
    *,
    department: str,
    currency: str,
    source_label: str = "historical_department_median",
    category: Optional[str] = None,
    is_synthetic: bool = False,
    min_samples: int = MINIMUM_HISTORICAL_BENCHMARK_SAMPLES,
) -> Optional[PriceBenchmarkRecord]:
    """Compute a median benchmark from positive historical tender budgets when sample size suffices."""
    valid = [amt for amt in amounts if amt > 0]
    if len(valid) < min_samples:
        return None
    med_value = Decimal(str(median(valid))).quantize(Decimal("0.01"))
    return PriceBenchmarkRecord(
        department=department,
        currency=currency,
        benchmark_amount=med_value,
        sample_size=len(valid),
        source_label=source_label,
        category=category,
        is_synthetic=is_synthetic,
    )


def analyze_price_baseline(estimated_budget: Decimal, benchmark_budget: Decimal | None = None) -> float:
    """Calculate percentage deviation of tender estimated budget from benchmark."""
    if not benchmark_budget or benchmark_budget <= 0:
        return 0.0
    deviation = ((estimated_budget - benchmark_budget) / benchmark_budget) * Decimal("100")
    return round(float(deviation), 2)


def evaluate_price_baseline(
    estimated_budget: Decimal,
    *,
    department: str,
    currency: str,
    benchmark: Optional[PriceBenchmarkRecord] = None,
    category: Optional[str] = None,
) -> dict[str, Any]:
    """Compare estimated tender budget against a matching benchmark with full explanation."""
    if not benchmark or benchmark.benchmark_amount <= 0:
        return {
            "status": "benchmark_unavailable",
            "deviation_pct": None,
            "risk_points": None,
            "finding": None,
            "data_used": {
                "department": department,
                "category": category,
                "currency": currency,
                "sample_size": 0,
                "benchmark_amount": None,
                "source_type": "none",
                "is_synthetic": False,
            },
            "explanation": (
                f"No validated price benchmark is available for department '{department}'"
                f"{f' (category: {category})' if category else ''} in {currency}. "
                "Price deviation and price risk were left unset to avoid fabricating baseline figures."
            ),
        }

    deviation_pct = analyze_price_baseline(estimated_budget, benchmark.benchmark_amount)
    abs_dev = abs(deviation_pct)
    source_type = "synthetic_fixture" if benchmark.is_synthetic else benchmark.source_label
    data_used = {
        "department": benchmark.department,
        "category": benchmark.category or category,
        "currency": benchmark.currency,
        "sample_size": benchmark.sample_size,
        "benchmark_amount": str(benchmark.benchmark_amount),
        "estimated_budget": str(estimated_budget),
        "source_type": source_type,
        "data_source": benchmark.data_source or ("synthetic_demo" if benchmark.is_synthetic else source_type),
        "source_record_ids": list(benchmark.source_record_ids),
        "is_synthetic": benchmark.is_synthetic,
    }

    if abs_dev <= 20.0:
        return {
            "status": "within_expected_range",
            "deviation_pct": deviation_pct,
            "risk_points": 0.0,
            "finding": None,
            "data_used": data_used,
            "explanation": (
                f"Estimated budget ({currency} {estimated_budget:,.2f}) is within {abs_dev:.1f}% of the "
                f"{benchmark.source_label} benchmark ({currency} {benchmark.benchmark_amount:,.2f}, "
                f"n={benchmark.sample_size})."
            ),
        }

    is_high = deviation_pct > 0
    direction = "above" if is_high else "below"
    severe = deviation_pct > 40.0 or deviation_pct < -35.0
    severity = "high" if severe else "medium"
    risk_points = min(100.0, 45.0 + abs_dev * 0.8) if severe else min(70.0, 25.0 + abs_dev * 0.6)
    code = "estimated_budget_above_benchmark" if is_high else "estimated_budget_below_benchmark"
    reason = (
        f"Estimated budget is {abs_dev:.1f}% {direction} benchmark "
        f"({currency} {estimated_budget:,.2f} vs. {currency} {benchmark.benchmark_amount:,.2f})"
    )
    explanation = (
        f"Compared against {benchmark.sample_size} {'synthetic fixture ' if benchmark.is_synthetic else ''}reference "
        f"record(s) for '{benchmark.department}' in {currency} ({benchmark.source_label}). "
        + (
            "Materially elevated estimates can indicate scope inflation or uncompetitive costing."
            if is_high
            else "Materially low estimates can indicate underestimated quantities, omitted scope, or unrealistic budgeting."
        )
    )
    recommendation = (
        "Perform an independent unit-rate cost estimate and bill-of-quantities verification prior to publication."
        if is_high
        else "Verify bill of quantities and scope completeness to ensure the budget estimate is realistic."
    )

    finding = {
        "code": code,
        "category": "price_baseline_deviation",
        "component": "price_analyzer",
        "severity": severity,
        "finding_status": "potential_concern",
        "evidence_text": (
            f"Estimated budget: {currency} {estimated_budget:,.2f}; "
            f"Benchmark ({benchmark.source_label}, n={benchmark.sample_size}): {currency} {benchmark.benchmark_amount:,.2f} "
            f"({deviation_pct:+.2f}%)"
        ),
        "reason": reason,
        "explanation": explanation,
        "recommendation": recommendation,
    }

    return {
        "status": "anomalous_high" if is_high else "anomalous_low",
        "deviation_pct": deviation_pct,
        "risk_points": round(risk_points, 2),
        "finding": finding,
        "data_used": data_used,
        "explanation": explanation,
    }
