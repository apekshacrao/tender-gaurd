# Owner: Vishal | Module: Bidder Data Pipeline
"""Deterministic field normalizers and parsers for Indian procurement & MCA company records."""

from __future__ import annotations

from datetime import datetime
import html
import re
from typing import Any, Optional

_WS_RE = re.compile(r"[\s\u00a0\u200b\ufeff]+")
_HTML_CR_RE = re.compile(r"&(?:amp)+#x0*d;?", re.IGNORECASE)
_HTML_LF_RE = re.compile(r"&(?:amp)+#x0*a;?", re.IGNORECASE)
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_CIN_STANDARD_RE = re.compile(r"^[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}$")
_FCRN_RE = re.compile(r"^F\d{5}$")
_LLPIN_RE = re.compile(r"^[A-Z]{3}-\d{4}$")

_CURRENCY_PREFIX_MAP = (
    ("₹", "INR"),
    ("rs.", "INR"),
    ("rs", "INR"),
    ("inr", "INR"),
    ("usd", "USD"),
    ("$", "USD"),
    ("eur", "EUR"),
    ("€", "EUR"),
)

_NUMBER_EXTRACT_RE = re.compile(r"[-+]?\d[\d,]*(?:\.\d+)?(?:[eE][-+]?\d+)?")

_STATE_CANONICAL_MAP: dict[str, str] = {
    "orissa": "Odisha",
    "odisha": "Odisha",
    "nct of delhi": "Delhi",
    "delhi": "Delhi",
    "new delhi": "Delhi",
    "jammu & kashmir": "Jammu and Kashmir",
    "jammu and kashmir": "Jammu and Kashmir",
    "j & k": "Jammu and Kashmir",
    "tamilnadu": "Tamil Nadu",
    "tamil nadu": "Tamil Nadu",
    "chattisgarh": "Chhattisgarh",
    "chhattisgarh": "Chhattisgarh",
    "uttaranchal": "Uttarakhand",
    "uttarakhand": "Uttarakhand",
    "pondicherry": "Puducherry",
    "puducherry": "Puducherry",
    "andaman & nicobar islands": "Andaman and Nicobar Islands",
    "andaman and nicobar islands": "Andaman and Nicobar Islands",
    "dadra & nagar haveli": "Dadra and Nagar Haveli and Daman and Diu",
    "daman and diu": "Dadra and Nagar Haveli and Daman and Diu",
}

_LEGAL_SUFFIX_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bPVT\.?\s*LTD\.?\b"), "PRIVATE LIMITED"),
    (re.compile(r"\bPRIVATE\s+LTD\.?\b"), "PRIVATE LIMITED"),
    (re.compile(r"\bP\.?\s*LTD\.?\b"), "PRIVATE LIMITED"),
    (re.compile(r"\bLTD\.?\b"), "LIMITED"),
    (re.compile(r"\bCO\.?\b"), "COMPANY"),
)

_LEADING_HONORIFIC_RE = re.compile(r"^(?:M/S\.?|MESSRS\.?|SHRI|SMT)\s+", re.IGNORECASE)
_NON_ALNUM_SPACE_RE = re.compile(r"[^A-Z0-9\s]+")

_DATE_FORMATS: tuple[str, ...] = (
    "%d-%b-%Y %I:%M %p",
    "%d-%b-%Y %H:%M:%S",
    "%d-%b-%Y %H:%M",
    "%d-%b-%Y",
    "%d-%m-%Y %I:%M %p",
    "%d-%m-%Y %H:%M:%S",
    "%d-%m-%Y",
    "%d/%m/%Y %I:%M %p",
    "%d/%m/%Y",
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d",
)


def clean_whitespace(value: Any) -> Optional[str]:
    """Collapse standard and non-breaking whitespace; return None if empty."""
    if value is None:
        return None
    text = str(value).replace("\xa0", " ").replace("\u200b", "")
    text = _WS_RE.sub(" ", text).strip()
    return text or None


def clean_html_artifacts(value: Any) -> Optional[str]:
    """Decode repeated HTML entities and scrape escape artifacts without altering meaning."""
    if value is None:
        return None
    text = str(value)
    text = _HTML_CR_RE.sub(" ", text)
    text = _HTML_LF_RE.sub(" ", text)
    for _ in range(2):
        unescaped = html.unescape(text)
        if unescaped == text:
            break
        text = unescaped
    return clean_whitespace(text)


def normalize_column_name(name: str) -> str:
    """Convert raw column headers into consistent snake_case identifiers."""
    cleaned = clean_whitespace(name) or ""
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", cleaned).strip("_").lower()
    return cleaned


