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
class ClauseRule:
    """Declarative pattern rule for detecting potentially restrictive procurement clauses."""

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
        finding_status="confirmed_violation",
        reason="Explicit single-brand or OEM lock-in without allowing functional equivalents",
        explanation=(
            "Public procurement standards generally require generic functional specifications or an "
            "'or equivalent' clause; mandating a single brand excludes competing suppliers."
        ),
        recommendation="Replace brand mandate with functional specifications or append 'or equivalent'.",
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
        finding_status="confirmed_violation",
        reason="Tailored eligibility requirement referencing an exact prior contract or agency",
        explanation=(
            "Requiring identical prior work or experience with a specific contracting authority "
            "unduly restricts qualified entrants from comparable sectors."
        ),
        recommendation="Broaden eligibility to comparable scope, scale, and complexity across public or private projects.",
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
        reason="Potentially narrow geographic, incumbent, or consortium qualification restriction",
        explanation=(
            "Restricting participation by pre-bid local office presence, incumbent contract status, or banning "
            "joint ventures can unnecessarily narrow competition unless legally justified."
        ),
        recommendation="Verify whether statutory or operational justification exists; otherwise allow post-award mobilization or joint bids.",
    ),
    ClauseRule(
        code="proprietary_technical_spec",
        category="specific_technical_spec",
        phrases=("proprietary interface", "closed-source protocol", "must match exact dimensions"),
        severity="medium",
        finding_status="potential_concern",
        reason="Unusually specific or proprietary technical specification",
        explanation=(
            "Prescriptive proprietary interfaces or zero-tolerance dimensions may correspond to a single "
            "vendor's catalog and warrant technical peer review."
        ),
        recommendation="Confirm operational necessity and specify industry-standard open interfaces or tolerance ranges.",
        skip_if_equivalent=True,
    ),
    ClauseRule(
        code="restrictive_financial_terms",
        category="disproportionate_financial_criteria",
        phrases=("non-refundable tender fee", "cash deposit only", "guarantee solely from"),
        severity="medium",
        finding_status="potential_concern",
        reason="Potentially restrictive financial submission condition",
        explanation=(
            "Restricting bid guarantees to a single bank, cash-only payments, or high non-refundable fees "
            "can create artificial barriers for SMEs and new entrants."
        ),
        recommendation="Accept standard bank guarantees/electronic instruments from any licensed financial institution.",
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
) -> list[dict[str, Any]]:
    """Evaluate quantitative eligibility, brand/SKU, timeline, and financial threshold rules."""
    findings: list[dict[str, Any]] = []
    has_equiv = _has_equivalency_escape(clause_lower)

    # 1. Named brand/model or SKU without equivalency clause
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
                        "exclude compliant alternatives."
                    ),
                    recommendation="Verify whether an 'or equivalent' clause should be added.",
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
                    explanation="Exact part numbers can lock specifications to one manufacturer catalog.",
                    recommendation="Replace SKU with functional performance specs or add 'or equivalent'.",
                )
            )

    # 2. Exact zero-tolerance technical measurements
    tol_match = _EXACT_TOLERANCE_REGEX.search(clause)
    if tol_match and not has_equiv:
        findings.append(
            _build_finding(
                code="zero_tolerance_technical_spec",
                category="specific_technical_spec",
                severity="low",
                finding_status="potential_concern",
                matched_phrase=tol_match.group(0),
                evidence_text=clause,
                reason="Exact physical or performance measurement specified without tolerance range",
                explanation="Unusually exact measurements without +/- tolerance bands can single out one product.",
                recommendation="Express technical parameter as an acceptable minimum/range unless physically constrained.",
            )
        )

    # 3. Short submission/delivery window (flag <= 72 hours or <= 5 days; ignore normal >= 14 day windows)
    win_match = _SHORT_WINDOW_REGEX.search(clause)
    if win_match:
        qty = int(win_match.group(1))
        unit = win_match.group(2).lower()
        hours = qty if unit.startswith("hour") else qty * 24
        if hours <= 72:
            is_submission = any(w in clause_lower for w in ("submit", "submission", "bid", "proposal", "tender"))
            findings.append(
                _build_finding(
                    code="short_window",
                    category="restrictive_eligibility",
                    severity="high" if is_submission or hours <= 48 else "medium",
                    finding_status="confirmed_violation" if is_submission and hours <= 48 else "potential_concern",
                    matched_phrase=win_match.group(0),
                    evidence_text=clause,
                    reason=f"Short {qty}-{unit} timeframe may limit bidder preparation or mobilization",
                    explanation=(
                        "Compressed windows under 72 hours favor pre-informed incumbents and reduce competitive participation."
                    ),
                    recommendation="Confirm urgency justification or extend window to standard procurement timelines.",
                )
            )

    # 4. Experience years threshold (> 5 years triggers review; <= 5 years is normal)
    exp_match = _EXPERIENCE_YEARS_REGEX.search(clause)
    if exp_match:
        years = int(exp_match.group(1))
        if years >= 10:
            findings.append(
                _build_finding(
                    code="excessive_experience_years",
                    category="unusual_experience_turnover",
                    severity="high",
                    finding_status="confirmed_violation" if years >= 15 else "potential_concern",
                    matched_phrase=exp_match.group(0),
                    evidence_text=clause,
                    reason=f"High minimum experience requirement ({years} years)",
                    explanation="Requiring 10+ years of specialized experience can exclude capable newer vendors.",
                    recommendation="Assess whether 3–5 years of relevant experience plus technical capacity suffices.",
                )
            )
        elif years >= 6:
            findings.append(
                _build_finding(
                    code="elevated_experience_years",
                    category="unusual_experience_turnover",
                    severity="medium",
                    finding_status="potential_concern",
                    matched_phrase=exp_match.group(0),
                    evidence_text=clause,
                    reason=f"Moderately strict experience requirement ({years} years)",
                    explanation="Experience thresholds above 5 years merit proportionality review against project complexity.",
                    recommendation="Document technical rationale for requiring more than 5 years of experience.",
                )
            )

    # 5. Turnover multiplier (> 2.5x estimated budget) or absolute turnover vs budget
    mult_match = _TURNOVER_MULTIPLIER_REGEX.search(clause)
    if mult_match:
        multiplier = float(mult_match.group(1))
        if multiplier > 2.5:
            findings.append(
                _build_finding(
                    code="disproportionate_turnover_multiplier",
                    category="unusual_experience_turnover",
                    severity="high" if multiplier >= 4.0 else "medium",
                    finding_status="confirmed_violation" if multiplier >= 5.0 else "potential_concern",
                    matched_phrase=mult_match.group(0),
                    evidence_text=clause,
                    reason=f"Annual turnover requirement ({multiplier:g}x contract value) exceeds typical 1.5x–2x norm",
                    explanation="Excessive turnover multipliers restrict mid-sized qualified bidders without improving delivery assurance.",
                    recommendation="Align minimum annual turnover to 1.5x–2.0x annualized contract value.",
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
            ratio = raw_num / estimated_budget
            if ratio > Decimal("2.5"):
                findings.append(
                    _build_finding(
                        code="disproportionate_turnover_amount",
                        category="disproportionate_financial_criteria",
                        severity="high" if ratio >= Decimal("4.0") else "medium",
                        finding_status="confirmed_violation" if ratio >= Decimal("5.0") else "potential_concern",
                        matched_phrase=amt_match.group(0),
                        evidence_text=clause,
                        reason=f"Minimum turnover requirement is {float(ratio):.1f}x the estimated tender budget",
                        explanation="Financial qualification threshold appears disproportionate to the tender's estimated budget.",
                        recommendation="Review turnover threshold against standard proportionality guidelines.",
                    )
                )

    # 6. Bid security / EMD / performance bond percentages
    bond_match = _BOND_PERCENT_REGEX.search(clause)
    if bond_match:
        kind = bond_match.group(1).lower()
        pct = float(bond_match.group(2))
        is_bid_security = any(k in kind for k in ("bid security", "earnest money", "emd"))
        threshold = 5.0 if is_bid_security else 15.0
        severe_threshold = 10.0 if is_bid_security else 20.0
        if pct > threshold:
            findings.append(
                _build_finding(
                    code="disproportionate_financial_guarantee",
                    category="disproportionate_financial_criteria",
                    severity="high" if pct > severe_threshold else "medium",
                    finding_status="confirmed_violation" if pct > severe_threshold else "potential_concern",
                    matched_phrase=bond_match.group(0),
                    evidence_text=clause,
                    reason=f"{bond_match.group(1).title()} of {pct:g}% exceeds typical {threshold:g}% ceiling",
                    explanation="Excessive bid security or performance guarantee ties up working capital and deters competitive bids.",
                    recommendation=f"Consider reducing {bond_match.group(1).lower()} within standard limits (<= {threshold:g}%).",
                )
            )

    return findings


def analyze_restrictive_clauses(
    text: str,
    estimated_budget: Optional[Decimal] = None,
) -> list[dict[str, Any]]:
    """Detect potentially restrictive, disproportionate, or tailored tender clauses with evidence."""
    if not text or not text.strip():
        return []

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

        for numeric_finding in _check_numeric_rules(clause, clause_lower, estimated_budget):
            dedup_key = (numeric_finding["code"], clause_lower[:80])
            if dedup_key not in seen_keys:
                seen_keys.add(dedup_key)
                findings.append(numeric_finding)

    return findings
