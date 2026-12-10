# Owner: Sushanth | Module: Investigation
from typing import Optional
from uuid import UUID


def explain_alert_context(title: str, alert_id: Optional[UUID], description: Optional[str]) -> str:
    """Generate a structured explanation for an escalated alert or manual case."""
    origin = f"Escalated from bidder alert {alert_id}." if alert_id else "Opened via manual investigator triage."
    detail = f" Context: {description}" if description else ""
    return f"{title} — {origin}{detail}"
