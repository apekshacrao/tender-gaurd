# Owner: Sushanth | Module: Investigation
from typing import Any

from app.modules.investigation.models import Evidence


_EVIDENCE_BUCKETS = {
    "network_and_identity": (
        "network",
        "identity",
        "company",
        "companies",
        "relationship",
        "ownership",
        "owner",
        "director",
        "shareholder",
        "beneficial",
        "address",
        "email",
        "phone",
        "registration",
        "affiliation",
    ),
    "document_forensics": (
        "document",
        "file",
        "forensic",
        "metadata",
        "signature",
        "hash",
        "tamper",
        "altered",
        "ocr",
        "certificate",
        "invoice",
        "pdf",
        "scan",
        "timestamp",
    ),
    "bidding_and_pricing": (
        "bid",
        "price",
        "pricing",
        "quote",
        "quotation",
        "cost",
        "budget",
        "tender",
        "submission",
        "cartel",
        "competition",
        "estimate",
    ),
    "contract_amendments": (
        "contract",
        "amendment",
        "variation",
        "change order",
        "extension",
        "scope change",
        "overrun",
        "modification",
        "contractor",
        "milestone",
    ),
}

_BUCKET_LABELS = {
    "network_and_identity": "network/identity",
    "document_forensics": "document forensics",
    "bidding_and_pricing": "bidding/pricing",
    "contract_amendments": "contract amendments",
}


def summarize_evidence_items(items: list[Evidence]) -> str:
    """Summarize collected evidence artifacts for investigator review."""
    if not items:
        return "No evidence artifacts attached yet."
    types = sorted({item.evidence_type for item in items})
    return f"Collected {len(items)} evidence artifact(s) across categories: {', '.join(types)}."


def _bucket_evidence(item: dict[str, Any]) -> str:
    evidence_type = str(item.get("evidence_type", "")).casefold()
    description = str(item.get("description", "")).casefold()

    scores = {
        bucket: sum(keyword in evidence_type for keyword in keywords) * 2
        + sum(keyword in description for keyword in keywords)
        for bucket, keywords in _EVIDENCE_BUCKETS.items()
    }
    if max(scores.values()) == 0:
        return "document_forensics"
    return max(scores, key=lambda bucket: scores[bucket])


def _join_bucket_labels(labels: list[str]) -> str:
    if len(labels) == 2:
        return " and ".join(labels)
    return f"{', '.join(labels[:-1])}, and {labels[-1]}"


def summarize_evidence_bundle(evidence_items: list[dict]) -> dict:
    """Group evidence by topic and summarize its verification and corroboration."""
    grouped_evidence: dict[str, list[dict]] = {
        bucket: [] for bucket in _EVIDENCE_BUCKETS
    }
    counts = {
        "total": len(evidence_items),
        "verified": 0,
        "unverified": 0,
        "rejected": 0,
    }

    for item in evidence_items:
        grouped_evidence[_bucket_evidence(item)].append(item)
        status = item.get("verification_status", "")
        status_value = getattr(status, "value", status)
        normalized_status = str(status_value).strip().casefold()
        if normalized_status in counts:
            counts[normalized_status] += 1

    populated_buckets = [
        bucket for bucket, items in grouped_evidence.items() if items
    ]
    labels = [_BUCKET_LABELS[bucket] for bucket in populated_buckets]
    if len(labels) > 1:
        corroboration_summary = (
            f"{len(labels)} independent anomaly categories corroborated across "
            f"{_join_bucket_labels(labels)}."
        )
    elif labels:
        corroboration_summary = (
            f"Evidence was concentrated in {labels[0]}; no cross-category "
            "corroboration was found."
        )
    else:
        corroboration_summary = (
            "No evidence was available to assess cross-category corroboration."
        )

    return {
        "counts": counts,
        "grouped_evidence": grouped_evidence,
        "corroboration_summary": corroboration_summary,
    }