def normalize_cin(value: Any) -> tuple[Optional[str], bool]:
    """Trim/uppercase CIN or FCRN and report whether it matches known MCA identifier formats."""
    cleaned = clean_whitespace(value)
    if not cleaned:
        return None, False
    norm = cleaned.upper().replace(" ", "")
    is_valid = bool(
        _CIN_STANDARD_RE.match(norm) or _FCRN_RE.match(norm) or _LLPIN_RE.match(norm)
    )
    return norm, is_valid


def normalize_company_name(value: Any) -> tuple[Optional[str], Optional[str]]:
    """Return `(clean_display_name, canonical_match_key)` while leaving raw source untouched."""
    cleaned = clean_html_artifacts(value)
    if not cleaned:
        return None, None
    key = _LEADING_HONORIFIC_RE.sub("", cleaned).upper()
    key = _NON_ALNUM_SPACE_RE.sub(" ", key)
    key = _WS_RE.sub(" ", key).strip()
    for pattern, repl in _LEGAL_SUFFIX_REPLACEMENTS:
        key = pattern.sub(repl, key)
    key = _WS_RE.sub(" ", key).strip()
    return cleaned, (key or None)


def normalize_organisation_name(value: Any) -> Optional[str]:
    """Clean HTML artifacts and extra whitespace in procuring organisation names."""
    return clean_html_artifacts(value)


def normalize_state_name(value: Any) -> Optional[str]:
    """Standardize Indian state/UT names while preserving unrecognized values cleanly."""
    cleaned = clean_whitespace(value)
    if not cleaned:
        return None
    mapped = _STATE_CANONICAL_MAP.get(cleaned.lower())
    if mapped:
        return mapped
    return " ".join(part.capitalize() if part.lower() != "and" else "and" for part in cleaned.split())


def normalize_address(value: Any) -> Optional[str]:
    """Normalize address formatting for evidence comparison without inventing fields."""
    cleaned = clean_html_artifacts(value)
    if not cleaned:
        return None
    cleaned = re.sub(r"\s*,\s*", ", ", cleaned)
    cleaned = re.sub(r"(?:,\s*){2,}", ", ", cleaned).strip(" ,")
    return cleaned or None


def validate_email(value: Any) -> tuple[Optional[str], bool]:
    """Normalize email address casing/whitespace and check basic RFC-like structure."""
    cleaned = clean_whitespace(value)
    if not cleaned:
        return None, False
    lowered = cleaned.lower()
    return lowered, bool(_EMAIL_RE.match(lowered))


def parse_currency_value(value: Any) -> tuple[Optional[float], Optional[str], Optional[str]]:
    """Parse monetary strings like `'₹ 20441'` or `'1874075'` into `(amount, currency, error)`."""
    if value is None:
        return None, None, None
    cleaned = clean_html_artifacts(value)
    if not cleaned:
        return None, None, None

    lowered = cleaned.lower()
    currency: Optional[str] = None
    for prefix, code in _CURRENCY_PREFIX_MAP:
        if prefix in lowered:
            currency = code
            break

    # Reject strings with multiple separate numeric tokens (ambiguous amounts)
    matches = _NUMBER_EXTRACT_RE.findall(cleaned)
    if len(matches) != 1:
        return None, currency, f"unparseable_currency:{cleaned[:60]}"

    num_token = matches[0].replace(",", "")
    try:
        amount = float(num_token)
    except ValueError:
        return None, currency, f"invalid_float:{cleaned[:60]}"

    if currency is None:
        # Check if any unexpected alpha characters remain besides whitespace
        remainder = _NUMBER_EXTRACT_RE.sub("", cleaned).strip()
        if remainder:
            return None, None, f"unexpected_currency_tokens:{remainder[:40]}"

    return amount, currency, None


def parse_int_value(value: Any) -> tuple[Optional[int], Optional[str]]:
    """Parse integer strings cleanly without treating missing values as zero."""
    cleaned = clean_whitespace(value)
    if not cleaned:
        return None, None
    cleaned_num = cleaned.replace(",", "")
    if re.fullmatch(r"[-+]?\d+", cleaned_num):
        return int(cleaned_num), None
    return None, f"invalid_int:{cleaned[:40]}"


def parse_procurement_date(value: Any) -> tuple[Optional[str], Optional[str]]:
    """Parse observed procurement/registration date strings into ISO-8601 strings."""
    cleaned = clean_whitespace(value)
    if not cleaned:
        return None, None

    # Handle truncated timezone offsets seen in scraped timestamps like '...+02'
    iso_candidate = cleaned
    if re.search(r"[+-]\d{2}$", iso_candidate):
        iso_candidate = iso_candidate + ":00"
    try:
        parsed_iso = datetime.fromisoformat(iso_candidate)
        return parsed_iso.isoformat(), None
    except ValueError:
        pass

    for fmt in _DATE_FORMATS:
        try:
            dt = datetime.strptime(cleaned, fmt)
            return dt.isoformat(), None
        except ValueError:
            continue

    return None, f"unparseable_date:{cleaned[:50]}"
