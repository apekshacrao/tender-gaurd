# Owner: Sushanth | Module: Investigation
from app.modules.investigation.models import Evidence


def summarize_evidence_items(items: list[Evidence]) -> str:
    """Summarize collected evidence artifacts for investigator review."""
    if not items:
        return "No evidence artifacts attached yet."
    types = sorted({item.evidence_type for item in items})
    return f"Collected {len(items)} evidence artifact(s) across categories: {', '.join(types)}."
