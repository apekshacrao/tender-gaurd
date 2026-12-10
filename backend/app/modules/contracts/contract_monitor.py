# Owner: Apeksha | Module: Contracts
from app.modules.contracts.ai.cost_anomaly import detect_cost_overrun
from app.modules.contracts.ai.deadline_analyzer import analyze_deadline_slippage
from app.modules.contracts.ai.modification_detector import detect_excessive_modifications
from app.modules.contracts.models import Contract, ContractChange
from app.modules.contracts.schemas import ContractAnalysisResponse


def evaluate_contract_health(
    contract: Contract,
    changes: list[ContractChange],
) -> ContractAnalysisResponse:
    """Compute contract health score and anomaly findings from cost, deadline, and change orders."""
    cost_overrun_pct, cost_flagged = detect_cost_overrun(contract.original_value, contract.current_value)
    deadline_risk = analyze_deadline_slippage(contract, changes)
    mod_count, mod_flagged = detect_excessive_modifications(changes)

    findings: list[str] = []
    penalty = 0.0

    if cost_flagged:
        findings.append(f"Contract cost overrun of {cost_overrun_pct}% exceeds 15% threshold.")
        penalty += min(45.0, cost_overrun_pct)
    if deadline_risk:
        findings.append("Repeated or late deadline extensions detected.")
        penalty += 20.0
    if mod_flagged:
        findings.append(f"High modification frequency ({mod_count} change orders recorded).")
        penalty += min(25.0, mod_count * 5.0)

    health_score = round(max(0.0, 100.0 - penalty), 2)
    return ContractAnalysisResponse(
        contract_id=contract.id,
        health_score=health_score,
        cost_overrun_pct=cost_overrun_pct,
        deadline_risk=deadline_risk,
        suspicious_modifications=mod_count if mod_flagged else 0,
        findings=findings,
    )
