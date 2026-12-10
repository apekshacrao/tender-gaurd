# Owner: Chinmay | Module: Tender
from dataclasses import dataclass
from decimal import Decimal
import re
from typing import Any, Optional

_EQUIVALENCY_PATTERNS = (
    "or equivalent",
    "or approved equal",
    "or comparable",
    "or similar",
    "equivalent standard",
    "functional equivalent",
)

_NAMED_BRAND_REGEX = re.compile(
    r"\b(?:make|brand|model|oem|manufacturer)\s*(?::|must\s+be|shall\s+be|strictly)\s*([A-Za-z0-9][A-Za-z0-9\-/ ]{1,35})",
    re.IGNORECASE,
)
_SKU_PART_REGEX = re.compile(
    r"\b(?:part\s*(?:no\.?|number|#)|sku|model\s*(?:no\.?|number))\s*[:#]?\s*([A-Z0-9][A-Z0-9\-]{3,})",
    re.IGNORECASE,
)
_EXACT_TOLERANCE_REGEX = re.compile(
    r"\bexact(?:ly)?\s+\d+(?:\.\d+)?\s*(?:mm|cm|m|kg|g|ghz|mhz|watts?|w|volts?|v|liters?|l|%)\b",
    re.IGNORECASE,
)
_EXPERIENCE_YEARS_REGEX = re.compile(
    r"(?:minimum(?:\s+of)?|at\s+least)\s+(\d{1,2})\s*\+?\s*years?\s+(?:of\s+)?(?:[a-z]+\s+){0,3}experience",
    re.IGNORECASE,
)
_TURNOVER_MULTIPLIER_REGEX = re.compile(
    r"turnover[^\n.;]{0,60}?(\d+(?:\.\d+)?)\s*(?:times|x)\s*(?:the\s+)?(?:estimated\s+)?(?:budget|contract\s+value|tender\s+value)",
    re.IGNORECASE,
)
_TURNOVER_AMOUNT_REGEX = re.compile(
    r"(?:annual\s+)?turnover[^\n.;]{0,60}?(?:of\s+(?:at\s+least\s+)?|>=?\s*|minimum\s+)[\$€£₹]?\s*([\d,]+(?:\.\d+)?)\s*(million|m|billion|b)?",
    re.IGNORECASE,
)
_SHORT_WINDOW_REGEX = re.compile(
    r"\bwithin\s+(\d{1,3})\s*(hours?|days?)\b",
    re.IGNORECASE,
)
_BOND_PERCENT_REGEX = re.compile(
    r"(bid\s+security|earnest\s+money|emd|performance\s+bond|performance\s+guarantee|security\s+deposit)[^\n.;]{0,50}?(\d+(?:\.\d+)?)\s*%",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ClausePolicyThresholds:
    """Configurable numeric thresholds for heuristic procurement clause review."""

    max_standard_experience_years: int = 5
    high_experience_years: int = 10
    max_turnover_budget_multiplier: float = 2.5
    high_turnover_budget_multiplier: float = 4.0
    max_bid_security_pct: float = 5.0
    high_bid_security_pct: float = 10.0
    max_performance_bond_pct: float = 15.0
    high_performance_bond_pct: float = 20.0
    min_submission_window_hours: int = 72
    critical_submission_window_hours: int = 48


@dataclass(frozen=True)
class ClauseRule:
    """Declarative pattern rule for flagging tender clauses that merit human review."""

    code: str
    category: str
    phrases: tuple[str, ...]
    severity: str
    finding_status: str
    reason: str
    explanation: str
    recommendation: str
    skip_if_equivalent: bool = False


CLAUSE_RULES: tuple[ClauseRule, ...] = (
    ClauseRule(
        code="brand_lock_in",
        category="brand_or_manufacturer_reference",
        phrases=("sole brand", "no equivalents accepted", "no substitutes", "only from oem", "exclusively manufactured by"),
        severity="high",
        finding_status="requires_review",
        reason="Single-brand or OEM restriction detected without an equivalent-product qualifier",
        explanation=(
            "Specifying a single brand without allowing functional equivalents can restrict competition "
            "and may require documented technical justification under applicable agency rules."
        ),
        recommendation="Consider replacing the brand mandate with functional specifications or adding 'or equivalent'.",
        skip_if_equivalent=True,
    ),
    ClauseRule(
        code="tailored_experience",
        category="restrictive_eligibility",
        phrases=(
            "exact prior contract",
            "identical prior project",
            "prior work exclusively with",
            "must have previously supplied to this exact agency",
        ),
        severity="high",
        finding_status="requires_review",
        reason="Narrow eligibility phrasing referencing an exact prior contract or contracting agency",
        explanation=(
            "Requiring identical prior work or prior experience exclusively with one authority can "
            "narrow the qualified bidder pool and warrants eligibility review."
        ),
        recommendation="Assess whether comparable scope, scale, and technical complexity can be accepted.",
    ),
    ClauseRule(
        code="narrow_geographic_lockout",
        category="narrow_qualification",
        phrases=(
            "same district only",
            "registered within 10 km",
            "local office prior to bid",
            "must already hold an active contract with",
            "consortium bids are prohibited",
            "joint ventures are not permitted",
        ),
        severity="medium",
        finding_status="potential_concern",
        reason="Geographic, incumbent, or consortium condition that may narrow participation",
        explanation=(
            "Pre-bid local registration mandates, incumbent prerequisites, or joint-venture exclusions "
            "can limit competition unless supported by documented operational needs."
        ),
        recommendation="Verify operational or statutory justification; otherwise consider post-award mobilization or joint bids.",
    ),
    ClauseRule(
        code="proprietary_technical_spec",
        category="specific_technical_spec",
        phrases=("proprietary interface", "closed-source protocol", "must match exact dimensions"),
        severity="medium",
        finding_status="potential_concern",
        reason="Highly specific or proprietary technical specification",
        explanation=(
            "Prescriptive proprietary interfaces or exact dimensional mandates may align with a single "
            "vendor catalog and warrant independent technical review."
        ),
        recommendation="Confirm operational necessity and evaluate whether open standards or tolerance bands apply.",
        skip_if_equivalent=True,
    ),
    ClauseRule(
        code="restrictive_financial_terms",
        category="disproportionate_financial_criteria",
        phrases=("non-refundable tender fee", "cash deposit only", "guarantee solely from"),
        severity="medium",
        finding_status="potential_concern",
        reason="Financial submission condition that may warrant proportionality review",
        explanation=(
            "Limiting guarantee issuers, requiring cash-only deposits, or charging non-refundable fees "
            "may deter smaller qualified suppliers."
        ),
        recommendation="Review whether standard electronic or licensed-bank instruments can be accepted.",
    ),
)


def _split_clauses(text: str) -> list[str]:
    """Split extracted tender text into clean clause/sentence units, joining wrapped PDF lines."""
    unwrapped = re.sub(
        r"(?<![.!?:;\n])\n(?!\s*(?:[-*•]|\d+[.)]|Section|Article|Clause)\s|\n)",
        " ",
        text,
    )
    raw_parts = re.split(r"(?<=[.!?])\s+|\n+|;\s*", unwrapped)
    return [re.sub(r"\s+", " ", part).strip() for part in raw_parts if part and part.strip()]


def _has_equivalency_escape(clause_lower: str) -> bool:
    """Return True when a clause explicitly permits functional equivalents."""
    return any(pattern in clause_lower for pattern in _EQUIVALENCY_PATTERNS)


def _build_finding(
    *,
    code: str,
    category: str,
    severity: str,
    finding_status: str,
    matched_phrase: str,
    evidence_text: str,
    reason: str,
    explanation: str,
    recommendation: str,
) -> dict[str, Any]:
    """Build a normalized explainable clause finding payload."""
    clipped_evidence = evidence_text[:320] + ("..." if len(evidence_text) > 320 else "")
    return {
        "code": code,
        "category": category,
        "component": "clause_analyzer",
        "severity": severity,
        "finding_status": finding_status,
        "matched_phrase": matched_phrase,
        "evidence_text": clipped_evidence,
        "reason": reason,
        "explanation": explanation,
        "recommendation": recommendation,
    }


def _check_numeric_rules(
    clause: str,
    clause_lower: str,
    estimated_budget: Optional[Decimal],
    thresholds: ClausePolicyThresholds,
) -> list[dict[str, Any]]:
    """Evaluate configurable quantitative eligibility, brand/SKU, timeline, and financial checks."""
    findings: list[dict[str, Any]] = []
    has_equiv = _has_equivalency_escape(clause_lower)

    if not has_equiv:
        brand_match = _NAMED_BRAND_REGEX.search(clause)
        if brand_match:
            findings.append(
                _build_finding(
                    code="named_brand_without_equivalent",
                    category="brand_or_manufacturer_reference",
                    severity="medium",
                    finding_status="potential_concern",
                    matched_phrase=brand_match.group(0),
                    evidence_text=clause,
                    reason="Brand or manufacturer reference without an 'or equivalent' qualifier",
                    explanation=(
                        "Naming a specific brand or OEM without permitting equivalents may inadvertently "
                        "exclude compatible alternatives."
                    ),
                    recommendation="Verify whether an 'or equivalent' qualifier should be included.",
                )
            )
        sku_match = _SKU_PART_REGEX.search(clause)
        if sku_match:
            findings.append(
                _build_finding(
                    code="specific_sku_reference",
                    category="specific_technical_spec",
                    severity="medium",
                    finding_status="potential_concern",
                    matched_phrase=sku_match.group(0),
                    evidence_text=clause,
                    reason="Specific SKU or model number referenced without equivalent allowance",
                    explanation="Exact part numbers can narrow specifications to a single manufacturer catalog.",
                    recommendation="Review whether functional performance specs or 'or equivalent' wording can be used.",
                )
            )

    tol_match = _EXACT_TOLERANCE_REGEX.search(clause)
    if tol_match and not has_equiv:
        findings.append(
            _build_finding(
                code="zero_tolerance_technical_spec",
                category="specific_technical_spec",
                severity="low",
                finding_status="informational",
                matched_phrase=tol_match.group(0),
                evidence_text=clause,
                reason="Exact physical or performance value specified without a visible tolerance range",
                explanation="Exact target numbers without tolerance bounds may reflect technical necessity or single-product specs.",
                recommendation="Confirm with technical reviewers whether a tolerance band is appropriate.",
            )
        )

    win_match = _SHORT_WINDOW_REGEX.search(clause)
    if win_match:
        qty = int(win_match.group(1))
        unit = win_match.group(2).lower()
        hours = qty if unit.startswith("hour") else qty * 24
        if hours <= thresholds.min_submission_window_hours:
            is_submission = any(w in clause_lower for w in ("submit", "submission", "bid", "proposal", "tender"))
            is_critical = is_submission and hours <= thresholds.critical_submission_window_hours
            findings.append(
                _build_finding(
                    code="short_window",
                    category="restrictive_eligibility",
                    severity="high" if is_critical or hours <= thresholds.critical_submission_window_hours else "medium",
                    finding_status="requires_review" if is_critical else "potential_concern",
                    matched_phrase=win_match.group(0),
                    evidence_text=clause,
                    reason=(
                        f"Timeframe of {qty} {unit} is within the configured "
                        f"{thresholds.min_submission_window_hours}-hour review threshold"
                    ),
                    explanation=(
                        "Short preparation or delivery windows can limit bidder participation unless "
                        "supported by a documented emergency or operational rationale."
                    ),
                    recommendation="Verify urgency justification or evaluate extending the response window.",
                )
            )

    exp_match = _EXPERIENCE_YEARS_REGEX.search(clause)
    if exp_match:
        years = int(exp_match.group(1))
        if years >= thresholds.high_experience_years:
            findings.append(
                _build_finding(
                    code="excessive_experience_years",
                    category="unusual_experience_turnover",
                    severity="high",
                    finding_status="requires_review",
                    matched_phrase=exp_match.group(0),
                    evidence_text=clause,
                    reason=(
                        f"Minimum experience requirement ({years} years) meets or exceeds configured "
                        f"high-review threshold ({thresholds.high_experience_years} years)"
                    ),
                    explanation="High minimum experience thresholds can exclude capable newer vendors and merit proportionality review.",
                    recommendation="Confirm project complexity justifies this experience threshold against agency guidelines.",
                )
            )
        elif years > thresholds.max_standard_experience_years:
            findings.append(
                _build_finding(
                    code="elevated_experience_years",
                    category="unusual_experience_turnover",
                    severity="medium",
                    finding_status="potential_concern",
                    matched_phrase=exp_match.group(0),
                    evidence_text=clause,
                    reason=(
                        f"Experience requirement ({years} years) exceeds configured baseline "
                        f"({thresholds.max_standard_experience_years} years)"
                    ),
                    explanation="Experience thresholds above the configured baseline warrant proportionality review.",
                    recommendation="Document technical rationale for the required experience duration.",
                )
            )

    mult_match = _TURNOVER_MULTIPLIER_REGEX.search(clause)
    if mult_match:
        multiplier = float(mult_match.group(1))
        if multiplier > thresholds.max_turnover_budget_multiplier:
            is_high = multiplier >= thresholds.high_turnover_budget_multiplier
            findings.append(
                _build_finding(
                    code="disproportionate_turnover_multiplier",
                    category="unusual_experience_turnover",
                    severity="high" if is_high else "medium",
                    finding_status="requires_review" if is_high else "potential_concern",
                    matched_phrase=mult_match.group(0),
                    evidence_text=clause,
                    reason=(
                        f"Annual turnover requirement ({multiplier:g}x contract value) exceeds configured "
                        f"review threshold ({thresholds.max_turnover_budget_multiplier:g}x)"
                    ),
                    explanation="High turnover multipliers may restrict mid-sized qualified suppliers relative to contract scale.",
                    recommendation="Review turnover multiplier against applicable agency financial capacity policy.",
                )
            )
    elif estimated_budget and estimated_budget > 0:
        amt_match = _TURNOVER_AMOUNT_REGEX.search(clause)
        if amt_match:
            raw_num = Decimal(amt_match.group(1).replace(",", ""))
            scale = (amt_match.group(2) or "").lower()
            if scale in ("million", "m"):
                raw_num *= Decimal("1000000")
            elif scale in ("billion", "b"):
                raw_num *= Decimal("1000000000")
            ratio = float(raw_num / estimated_budget)
            if ratio > thresholds.max_turnover_budget_multiplier:
                is_high = ratio >= thresholds.high_turnover_budget_multiplier
                findings.append(
                    _build_finding(
                        code="disproportionate_turnover_amount",
                        category="disproportionate_financial_criteria",
                        severity="high" if is_high else "medium",
                        finding_status="requires_review" if is_high else "potential_concern",
                        matched_phrase=amt_match.group(0),
                        evidence_text=clause,
                        reason=(
                            f"Minimum turnover requirement ({ratio:.1f}x estimated tender budget) exceeds configured "
                            f"review threshold ({thresholds.max_turnover_budget_multiplier:g}x)"
                        ),
                        explanation="Required turnover appears high relative to the estimated tender budget and merits financial review.",
                        recommendation="Verify turnover requirement against applicable procurement policy and contract duration.",
                    )
                )

    bond_match = _BOND_PERCENT_REGEX.search(clause)
    if bond_match:
        kind = bond_match.group(1).lower()
        pct = float(bond_match.group(2))
        is_bid_security = any(k in kind for k in ("bid security", "earnest money", "emd"))
        threshold = thresholds.max_bid_security_pct if is_bid_security else thresholds.max_performance_bond_pct
        severe_threshold = thresholds.high_bid_security_pct if is_bid_security else thresholds.high_performance_bond_pct
        if pct > threshold:
            is_high = pct > severe_threshold
            findings.append(
                _build_finding(
                    code="disproportionate_financial_guarantee",
                    category="disproportionate_financial_criteria",
                    severity="high" if is_high else "medium",
                    finding_status="requires_review" if is_high else "potential_concern",
                    matched_phrase=bond_match.group(0),
                    evidence_text=clause,
                    reason=(
                        f"{bond_match.group(1).title()} of {pct:g}% exceeds the configured "
                        f"review threshold of {threshold:g}%"
                    ),
                    explanation="Elevated bid security or performance guarantee levels can tie up bidder liquidity and reduce participation.",
                    recommendation=f"Confirm whether {bond_match.group(1).lower()} aligns with applicable agency limits (configured threshold: {threshold:g}%).",
                )
            )

    return findings


def analyze_restrictive_clauses(
    text: str,
    estimated_budget: Optional[Decimal] = None,
    thresholds: Optional[ClausePolicyThresholds] = None,
) -> list[dict[str, Any]]:
    """Detect tender clauses that merit pre-publication review without making legal determinations."""
    if not text or not text.strip():
        return []

    policy = thresholds or ClausePolicyThresholds()
    findings: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()

    for clause in _split_clauses(text):
        clause_lower = clause.lower()
        has_equiv = _has_equivalency_escape(clause_lower)

        for rule in CLAUSE_RULES:
            if rule.skip_if_equivalent and has_equiv:
                continue
            for phrase in rule.phrases:
                if phrase in clause_lower:
                    dedup_key = (rule.code, clause_lower[:80])
                    if dedup_key not in seen_keys:
                        seen_keys.add(dedup_key)
                        findings.append(
                            _build_finding(
                                code=rule.code,
                                category=rule.category,
                                severity=rule.severity,
                                finding_status=rule.finding_status,
                                matched_phrase=phrase,
                                evidence_text=clause,
                                reason=rule.reason,
                                explanation=rule.explanation,
                                recommendation=rule.recommendation,
                            )
                        )
                    break

        for numeric_finding in _check_numeric_rules(clause, clause_lower, estimated_budget, policy):
            dedup_key = (numeric_finding["code"], clause_lower[:80])
            if dedup_key not in seen_keys:
                seen_keys.add(dedup_key)
                findings.append(numeric_finding)

    return findings
