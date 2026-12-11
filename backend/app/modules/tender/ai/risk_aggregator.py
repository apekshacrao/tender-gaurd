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


def classify_risk_score(score: Optional[float]) -> str:
    """Map numeric risk score (0-100) into an explainable review tier, or insufficient_data if None."""
    if score is None:
        return "insufficient_data"
    if score >= 75.0:
        return "high"
    if score >= 50.0:
        return "elevated"
    if score >= 25.0:
        return "moderate"
    return "low"


def _compute_clause_subscore(clauses: list[dict[str, Any]]) -> float:
    """Compute 0-100 subscore from clause findings, prioritizing requires_review over informational."""
    total = 0.0
    for item in clauses:
        severity = str(item.get("severity", "medium")).lower()
        base = _SEVERITY_POINTS.get(severity, 25.0)
        if item.get("finding_status") == "requires_review":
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
    """Combine evaluated component scores with explicit coverage and non-zero unavailable semantics."""
    cfg = weights or ScoringWeights()
    configured = cfg.to_dict()
    total_configured_weight = sum(configured.values()) or 1.0
    similarity_flags: list[dict[str, Any]] = list(similarity_result.get("flags", []))

    clause_evaluated = has_document_text
    similarity_evaluated = has_document_text and int(similarity_result.get("corpus_size", 0)) > 0
    price_status = str(price_result.get("status") or "benchmark_unavailable")
    price_evaluated = price_status not in {"benchmark_unavailable", "insufficient_data"}

    evaluated_components: list[str] = []
    unavailable_components: list[str] = []
    unavailable_reasons: dict[str, str] = {}

    if clause_evaluated:
        evaluated_components.append("clause_analyzer")
    else:
        unavailable_components.append("clause_analyzer")
        unavailable_reasons["clause_analyzer"] = "no_document_text"

    if similarity_evaluated:
        evaluated_components.append("similarity_analyzer")
    else:
        unavailable_components.append("similarity_analyzer")
        unavailable_reasons["similarity_analyzer"] = (
            "no_document_text"
            if not has_document_text
            else (
                "synthetic_disabled_no_real_corpus"
                if int(similarity_result.get("synthetic_excluded_count", 0)) > 0
                else "empty_corpus"
            )
        )

    if price_evaluated:
        evaluated_components.append("price_analyzer")
    else:
        unavailable_components.append("price_analyzer")
        unavailable_reasons["price_analyzer"] = (
            "synthetic_disabled_no_real_benchmark"
            if int(price_result.get("synthetic_excluded_count", 0)) > 0 and price_status == "benchmark_unavailable"
            else price_status
        )

    clause_subscore: Optional[float] = _compute_clause_subscore(clauses) if clause_evaluated else None
    similarity_subscore: Optional[float] = (
        _compute_similarity_subscore(similarity_flags) if similarity_evaluated else None
    )
    price_subscore: Optional[float] = (
        float(price_result["risk_points"])
        if price_evaluated and price_result.get("risk_points") is not None
        else None
    )

    subscores: dict[str, Optional[float]] = {
        "clause_analyzer": clause_subscore,
        "similarity_analyzer": similarity_subscore,
        "price_analyzer": price_subscore,
    }

    effective_weights: dict[str, float] = {
        name: round(configured[name] / total_configured_weight, 4) if name in evaluated_components else 0.0
        for name in ("clause_analyzer", "similarity_analyzer", "price_analyzer")
    }

    contributions: dict[str, Optional[float]] = {}
    for name in ("clause_analyzer", "similarity_analyzer", "price_analyzer"):
        sub = subscores[name]
        contributions[name] = round(sub * effective_weights[name], 2) if sub is not None else None

    analysis_coverage = round(sum(effective_weights.values()), 4)
    if not evaluated_components:
        analysis_status = "insufficient_data"
        overall_score: Optional[float] = None
        max_possible_score = 0.0
    else:
        analysis_status = "complete" if not unavailable_components else "partial"
        overall_score = round(
            min(100.0, sum(val for val in contributions.values() if val is not None)),
            2,
        )
        max_possible_score = round(analysis_coverage * 100.0, 2)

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
    if int(similarity_result.get("corpus_size", 0)) == 0:
        recommendations.append("Populate real historical tender documents in the corpus to enable cross-tender similarity screening.")
    if not price_evaluated:
        recommendations.append("Add department/category price benchmarks to enable estimated budget deviation scoring.")

    sim_synthetic_used = similarity_evaluated and int(similarity_result.get("synthetic_records_count", 0)) > 0
    price_synthetic_used = price_evaluated and bool(price_result.get("data_used", {}).get("is_synthetic", False))
    synthetic_data_used = sim_synthetic_used or price_synthetic_used

    if synthetic_data_used:
        recommendations.append(
            "Synthetic demonstration records contributed to historical comparisons; validate against real agency procurement data before operational decisions."
        )
    if not findings and analysis_status == "complete":
        recommendations.append("Proceed with standard pre-publication procurement sign-off.")
    elif not findings and analysis_status == "partial":
        recommendations.append(
            "No issues found in evaluated components; complete missing data checks before final procurement sign-off."
        )

    review_count = sum(1 for f in findings if f.get("finding_status") == "requires_review")
    concern_count = sum(1 for f in findings if f.get("finding_status") == "potential_concern")
    info_count = sum(1 for f in findings if f.get("finding_status") == "informational")

    coverage_pct = round(analysis_coverage * 100.0, 1)
    synthetic_tag = " [SYNTHETIC DEMO EVIDENCE USED — NOT REAL PROCUREMENT DATA]" if synthetic_data_used else ""
    if analysis_status == "insufficient_data":
        summary = (
            "Insufficient data to compute a procurement risk score (0% coverage): "
            "no tender document text, real historical similarity corpus, or price benchmark was available. "
            "Unavailable components must not be interpreted as zero risk."
        )
    else:
        finding_summary = (
            f"Identified {review_count} item(s) requiring review, {concern_count} potential concern(s), "
            f"and {info_count} informational item(s) across {len(findings)} finding(s)."
            if findings
            else "No anomalous findings detected within evaluated components."
        )
        if analysis_status == "partial":
            summary = (
                f"Partial pre-publication review ({coverage_pct:g}% coverage; evaluated: "
                f"{', '.join(evaluated_components)}; unavailable: {', '.join(unavailable_components)}). "
                f"Weighted score: {overall_score}/100 (max possible from evaluated scope: {max_possible_score}/100). "
                f"{finding_summary} Unavailable components were excluded and do not imply zero risk.{synthetic_tag}"
            )
        else:
            summary = (
                f"Complete pre-publication review (100% coverage; tier: {risk_classification.upper()}, "
                f"score: {overall_score}/100). {finding_summary}{synthetic_tag}"
            )

    return {
        "risk_score": overall_score,
        "risk_classification": risk_classification,
        "analysis_status": analysis_status,
        "evaluated_components": evaluated_components,
        "unavailable_components": unavailable_components,
        "unavailable_reasons": unavailable_reasons,
        "analysis_coverage": analysis_coverage,
        "synthetic_data_used": synthetic_data_used,
        "findings": findings,
        "recommendations": recommendations,
        "summary": summary,
        "scoring_weights": {
            "configured": cfg.to_dict(),
            "effective": effective_weights,
            "component_subscores": subscores,
            "component_contributions": contributions,
            "max_possible_score": max_possible_score,
        },
        "disclaimer": RISK_DISCLAIMER,
    }
