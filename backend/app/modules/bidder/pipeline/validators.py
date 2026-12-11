# Owner: Vishal | Module: Bidder Data Pipeline
"""Validation rules and quarantine flaggers for TenderGuard procurement & company batches."""

from __future__ import annotations

from collections import Counter
from typing import Any, Optional

import pandas as pd

KNOWN_TENDER_STATUSES = frozenset({"active", "archived"})
KNOWN_TENDER_PORTAL_TYPES = frozenset({"org", "state", "central"})
KNOWN_MCA_STATUSES = frozenset(
    {"ACTV", "STOF", "UPSO", "ULIQ", "AMAL", "CLLP", "DISD", "DORM", "NAEF", "LIQD", "CLLD"}
)


def _has_value(val: Any) -> bool:
    """Safely check non-null, non-NaN, non-empty values (prevents bool(np.nan) == True bugs)."""
    if val is None or pd.isna(val):
        return False
    if isinstance(val, str) and val.strip() == "":
        return False
    return True


def _append_flag(flags: list[list[str]], idx: int, flag: str) -> None:
    flags[idx].append(flag)


def summarize_validation_flags(flags_col: list[list[str]]) -> dict[str, int]:
    """Count occurrences of each validation flag across a batch."""
    counts: Counter[str] = Counter()
    for row_flags in flags_col:
        for flag in row_flags:
            counts[flag] += 1
    return dict(counts)


