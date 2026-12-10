# Owner: Sushanth | Module: Investigation
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
from uuid import UUID

from app.modules.investigation.ai.evidence_summarizer import summarize_evidence_items
from app.modules.investigation.models import InvestigationCase


_VIGILANCE_ACTIONS = {
    ("bidder", "low"): (
        "Conduct enhanced bidder due diligence under applicable GFR provisions; "
        "record findings and monitor before taking adverse action."
    ),
    ("bidder", "medium"): (
        "Refer the bidder alert for CVC vigilance review; verify supporting "
        "evidence and assess eligibility under applicable GFR provisions before award."
    ),
    ("bidder", "high"): (
        "Hold the award decision pending CVC vigilance review; assess whether "
        "substantiated findings warrant proceedings under GFR Rule 151."
    ),
    ("bidder", "critical"): (
        "Scrap tender under CVC vigilance guidelines, forfeit EMD, and initiate "
        "GFR Rule 151 debarment proceedings"
    ),
    ("contracts", "low"): (
        "Reconcile contract amendments and payments against the award terms; "
        "document variances for review under applicable GFR/CVC controls."
    ),
    ("contracts", "medium"): (
        "Refer amendment or payment variances for CVC vigilance review; verify "
        "approvals and supporting records under applicable GFR controls."
    ),
    ("contracts", "high"): (
        "Escalate suspected contract overruns or unauthorized amendments for CVC "
        "vigilance review; withhold disputed payments only as permitted by contract "
        "terms and competent-authority approval."
    ),
    ("contracts", "critical"): (
        "Refer suspected contract overruns or unauthorized amendments for CVC "
        "vigilance investigation, lock disputed overrun payments subject to contract "
        "terms and competent-authority approval, and assess GFR Rule 151 proceedings "
        "if contractor misconduct is substantiated."
    ),
}


def _as_utc_datetime(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _to_json_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return _to_json_value(value.value)
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        normalized = _as_utc_datetime(value)
        return normalized.isoformat() if normalized else value.isoformat()
    if isinstance(value, dict):
        return {key: _to_json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_json_value(item) for item in value]
    return value


def _log_timestamp(log: dict[str, Any]) -> Any:
    return log.get("timestamp") or log.get("created_at")


def _format_timestamp(value: Any) -> Any:
    normalized = _as_utc_datetime(value)
    if normalized is not None:
        return normalized.isoformat()
    return value if value is None or isinstance(value, str) else str(value)


def generate_vigilance_dossier(
    case_dict: dict, ai_brief: dict, evidence_summary: dict
) -> dict:
    """Assemble a JSON-ready vigilance dossier from case and analysis data."""
    priority = str(case_dict.get("priority", "")).casefold()
    source_module = str(case_dict.get("source_module", "")).casefold()
    recommended_action = _VIGILANCE_ACTIONS.get(
        (source_module, priority),
        (
            "Refer the matter to the competent vigilance authority for review under "
            "applicable CVC and GFR provisions; determine procurement or contractual "
            "action after substantiating the evidence."
        ),
    )

    logs = case_dict.get("logs") or []
    ordered_logs = sorted(
        logs,
        key=lambda log: _as_utc_datetime(_log_timestamp(log))
        or datetime.min.replace(tzinfo=timezone.utc),
    )
    audit_trail = [
        {
            "timestamp": _format_timestamp(_log_timestamp(log)),
            "action": _to_json_value(log.get("action")),
            "officer_id": _to_json_value(log.get("officer_id")),
            "remarks": _to_json_value(log.get("remarks")),
        }
        for log in ordered_logs
    ]

    return {
        "report_header": {
            "case_id": _to_json_value(case_dict.get("id", case_dict.get("case_id"))),
            "case_title": _to_json_value(case_dict.get("case_title")),
            "tender_id": _to_json_value(case_dict.get("tender_id")),
            "source_module": _to_json_value(case_dict.get("source_module")),
            "priority": _to_json_value(case_dict.get("priority")),
            "case_status": _to_json_value(case_dict.get("case_status")),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        },
        "executive_summary": ai_brief["summary"],
        "evidence_breakdown": _to_json_value(evidence_summary),
        "chronological_audit_trail": audit_trail,
        "recommended_vigilance_action": recommended_action,
    }


def generate_case_report(case: InvestigationCase) -> str:
    """Compile a concise narrative summary report for an investigation case."""
    evidence_summary = summarize_evidence_items(case.evidence_items)
    return (
        f"Case {case.case_number} [{case.status.value.upper()}] - {case.title}. "
        f"{evidence_summary} Total audit logs: {len(case.logs)}."
    )
