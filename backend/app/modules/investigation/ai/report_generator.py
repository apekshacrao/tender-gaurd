# Owner: Sushanth | Module: Investigation
from app.modules.investigation.ai.evidence_summarizer import summarize_evidence_items
from app.modules.investigation.models import InvestigationCase


def generate_case_report(case: InvestigationCase) -> str:
    """Compile a concise narrative summary report for an investigation case."""
    evidence_summary = summarize_evidence_items(case.evidence_items)
    return (
        f"Case {case.case_number} [{case.status.value.upper()}] - {case.title}. "
        f"{evidence_summary} Total audit logs: {len(case.logs)}."
    )
