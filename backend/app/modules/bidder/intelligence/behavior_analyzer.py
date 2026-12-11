# Owner: Vishal | Module: Bidder Intelligence (Stage 6)
"""Phase 6.3: Evidence-grounded bidder behavioural analysis with Stage 3 empirical quantiles."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Mapping, Optional

from app.modules.bidder.intelligence.schemas import BehavioralIndicator


@dataclass(frozen=True)
class BehaviorThresholds:
    """Configurable benchmarks calibrated to Stage 3 `bidder_features.parquet` (880,829 bidders).

    Reference quantiles measured directly across Stage 3 `bidder_features.parquet`:
    - `awards_received_count`: p50=2, p90=9, p95=18, p99=58
    - `unique_organisations_count`: p50=1, p90=2, p95=4, p99=10
    - `max_org_award_count`: p50=2, p90=6, p95=11, p99=34
    - `max_consecutive_org_wins`: p50=1, p90=3, p95=4, p99=7
    - `graph_degree`: p50=1, p90=19, p95=27, p99=50
    - `graph_weighted_degree`: p50=2, p90=15, p95=25, p99=71
    """

    awards_p90: int = 9
    awards_p99: int = 58
    unique_orgs_p95: int = 4
    unique_orgs_p99: int = 10
    max_org_awards_p90: int = 6
    max_org_awards_p99: int = 34
    concentration_share_min: float = 0.80
    consecutive_wins_p95: int = 4
    consecutive_wins_p99: int = 7
    graph_degree_p95: int = 27
    graph_degree_p99: int = 50
    financial_p99_unverified_units: float = 641_731_419.0
    small_or_zero_value_cutoff: float = 100.0


def _num(row: Mapping[str, Any], key: str) -> Optional[float]:
    val = row.get(key)
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def analyze_bidder_behavior(
    feature_row: Mapping[str, Any],
    *,
    thresholds: BehaviorThresholds = BehaviorThresholds(),
) -> list[BehavioralIndicator]:
    """Generate evidence-grounded behavioural indicators without fabricating collusion claims."""
    indicators: list[BehavioralIndicator] = []

    awards = _num(feature_row, "awards_received_count")
    tenders = _num(feature_row, "observed_tenders_count")
    orgs = _num(feature_row, "unique_organisations_count")
    max_org_cnt = _num(feature_row, "max_org_award_count")
    top_share = _num(feature_row, "top_org_award_share")
    consec = _num(feature_row, "max_consecutive_org_wins")
    graph_deg = _num(feature_row, "graph_degree")
    total_val = _num(feature_row, "total_awarded_value")
    avg_val = _num(feature_row, "avg_contract_value")

    # 1. Award activity volume
    if awards is None:
        indicators.append(
            BehavioralIndicator(
                indicator_code="AWARD_VOLUME_MISSING",
                dimension="award_activity",
                indicator_name="Observed Award Volume",
                observed_value=None,
                reference_benchmark=f"Stage 3 median=2, p90={thresholds.awards_p90}, p99={thresholds.awards_p99}",
                severity="info",
                is_flagged=False,
                interpretation="Award count is unavailable for this bidder profile.",
                source_feature="awards_received_count",
                limitations="Missing values are never coerced to zero.",
            )
        )
    else:
        a_int = int(awards)
        if a_int >= thresholds.awards_p99:
            sev = "elevated"
            flagged = True
            interp = (
                f"High volume of recorded contract awards ({a_int:,} awards across "
                f"{int(tenders or 0):,} observed tenders and {int(orgs or 0):,} organisations), above the Stage 3 p99 benchmark."
            )
        elif a_int >= thresholds.awards_p90:
            sev = "moderate"
            flagged = True
            interp = (
                f"Above-p90 volume of recorded contract awards ({a_int:,} awards across "
                f"{int(tenders or 0):,} observed tenders)."
            )
        else:
            sev = "info"
            flagged = False
            interp = f"Recorded award count ({a_int:,}) lies within the typical bottom 90% of Stage 3 bidder profiles."
        indicators.append(
            BehavioralIndicator(
                indicator_code="AWARD_ACTIVITY_VOLUME",
                dimension="award_activity",
                indicator_name="Observed Award Activity",
                observed_value=a_int,
                reference_benchmark=f"Stage 3 p50=2, p90={thresholds.awards_p90}, p99={thresholds.awards_p99}",
                severity=sev,  # type: ignore[arg-type]
                is_flagged=flagged,
                interpretation=interp,
                source_feature="awards_received_count",
                limitations="Reflects winning AOC records only; losing bids and bid-submission denominators are absent in tenders_aoc.",
            )
        )

    # 2. Organisation concentration (strictly guarded against trivial 1-2 award profiles where top_share==1.0)
    if max_org_cnt is not None and top_share is not None and awards is not None:
        a_int = int(awards)
        m_int = int(max_org_cnt)
        is_conc_elevated = (
            a_int >= thresholds.awards_p90
            and m_int >= thresholds.max_org_awards_p99
            and top_share >= thresholds.concentration_share_min
        )
        is_conc_moderate = (
            not is_conc_elevated
            and a_int >= thresholds.awards_p90
            and m_int >= thresholds.max_org_awards_p90
            and top_share >= thresholds.concentration_share_min
        )
        if is_conc_elevated:
            sev = "elevated"
            flagged = True
            interp = (
                f"High concentration of recorded awards associated with one organisation "
                f"({m_int:,} of {a_int:,} awards, share={top_share:.2%})."
            )
        elif is_conc_moderate:
            sev = "moderate"
            flagged = True
            interp = (
                f"Notable concentration of recorded awards with a primary awarding organisation "
                f"({m_int:,} of {a_int:,} awards, share={top_share:.2%})."
            )
        elif a_int < thresholds.awards_p90 and top_share >= thresholds.concentration_share_min:
            sev = "info"
            flagged = False
            interp = (
                f"Single-organisation award share is {top_share:.0%} across only {a_int} award(s), "
                f"which is common baseline behaviour (Stage 3 p90 share is 1.00)."
            )
        else:
            sev = "info"
            flagged = False
            interp = f"Awards are distributed across multiple organisations (top share={top_share:.2%})."

        indicators.append(
            BehavioralIndicator(
                indicator_code="ORGANISATION_CONCENTRATION",
                dimension="organisation_concentration",
                indicator_name="Single-Organisation Award Concentration",
                observed_value={"max_org_award_count": m_int, "top_org_award_share": round(top_share, 4)},
                reference_benchmark=(
                    f"Flagged only when awards >= {thresholds.awards_p90}, max_org_award_count >= {thresholds.max_org_awards_p90} (p90), "
                    f"and share >= {thresholds.concentration_share_min:.0%}"
                ),
                severity=sev,  # type: ignore[arg-type]
                is_flagged=flagged,
                interpretation=interp,
                source_feature="max_org_award_count, top_org_award_share",
                limitations="High concentration may reflect regional specialization or rate contracts and is not proof of collusion.",
            )
        )
    else:
        indicators.append(
            BehavioralIndicator(
                indicator_code="ORGANISATION_CONCENTRATION_MISSING",
                dimension="organisation_concentration",
                indicator_name="Single-Organisation Award Concentration",
                observed_value=None,
                reference_benchmark="Stage 3 p90 max_org_award_count=6",
                severity="info",
                is_flagged=False,
                interpretation="Organisation concentration could not be evaluated due to missing source fields.",
                source_feature="max_org_award_count, top_org_award_share",
                limitations="Unavailable organisation metadata is excluded rather than treated as normal or suspicious.",
            )
        )

    # 3. Consecutive repeated organisation win streak
    if consec is not None:
        c_int = int(consec)
        if c_int >= thresholds.consecutive_wins_p99:
            sev = "elevated"
            flagged = True
            interp = (
                f"Extended sequence of {c_int} consecutive recorded awards at the same organisation "
                f"(above Stage 3 p99 benchmark of {thresholds.consecutive_wins_p99})."
            )
        elif c_int >= thresholds.consecutive_wins_p95:
            sev = "moderate"
            flagged = True
            interp = (
                f"Repeated consecutive recorded awards ({c_int}) at a single organisation "
                f"(at or above Stage 3 p95 benchmark of {thresholds.consecutive_wins_p95})."
            )
        else:
            sev = "info"
            flagged = False
            interp = f"Maximum consecutive same-organisation win run is {c_int} (within p95 baseline)."
        indicators.append(
            BehavioralIndicator(
                indicator_code="CONSECUTIVE_ORG_WIN_STREAK",
                dimension="repeated_relationships",
                indicator_name="Consecutive Same-Organisation Awards",
                observed_value=c_int,
                reference_benchmark=f"Stage 3 p50=1, p95={thresholds.consecutive_wins_p95}, p99={thresholds.consecutive_wins_p99}",
                severity=sev,  # type: ignore[arg-type]
                is_flagged=flagged,
                interpretation=interp,
                source_feature="max_consecutive_org_wins",
                limitations="Sequence reflects chronological AOC winning records without losing-bidder visibility.",
            )
        )

    # 4. Network connectivity breadth
    if graph_deg is not None:
        g_int = int(graph_deg)
        if g_int >= thresholds.graph_degree_p99:
            sev = "moderate"
            flagged = True
            interp = f"High procurement network connectivity (graph_degree={g_int:,}, above p99={thresholds.graph_degree_p99})."
        elif g_int >= thresholds.graph_degree_p95:
            sev = "low"
            flagged = True
            interp = f"Elevated procurement network connectivity (graph_degree={g_int:,}, above p95={thresholds.graph_degree_p95})."
        else:
            sev = "info"
            flagged = False
            interp = f"Procurement network connectivity (graph_degree={g_int:,}) is within typical range."
        indicators.append(
            BehavioralIndicator(
                indicator_code="NETWORK_ACTIVITY_DEGREE",
                dimension="network_structure",
                indicator_name="Procurement Graph Connectivity",
                observed_value=g_int,
                reference_benchmark=f"Stage 3 p50=1, p95={thresholds.graph_degree_p95}, p99={thresholds.graph_degree_p99}",
                severity=sev,  # type: ignore[arg-type]
                is_flagged=flagged,
                interpretation=interp,
                source_feature="graph_degree",
                limitations="Graph degree reflects shared co-occurrence on AOC records/company attributes, not ownership or collusion.",
            )
        )

    # 5. Financial observation (strictly constrained by Section 3.3 unit & zero/placeholder uncertainty)
    if total_val is None:
        indicators.append(
            BehavioralIndicator(
                indicator_code="FINANCIAL_VALUE_MISSING",
                dimension="financial_observations",
                indicator_name="Recorded Contract Value Magnitude",
                observed_value=None,
                reference_benchmark="Uncertain monetary units",
                severity="info",
                is_flagged=False,
                interpretation="Contract value data is missing across recorded awards and cannot be assessed.",
                source_feature="total_awarded_value, avg_contract_value",
                limitations="Missing values are preserved; currency units in tenders_aoc are unverified.",
            )
        )
    elif total_val <= thresholds.small_or_zero_value_cutoff:
        indicators.append(
            BehavioralIndicator(
                indicator_code="FINANCIAL_ZERO_OR_SMALL_CONVENTION",
                dimension="financial_observations",
                indicator_name="Zero or Portal-Minimum Contract Value",
                observed_value={"total_awarded_value": round(total_val, 2), "avg_contract_value": avg_val},
                reference_benchmark="<= 100 numeric portal threshold (e.g., percentage-rate or unreported)",
                severity="info",
                is_flagged=False,
                interpretation=(
                    f"Recorded cumulative numeric value ({total_val:,.2f}) is zero or very small (<= {thresholds.small_or_zero_value_cutoff:.0f}), "
                    "which commonly reflects portal rate-contract/placeholder conventions rather than anomalous conduct."
                ),
                source_feature="total_awarded_value",
                limitations="Stage 5.1 audited that 49.1% of zero-value profiles triggered IF scale sensitivity; excluded from misconduct escalation.",
            )
        )
    elif total_val >= thresholds.financial_p99_unverified_units:
        indicators.append(
            BehavioralIndicator(
                indicator_code="FINANCIAL_HIGH_NUMERIC_SCALE_UNVERIFIED_UNITS",
                dimension="financial_observations",
                indicator_name="Large Numeric Contract Value (Unverified Currency Units)",
                observed_value={"total_awarded_value": round(total_val, 2), "avg_contract_value": avg_val},
                reference_benchmark=f"Stage 3 numeric p99={thresholds.financial_p99_unverified_units:,.0f} (units unverified)",
                severity="low",
                is_flagged=False,  # Restricted per Section 3.3: do not let unverified units drive dominant anomaly flags
                interpretation=(
                    f"Cumulative reported numeric value ({total_val:,.2f}) sits above the Stage 3 p99 magnitude; "
                    "monetary unit compatibility (INR vs lakhs vs crores) is unverified."
                ),
                source_feature="total_awarded_value, avg_contract_value",
                limitations="Monetary currency metadata is 100% null in sampled AOC records; cross-bidder monetary comparisons are restricted.",
            )
        )
    else:
        indicators.append(
            BehavioralIndicator(
                indicator_code="FINANCIAL_SCALE_UNVERIFIED_UNITS",
                dimension="financial_observations",
                indicator_name="Recorded Numeric Contract Value (Unverified Units)",
                observed_value={"total_awarded_value": round(total_val, 2), "avg_contract_value": avg_val},
                reference_benchmark="Stage 3 median=2,169,610.50 (numeric, unit unverified)",
                severity="info",
                is_flagged=False,
                interpretation=f"Reported numeric cumulative value is {total_val:,.2f}; monetary currency/unit scale is unverified.",
                source_feature="total_awarded_value",
                limitations="Monetary units (INR vs lakhs) cannot be confirmed from tenders_aoc metadata.",
            )
        )

    return indicators
