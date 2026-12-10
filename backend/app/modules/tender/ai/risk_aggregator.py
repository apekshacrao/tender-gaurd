# Owner: Chinmay | Module: Tender
from dataclasses import dataclass
from typing import Any, Optional

RISK_DISCLAIMER = (
    "Pre-publication risk indicators highlight clauses, document similarities, or budget "
    "deviations that warrant human procurement review. They do not constitute proof of "
    "corruption, fraud, or illegal activity, and do not automatically cancel tenders or trigger rebidding."
)

_SEVERITY_POINTS = {
    "low": 15.0,
    "medium": 30.0,
    "high": 45.0,
}


@dataclass(frozen=True)
class ScoringWeights:
    """Configurable component weights for overall tender pre-publication risk scoring."""

    clause_weight: float = 0.50
    similarity_weight: float = 0.30
    price_weight: float = 0.20

    def to_dict(self) -> dict[str, float]:
        return {
            "clause_analyzer": self.clause_weight,
            "similarity_analyzer": self.similarity_weight,
            "price_analyzer": self.price_weight,
        }


def classify_risk_score(score: float) -> str:
    """Map numeric risk score (0-100) into an explainable review tier."""
    if score >= 75.0:
        return "high"
    if score >= 50.0:
        return "elevated"
    if score >= 25.0:
        return "moderate"
    return "low"


def _compute_clause_subscore(clauses: list[dict[str, Any]]) -> float:
    """Compute 0-100 subscore from clause findings, weighing confirmed violations higher."""
    total = 0.0
    for item in clauses:
        severity = str(item.get("severity", "medium")).lower()
        base = _SEVERITY_POINTS.get(severity, 25.0)
        if item.get("finding_status") == "confirmed_violation":
            base += 10.0
        total += base
    return min(100.0, round(total, 2))


def _compute_similarity_subscore(similarity_flags: list[dict[str, Any]]) -> float:
    """Compute 0-100 subscore from top TF-IDF similarity match."""
    if not similarity_flags:
        return 0.0
    max_sim = max(float(flag.get("similarity_score", 0.0)) for flag in similarity_flags)
    return min(100.0, round(max_sim * 100.0, 2))


def _normalize_similarity_finding(flag: dict[str, Any]) -> dict[str, Any]:
    """Convert a similarity flag into the unified finding structure."""
    ref_code = flag.get("reference_code", f"REF-{flag.get('reference_index', 0)}")
    score = float(flag.get("similarity_score", 0.0))
    return {
        "code": "historical_document_similarity",
        "category": "document_similarity",
        "component": "similarity_analyzer",
        "severity": flag.get("severity", "medium"),
        "finding_status": flag.get("finding_status", "potential_concern"),
        "matched_phrase": f"TF-IDF cosine {score:.2f} vs {ref_code}",
        "evidence_text": flag.get("evidence_text", ""),
        "reason": f"High textual similarity ({score:.0%}) with {ref_code}",
        "explanation": flag.get(
            "explanation",
            f"Document shares substantial wording with {ref_code} (cosine similarity {score:.2f}).",
        ),
        "recommendation": flag.get(
            "recommendation",
            f"Review shared sections against {ref_code} to confirm independent technical drafting.",
        ),
    }


