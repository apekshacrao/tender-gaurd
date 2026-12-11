# Owner: Sushanth | Module: Investigation
import json
from datetime import datetime, timezone
from uuid import uuid4

from app.modules.investigation.schemas import (
    BidderAlertPayload,
    CaseCreateRequest,
    ContractAlertPayload,
    SupportingEvidencePayload,
)


def generate_case_number() -> str:
    """Generate a deterministic-format unique investigation case identifier."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    short_id = uuid4().hex[:6].upper()
    return f"CASE-{stamp}-{short_id}"


def score_to_priority(risk_score: float) -> str:
    if risk_score >= 85:
        return "critical"
    if risk_score >= 70:
        return "high"
    if risk_score >= 45:
        return "medium"
    return "low"


def build_case_from_bidder_alert(alert: BidderAlertPayload) -> CaseCreateRequest:
    initial_evidence = list(alert.supporting_evidence)
    if not initial_evidence:
        initial_evidence = [
            SupportingEvidencePayload(
                type="detected_pattern",
                description=pattern,
            )
            for pattern in alert.detected_patterns
        ]

    return CaseCreateRequest(
        source_module="bidder",
        source_alert_id=alert.alert_id,
        tender_id=alert.tender_id,
        case_title=f"Pre-Award Cartel Hold: {alert.alert_type}",
        priority=score_to_priority(alert.risk_score),
        initial_evidence=initial_evidence,
    )


def build_case_from_contract_alert(
    alert: ContractAlertPayload,
) -> CaseCreateRequest:
    initial_evidence = list(alert.supporting_evidence)
    if alert.detected_changes:
        change_description = json.dumps(alert.detected_changes, sort_keys=True, default=str)
        initial_evidence.append(
            SupportingEvidencePayload(
                type="contract_amendment",
                reference_id=alert.contract_id,
                description=(
                    "Detected contract changes (original versus revised values "
                    f"or deadlines): {change_description}"
                ),
            )
        )

    return CaseCreateRequest(
        source_module="contracts",
        source_alert_id=alert.contract_id,
        tender_id=alert.tender_id,
        case_title=f"Post-Award Overrun Lock: {alert.alert_type}",
        priority=score_to_priority(alert.risk_score),
        initial_evidence=initial_evidence,
    )
