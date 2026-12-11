# Owner: Apeksha | Module: Contracts
from datetime import datetime

from app.modules.contracts.ai.cost_anomaly import (
    CUMULATIVE_COST_OVERRUN_RATE,
    analyze_cost_change_flags,
    detect_cost_overrun,
)
from app.modules.contracts.ai.deadline_analyzer import (
    analyze_deadline_slippage,
    summarize_deadline_revisions,
)
from app.modules.contracts.ai.modification_detector import detect_excessive_modifications
from app.modules.contracts.models import Contract, ContractChange
from app.modules.contracts.schemas import ContractAnalysisResponse
from app.shared.enums import ContractStatus
from app.shared.utils import utc_now


def evaluate_contract_health(
    contract: Contract,
    changes: list[ContractChange],
    as_of: datetime | None = None,
) -> ContractAnalysisResponse:
    """Compute contract health score and anomaly findings from cost, deadline, and change orders."""
    cost_overrun_pct, cost_flagged = detect_cost_overrun(contract.original_value, contract.current_value)
    individually_flagged_changes = analyze_cost_change_flags(contract.original_value, changes)
    analysis_time = as_of or utc_now()
    deadline_risk = analyze_deadline_slippage(contract, changes, analysis_time)
    deadline_update_count, deadline_extensions, deadline_reductions = summarize_deadline_revisions(changes)
    mod_count, mod_flagged = detect_excessive_modifications(changes)

    findings: list[str] = []
    penalty = 0.0

    if cost_flagged:
        cost_penalty = min(45.0, cost_overrun_pct)
        overrun_amount = contract.current_value - contract.original_value
        threshold_amount = contract.original_value * CUMULATIVE_COST_OVERRUN_RATE
        findings.append(
            f"Cumulative cost increased by {cost_overrun_pct}% (reported to 2 decimals); "
            f"{contract.currency} {overrun_amount} exceeds the existing 15% threshold "
            f"({contract.currency} {threshold_amount}). Applied a {cost_penalty:.2f}-point health penalty."
        )
        penalty += cost_penalty

    for change in individually_flagged_changes:
        findings.append(
            f"Change order {change.id} has an individual cost-risk flag "
            f"({contract.currency} {change.cost_delta}); it exceeded the existing 10% of original-value rule."
        )

    if deadline_risk:
        if deadline_update_count >= 2:
            findings.append(
                f"{deadline_update_count} deadline updates were recorded "
                f"({deadline_extensions} later and {deadline_reductions} earlier movements between recorded dates). "
                "The original expected end date is not stored, so the first update cannot be classified "
                "against the original baseline. Applied a 20.00-point health penalty."
            )
        elif contract.actual_end_date is not None and contract.expected_end_date is not None:
            findings.append(
                f"Actual completion ({contract.actual_end_date.isoformat()}) was later than the current "
                f"expected end date ({contract.expected_end_date.isoformat()}). "
                "Applied a 20.00-point health penalty."
            )
        else:
            findings.append(
                f"The active contract passed its current expected end date "
                f"({contract.expected_end_date.isoformat()}) as of {analysis_time.isoformat()}. "
                "Applied a 20.00-point health penalty."
            )
        penalty += 20.0
    elif contract.expected_end_date is None:
        findings.append("Deadline slippage was not assessed because the expected end date is missing.")
    elif contract.status == ContractStatus.COMPLETED and contract.actual_end_date is None:
        findings.append("Deadline slippage at completion was not assessed because the actual end date is missing.")

    if mod_flagged:
        modification_penalty = min(25.0, mod_count * 5.0)
        findings.append(
            f"{mod_count} change orders were recorded (existing review threshold: 3). "
            f"Applied a {modification_penalty:.2f}-point health penalty."
        )
        penalty += modification_penalty

    health_score = round(max(0.0, 100.0 - penalty), 2)
    return ContractAnalysisResponse(
        contract_id=contract.id,
        health_score=health_score,
        cost_overrun_pct=cost_overrun_pct,
        deadline_risk=deadline_risk,
        suspicious_modifications=mod_count if mod_flagged else 0,
        findings=findings,
    )
