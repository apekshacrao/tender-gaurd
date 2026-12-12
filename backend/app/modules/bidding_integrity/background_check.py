# Owner: Shared | Module: Bidding Integrity
"""Company background check.

Search results are gathered by the caller (web search or Ollama-assisted search)
and passed in as plain dicts: {"url", "title", "snippet", "source"}. This module
classifies them with transparent keyword rules, keeps the source link for every
claim, and never marks a company as fraudulent. It only produces an awareness note.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict

FRAUD_TERMS = {
    "blacklist": 3, "debarred": 3, "fraud": 3, "scam": 3, "shell company": 3,
    "money laundering": 3, "cheating": 2, "penalty": 1, "investigation": 1,
    "forged": 3, "fake": 2, "struck off": 2, "insolvent": 2, "cartel": 3,
}
LEGIT_TERMS = {"registered": 1, "annual report": 1, "gem registered": 2, "listed": 1, "iso": 1}


@dataclass
class Finding:
    url: str
    title: str
    source: str
    matched_terms: list[str]
    direction: str  # "adverse" | "supporting" | "neutral"
    weight: int


@dataclass
class BackgroundReport:
    company_name: str
    verdict: str  # "no_adverse_news" | "adverse_news_found" | "no_public_data"
    adverse_score: int
    supporting_score: int
    findings: list[Finding] = field(default_factory=list)
    note: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        return d


def assess_company(company_name: str, results: list[dict]) -> BackgroundReport:
    if not results:
        return BackgroundReport(
            company_name, "no_public_data", 0, 0,
            note="No public records were retrieved. This is not evidence of wrongdoing.",
        )
    findings: list[Finding] = []
    adverse = supporting = 0
    for r in results:
        text = f"{r.get('title', '')} {r.get('snippet', '')}".lower()
        if company_name.lower() not in text:
            continue  # only count pages that actually name the company
        bad = [t for t in FRAUD_TERMS if t in text]
        good = [t for t in LEGIT_TERMS if t in text]
        if bad:
            w = sum(FRAUD_TERMS[t] for t in bad)
            adverse += w
            findings.append(Finding(r.get("url", ""), r.get("title", ""), r.get("source", ""), bad, "adverse", w))
        elif good:
            w = sum(LEGIT_TERMS[t] for t in good)
            supporting += w
            findings.append(Finding(r.get("url", ""), r.get("title", ""), r.get("source", ""), good, "supporting", w))
    if adverse >= 3:
        verdict = "adverse_news_found"
    elif findings:
        verdict = "no_adverse_news"
    else:
        verdict = "no_public_data"
    note = (
        "Adverse pages name this company alongside fraud-related terms. Review the linked sources; "
        "this is an awareness signal and does not flag the company."
        if verdict == "adverse_news_found"
        else "Retrieved pages do not show adverse news for this company."
        if verdict == "no_adverse_news"
        else "The company name did not appear in any retrieved page."
    )
    return BackgroundReport(company_name, verdict, adverse, supporting, findings, note)