def finalize_flag_columns(
    df: pd.DataFrame, flags: list[list[str]]
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Attach `validation_flags` & `is_quarantined` without dropping records; return `(all_df, quarantined_df, stats)`."""
    out = df.copy()
    out["validation_flags"] = ["|".join(f) if f else None for f in flags]
    out["is_quarantined"] = [bool(f) for f in flags]
    quarantined = out[out["is_quarantined"]].copy()
    stats = {
        "rows_checked": int(len(out)),
        "quarantined_rows": int(len(quarantined)),
        "clean_rows": int(len(out) - len(quarantined)),
        "flag_counts": summarize_validation_flags(flags),
    }
    return out, quarantined, stats


def validate_company_batch(
    df: pd.DataFrame, seen_cins: Optional[set[str]] = None
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Validate cleaned registered_companies batch; flags issues without dropping optional-field rows."""
    flags: list[list[str]] = [[] for _ in range(len(df))]
    local_seen = seen_cins if seen_cins is not None else set()

    for idx, row in enumerate(df.itertuples(index=False)):
        cin = getattr(row, "cin_normalized", None)
        if not _has_value(cin):
            _append_flag(flags, idx, "missing_cin")
        else:
            cin_str = str(cin)
            if not bool(getattr(row, "cin_format_valid", False)):
                _append_flag(flags, idx, "unusual_cin_format")
            if cin_str in local_seen:
                _append_flag(flags, idx, "duplicate_cin")
            else:
                local_seen.add(cin_str)

        if not _has_value(getattr(row, "company_name_clean", None)):
            _append_flag(flags, idx, "missing_company_name")

        if _has_value(getattr(row, "date_of_registration_raw", None)) and not _has_value(
            getattr(row, "date_of_registration_iso", None)
        ):
            _append_flag(flags, idx, "invalid_registration_date")

        if _has_value(getattr(row, "email_raw", None)) and not bool(getattr(row, "email_valid", False)):
            _append_flag(flags, idx, "invalid_email_format")

        auth_cap = getattr(row, "authorized_cap_num", None)
        paid_cap = getattr(row, "paidup_capital_num", None)
        if _has_value(auth_cap) and float(auth_cap) < 0:
            _append_flag(flags, idx, "negative_authorized_cap")
        if _has_value(paid_cap) and float(paid_cap) < 0:
            _append_flag(flags, idx, "negative_paidup_capital")
        if _has_value(getattr(row, "authorized_cap_error", None)):
            _append_flag(flags, idx, "invalid_authorized_cap")
        if _has_value(getattr(row, "paidup_capital_error", None)):
            _append_flag(flags, idx, "invalid_paidup_capital")

    return finalize_flag_columns(df, flags)


def validate_tender_listing_batch(
    df: pd.DataFrame, seen_internal_ids: Optional[set[str]] = None
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Validate cleaned `tenders` listing batch."""
    flags: list[list[str]] = [[] for _ in range(len(df))]
    local_seen = seen_internal_ids if seen_internal_ids is not None else set()

    for idx, row in enumerate(df.itertuples(index=False)):
        iid = getattr(row, "internal_id", None)
        tid = getattr(row, "tender_id", None)
        if not _has_value(iid):
            _append_flag(flags, idx, "missing_internal_id")
        else:
            iid_str = str(iid)
            if iid_str in local_seen:
                _append_flag(flags, idx, "duplicate_internal_id")
            else:
                local_seen.add(iid_str)
        if not _has_value(tid):
            _append_flag(flags, idx, "missing_tender_id")

        status = getattr(row, "status_clean", None)
        if _has_value(status) and str(status) not in KNOWN_TENDER_STATUSES:
            _append_flag(flags, idx, "unexpected_tender_status")

        portal = getattr(row, "portal_type_clean", None)
        if _has_value(portal) and str(portal) not in KNOWN_TENDER_PORTAL_TYPES:
            _append_flag(flags, idx, "unexpected_portal_type")

        pub_iso = getattr(row, "e_published_date_iso", None)
        close_iso = getattr(row, "bid_submission_closing_date_iso", None)
        if _has_value(getattr(row, "e_published_date_error", None)):
            _append_flag(flags, idx, "invalid_e_published_date")
        if _has_value(getattr(row, "bid_submission_closing_date_error", None)):
            _append_flag(flags, idx, "invalid_closing_date")
        if _has_value(getattr(row, "tender_opening_date_error", None)):
            _append_flag(flags, idx, "invalid_opening_date")
        if _has_value(pub_iso) and _has_value(close_iso) and str(close_iso) < str(pub_iso):
            _append_flag(flags, idx, "closing_before_publish_date")

    return finalize_flag_columns(df, flags)


def validate_aoc_listing_batch(
    df: pd.DataFrame, seen_internal_ids: Optional[set[str]] = None
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Validate cleaned `aoc_tenders` listing batch."""
    flags: list[list[str]] = [[] for _ in range(len(df))]
    local_seen = seen_internal_ids if seen_internal_ids is not None else set()

    for idx, row in enumerate(df.itertuples(index=False)):
        iid = getattr(row, "internal_id", None)
        tid = getattr(row, "tender_id", None)
        if not _has_value(iid):
            _append_flag(flags, idx, "missing_internal_id")
        else:
            iid_str = str(iid)
            if iid_str in local_seen:
                _append_flag(flags, idx, "duplicate_internal_id")
            else:
                local_seen.add(iid_str)
        if not _has_value(tid):
            _append_flag(flags, idx, "missing_tender_id")

        portal = getattr(row, "portal_type_clean", None)
        if _has_value(portal) and str(portal) not in KNOWN_TENDER_PORTAL_TYPES:
            _append_flag(flags, idx, "unexpected_portal_type")

        yr = getattr(row, "year_num", None)
        if _has_value(yr) and (int(yr) < 2000 or int(yr) > 2030):
            _append_flag(flags, idx, "unexpected_year")
        if _has_value(getattr(row, "year_error", None)):
            _append_flag(flags, idx, "invalid_year")

        if _has_value(getattr(row, "aoc_date_error", None)):
            _append_flag(flags, idx, "invalid_aoc_date")
        if _has_value(getattr(row, "closing_date_error", None)):
            _append_flag(flags, idx, "invalid_closing_date")

    return finalize_flag_columns(df, flags)


def validate_tender_details_batch(
    df: pd.DataFrame, seen_internal_ids: Optional[set[str]] = None
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Validate flattened `tender_details` batch."""
    flags: list[list[str]] = [[] for _ in range(len(df))]
    local_seen = seen_internal_ids if seen_internal_ids is not None else set()

    for idx, row in enumerate(df.itertuples(index=False)):
        iid = getattr(row, "internal_id", None)
        if not _has_value(iid):
            _append_flag(flags, idx, "missing_internal_id")
        else:
            iid_str = str(iid)
            if iid_str in local_seen:
                _append_flag(flags, idx, "duplicate_internal_id")
            else:
                local_seen.add(iid_str)
        if not _has_value(getattr(row, "tender_id", None)):
            _append_flag(flags, idx, "missing_tender_id")
        if not bool(getattr(row, "json_parse_ok", False)):
            _append_flag(flags, idx, "malformed_details_json")

        emd = getattr(row, "emd_amount", None)
        fee = getattr(row, "tender_fee_amount", None)
        if _has_value(emd) and float(emd) < 0:
            _append_flag(flags, idx, "negative_emd")
        if _has_value(fee) and float(fee) < 0:
            _append_flag(flags, idx, "negative_tender_fee")
        if _has_value(getattr(row, "parse_errors", None)):
            _append_flag(flags, idx, "detail_field_parse_error")

    return finalize_flag_columns(df, flags)


def validate_aoc_details_batch(
    df: pd.DataFrame, seen_internal_ids: Optional[set[str]] = None
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Validate flattened `aoc_details` batch."""
    flags: list[list[str]] = [[] for _ in range(len(df))]
    local_seen = seen_internal_ids if seen_internal_ids is not None else set()

    for idx, row in enumerate(df.itertuples(index=False)):
        iid = getattr(row, "internal_id", None)
        if not _has_value(iid):
            _append_flag(flags, idx, "missing_internal_id")
        else:
            iid_str = str(iid)
            if iid_str in local_seen:
                _append_flag(flags, idx, "duplicate_internal_id")
            else:
                local_seen.add(iid_str)
        if not _has_value(getattr(row, "tender_id", None)):
            _append_flag(flags, idx, "missing_tender_id")
        if not bool(getattr(row, "json_parse_ok", False)):
            _append_flag(flags, idx, "malformed_details_json")

        cval = getattr(row, "contract_value_amount", None)
        if _has_value(cval) and float(cval) < 0:
            _append_flag(flags, idx, "negative_contract_value")

        bids = getattr(row, "number_of_bids_received", None)
        if _has_value(bids) and int(bids) <= 0:
            _append_flag(flags, idx, "non_positive_bids_received")

        if not _has_value(getattr(row, "selected_bidder_name_clean", None)):
            _append_flag(flags, idx, "missing_selected_bidder")

        if _has_value(getattr(row, "parse_errors", None)):
            _append_flag(flags, idx, "detail_field_parse_error")

    return finalize_flag_columns(df, flags)