def aggregate_tender_risk(
    *,
    clauses: list[dict[str, Any]],
    similarity_result: dict[str, Any],
    price_result: dict[str, Any],
    has_document_text: bool,
    weights: Optional[ScoringWeights] = None,
) -> dict[str, Any]:
    """Combine clause, similarity, and price analyses into an explainable pre-publication report."""
    cfg = weights or ScoringWeights()
    similarity_flags: list[dict[str, Any]] = list(similarity_result.get("flags", []))

    clause_subscore = _compute_clause_subscore(clauses)
    similarity_subscore = _compute_similarity_subscore(similarity_flags)
    price_subscore = float(price_result.get("risk_points", 0.0))

    active_weights: dict[str, float] = {}
    if has_document_text:
        active_weights["clause_analyzer"] = cfg.clause_weight
    if has_document_text and similarity_result.get("corpus_size", 0) > 0:
        active_weights["similarity_analyzer"] = cfg.similarity_weight
    if price_result.get("status") != "benchmark_unavailable":
        active_weights["price_analyzer"] = cfg.price_weight

    weight_sum = sum(active_weights.values())
    if weight_sum <= 0:
        overall_score = 0.0
    else:
        overall_score = round(
            min(
                100.0,
                (
                    clause_subscore * active_weights.get("clause_analyzer", 0.0)
                    + similarity_subscore * active_weights.get("similarity_analyzer", 0.0)
                    + price_subscore * active_weights.get("price_analyzer", 0.0)
                )
                / weight_sum,
            ),
            2,
        )

    risk_classification = classify_risk_score(overall_score)

    findings: list[dict[str, Any]] = []
    for item in clauses:
        findings.append(
            {
                "code": item.get("code", "clause_flag"),
                "category": item.get("category", "restrictive_clause"),
                "component": item.get("component", "clause_analyzer"),
                "severity": item.get("severity", "medium"),
                "finding_status": item.get("finding_status", "potential_concern"),
                "matched_phrase": item.get("matched_phrase", ""),
                "evidence_text": item.get("evidence_text", ""),
                "reason": item.get("reason", ""),
                "explanation": item.get("explanation", item.get("reason", "")),
                "recommendation": item.get("recommendation", "Review flagged tender clause."),
            }
        )

    for flag in similarity_flags:
        findings.append(_normalize_similarity_finding(flag))

    price_finding = price_result.get("finding")
    if price_finding:
        findings.append(price_finding)

    recommendations: list[str] = []
    for finding in findings:
        rec = str(finding.get("recommendation", "")).strip()
        if rec and rec not in recommendations:
            recommendations.append(rec)

    if not has_document_text:
        recommendations.append("Upload a readable PDF or DOCX tender document to enable clause and similarity checks.")
    if similarity_result.get("corpus_size", 0) == 0:
        recommendations.append("Populate historical tender documents in the corpus to enable cross-tender similarity screening.")
    if price_result.get("status") == "benchmark_unavailable":
        recommendations.append("Add department/category price benchmarks to enable estimated budget deviation scoring.")
    if not findings and has_document_text:
        recommendations.append("Proceed with standard pre-publication procurement sign-off.")

    confirmed_count = sum(1 for f in findings if f.get("finding_status") == "confirmed_violation")
    concern_count = sum(1 for f in findings if f.get("finding_status") == "potential_concern")

    summary_parts = [
        f"Pre-publication review tier: {risk_classification.upper()} (score {overall_score}/100).",
        f"Identified {confirmed_count} confirmed policy concern(s) and {concern_count} potential review item(s)"
        f" across {len(findings)} total finding(s)."
        if findings
        else "No restrictive clauses, document similarity flags, or budget anomalies detected in evaluated inputs.",
    ]
    if similarity_result.get("corpus_size", 0) == 0:
        summary_parts.append("Historical similarity corpus unavailable.")
    if price_result.get("status") == "benchmark_unavailable":
        summary_parts.append("Price benchmark unavailable for this department/currency.")

    return {
        "risk_score": overall_score,
        "risk_classification": risk_classification,
        "findings": findings,
        "recommendations": recommendations,
        "summary": " ".join(summary_parts),
        "scoring_weights": {
            "configured": cfg.to_dict(),
            "effective": {
                k: round(v / weight_sum, 3) if weight_sum > 0 else 0.0
                for k, v in active_weights.items()
            },
            "component_subscores": {
                "clause_analyzer": clause_subscore,
                "similarity_analyzer": similarity_subscore,
                "price_analyzer": price_subscore,
            },
        },
        "disclaimer": RISK_DISCLAIMER,
    }
