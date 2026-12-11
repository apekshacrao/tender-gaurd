# Owner: Vishal | Module: Bidder Intelligence (Stage 6)
"""Phase 6.1: Identity-aware bidder eligibility, placeholder screening, and completeness assessment."""

from __future__ import annotations

import math
import re
from typing import Any, Mapping, Optional

from app.modules.bidder.intelligence.schemas import EligibilityAssessment, EligibilityStatus
from app.modules.bidder.ml.feature_audit import PRIMARY_MODEL_FEATURES

# Known placeholder patterns observed in Stage 5.1 identity audit (do not discard from raw storage;
# deprioritize/exclude from verified entity intelligence escalation).
_NON_ALPHA_OR_DIGITS_RE = re.compile(r"^[^A-Za-z]*$")
_GENERIC_PLACEHOLDER_RE = re.compile(
    r"^(?:\d+\s*BIDDERS?|BIDDER\s*\d+|NA|N\s*/?\s*A|NONE|NIL|NULL|UNKNOWN|NOT\s*APPLICABLE|TEST|DUMMY|SAMPLE|XYZ)$",
    re.IGNORECASE,
)


def classify_placeholder_key(bidder_key: Optional[str]) -> tuple[bool, Optional[str]]:
    """Detect placeholder, punctuation-only, numeric-only, or under-length bidder identifiers."""
    if bidder_key is None:
        return True, "missing_bidder_key"
    cleaned = str(bidder_key).strip()
    if not cleaned:
        return True, "empty_bidder_key"
    if _NON_ALPHA_OR_DIGITS_RE.fullmatch(cleaned):
        return True, "non_alphabetic_or_numeric_only_key"
    if len(cleaned) < 3:
        return True, "identifier_shorter_than_3_characters"
    if _GENERIC_PLACEHOLDER_RE.fullmatch(cleaned):
        return True, "known_placeholder_bidder_token"
    return False, None


def derive_resolution_status(feature_row: Mapping[str, Any]) -> tuple[str, Optional[str], Optional[str]]:
    """Resolve entity status while strictly isolating unverified `needs_review` candidate CINs."""
    entity_key = str(feature_row.get("bidder_entity_key") or "").strip()
    raw_cin = feature_row.get("matched_cin")
    cin = str(raw_cin).strip().upper() if raw_cin is not None and str(raw_cin).strip() else None
    if cin and entity_key.upper() == cin:
        return "resolved", cin, None
    if cin:
        return "needs_review", None, cin
    return "unresolved", None, None


def _is_populated_number(val: Any) -> bool:
    if val is None:
        return False
    try:
        f = float(val)
    except (TypeError, ValueError):
        return False
    return math.isfinite(f)


def assess_bidder_eligibility(
    feature_row: Mapping[str, Any],
    *,
    has_valid_primary_signal: bool = True,
) -> EligibilityAssessment:
    """Evaluate bidder key validity, entity resolution confidence, and analytical suitability."""
    raw_key = feature_row.get("bidder_entity_key")
    entity_key = str(raw_key).strip() if raw_key is not None else ""
    display_name = feature_row.get("bidder_display_name")

    is_placeholder, placeholder_reason = classify_placeholder_key(entity_key)
    is_valid_key = bool(entity_key) and not is_placeholder
    res_status, verified_cin, candidate_cin = derive_resolution_status(feature_row)
    is_verified = res_status == "resolved"

    total_feats = len(PRIMARY_MODEL_FEATURES)
    populated = sum(1 for col in PRIMARY_MODEL_FEATURES if _is_populated_number(feature_row.get(col)))
    completeness = round(populated / total_feats, 4) if total_feats else 0.0

    restrictions: list[str] = []
    if is_placeholder:
        restrictions.append(
            f"Placeholder/non-meaningful source identifier detected ({placeholder_reason}); "
            "records may mix unrelated tenders and are ineligible for high-priority corporate attribution."
        )
    if res_status == "needs_review":
        restrictions.append(
            "Entity resolution status is 'needs_review'; candidate CIN is retained for manual verification "
            "and MUST NOT be treated as a confirmed legal identity."
        )
    elif res_status == "unresolved":
        restrictions.append(
            "Entity resolution status is 'unresolved'; profile reflects normalized source-record strings "
            "rather than a verified MCA registered company."
        )

    if completeness < 0.70:
        restrictions.append(
            f"Feature completeness is limited ({populated}/{total_feats} features populated)."
        )
    if not has_valid_primary_signal:
        restrictions.append("Primary Stage 5 Isolation Forest anomaly signal is unavailable or invalid.")

    awards_cnt = int(feature_row.get("awards_received_count") or 0)
    if is_placeholder:
        eligibility_status: EligibilityStatus = "excluded_placeholder"
    elif populated < 5 or (awards_cnt <= 0 and not has_valid_primary_signal):
        eligibility_status = "insufficient_evidence"
    elif completeness < 0.80 or not has_valid_primary_signal:
        eligibility_status = "limited_data"
    elif not is_verified:
        eligibility_status = "eligible_with_restrictions"
    else:
        eligibility_status = "eligible"

    return EligibilityAssessment(
        bidder_entity_key=entity_key or "unknown",
        bidder_display_name=str(display_name) if display_name is not None else None,
        entity_resolution_status=res_status,
        is_valid_key=is_valid_key,
        is_placeholder=is_placeholder,
        placeholder_reason=placeholder_reason,
        is_verified_cin_entity=is_verified,
        verified_cin=verified_cin,
        candidate_cin_unverified=candidate_cin,
        eligibility_status=eligibility_status,
        populated_feature_count=populated,
        total_primary_features=total_feats,
        data_completeness=completeness,
        can_generate_behavioural_profile=(not is_placeholder and populated >= 5),
        can_attribute_legal_entity=is_verified,
        restrictions=restrictions,
    )
