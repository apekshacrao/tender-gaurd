# Owner: Chinmay | Module: Tender
from typing import Any

RESTRICTIVE_PATTERNS = [
    ("brand_lock_in", "sole brand", "Potential single-brand lock-in specification"),
    ("tailored_experience", "exact prior contract", "Tailored eligibility criteria favoring a single vendor"),
    ("short_window", "within 48 hours", "Unreasonably short submission or delivery window"),
]


def analyze_restrictive_clauses(text: str) -> list[dict[str, Any]]:
    """Detect potentially restrictive or tailored tender clauses in extracted text."""
    lowered = text.lower()
    findings: list[dict[str, Any]] = []
    for code, keyword, reason in RESTRICTIVE_PATTERNS:
        if keyword in lowered:
            findings.append(
                {
                    "code": code,
                    "matched_phrase": keyword,
                    "reason": reason,
                    "severity": "high",
                }
            )
    return findings
