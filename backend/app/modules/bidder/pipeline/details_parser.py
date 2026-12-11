# Owner: Vishal | Module: Bidder Data Pipeline
"""Schema-discovering parser & flattener for `tender_details` and `aoc_details` `details_json`."""

from __future__ import annotations

from collections import Counter
import json
import logging
from typing import Any, Iterable, Optional

from app.modules.bidder.pipeline.normalizers import (
    clean_html_artifacts,
    clean_whitespace,
    normalize_address,
    normalize_company_name,
    normalize_organisation_name,
    parse_currency_value,
    parse_int_value,
    parse_procurement_date,
)

logger = logging.getLogger(__name__)

TENDER_DETAILS_KNOWN_KEYS: frozenset[str] = frozenset(
    {
        "EMD",
        "EMD *",
        "Name",
        "Address",
        "Location",
        "Tender Fee",
        "Tender Fee *",
        "Tender Type",
        "Tender Title",
        "Tender Category",
        "Tender Document",
        "ePublished Date",
        "Bid Opening Date",
        "Product Category",
        "Work Description",
        "Organisation Name",
        "Organisation Type",
        "Product Sub-Category",
        "Bid Submission End Date",
        "Tender Reference Number",
        "Bid Submission Start Date",
        "Document Download End Date",
        "Document Download Start Date",
    }
)

AOC_DETAILS_KNOWN_KEYS: frozenset[str] = frozenset(
    {
        "Tender Type",
        "Contract Date",
        "Contract Value",
        "Published Date",
        "Award Published Date",
        "Tender Document",
        "Tender Ref. No.",
        "Organisation Name",
        "Tender Description",
        "Number of bids received",
        "Name of the selected bidder(s)",
        "Address of the selected bidder(s)",
        "Date of Completion/Completion Period in Days",
    }
)


def discover_details_keys(raw_json_values: Iterable[Any]) -> dict[str, Any]:
    """Scan `details_json` records to discover observed keys and malformed JSON counts."""
    key_counts: Counter[str] = Counter()
    parsed = 0
    malformed = 0
    empty = 0

    for raw in raw_json_values:
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            empty += 1
            continue
        try:
            obj = json.loads(raw) if isinstance(raw, str) else raw
            if not isinstance(obj, dict):
                malformed += 1
                continue
            parsed += 1
            for k in obj.keys():
                key_counts[str(k)] += 1
        except Exception:
            malformed += 1

    return {
        "parsed_records": parsed,
        "empty_records": empty,
        "malformed_records": malformed,
        "discovered_keys": dict(key_counts.most_common()),
    }


def parse_details_json_blob(raw_value: Any) -> tuple[Optional[dict[str, Any]], bool, Optional[str]]:
    """Safely decode a `details_json` string/dict into `(dict_or_none, ok, error_msg)`."""
    if raw_value is None or (isinstance(raw_value, str) and not raw_value.strip()):
        return None, False, "empty_details_json"
    if isinstance(raw_value, dict):
        return raw_value, True, None
    try:
        parsed = json.loads(str(raw_value))
    except Exception as exc:
        return None, False, f"malformed_json:{exc.__class__.__name__}"
    if not isinstance(parsed, dict):
        return None, False, f"unexpected_json_type:{type(parsed).__name__}"
    return parsed, True, None


def flatten_tender_details_row(row: dict[str, Any]) -> dict[str, Any]:
    """Flatten a `tender_details` row while preserving `details_json_raw` and unknown keys."""
    raw_blob = row.get("details_json")
    parsed, json_ok, json_error = parse_details_json_blob(raw_blob)
    payload = parsed or {}

    emd_raw = payload.get("EMD *") if payload.get("EMD *") is not None else payload.get("EMD")
    fee_raw = (
        payload.get("Tender Fee *")
        if payload.get("Tender Fee *") is not None
        else payload.get("Tender Fee")
    )
    emd_amount, emd_currency, emd_err = parse_currency_value(emd_raw)
    fee_amount, fee_currency, fee_err = parse_currency_value(fee_raw)
    pub_date, pub_err = parse_procurement_date(payload.get("ePublished Date"))
    start_date, start_err = parse_procurement_date(payload.get("Bid Submission Start Date"))
    end_date, end_err = parse_procurement_date(payload.get("Bid Submission End Date"))
    open_date, open_err = parse_procurement_date(payload.get("Bid Opening Date"))
    scraped_at_iso, scraped_err = parse_procurement_date(row.get("scraped_at"))

    extra_keys = {k: v for k, v in payload.items() if k not in TENDER_DETAILS_KNOWN_KEYS}
    parse_errors = [
        err
        for err in (json_error, emd_err, fee_err, pub_err, start_err, end_err, open_err, scraped_err)
        if err
    ]

    return {
        "internal_id": clean_whitespace(row.get("internal_id")),
        "tender_id": clean_whitespace(row.get("tender_id")),
        "scraped_at_raw": row.get("scraped_at"),
        "scraped_at_iso": scraped_at_iso,
        "details_json_raw": raw_blob,
        "json_parse_ok": json_ok,
        "tender_type": clean_html_artifacts(payload.get("Tender Type")),
        "tender_category": clean_html_artifacts(payload.get("Tender Category")),
        "product_category": clean_html_artifacts(payload.get("Product Category")),
        "product_sub_category": clean_html_artifacts(payload.get("Product Sub-Category")),
        "tender_title": clean_html_artifacts(payload.get("Tender Title")),
        "tender_reference_number": clean_whitespace(payload.get("Tender Reference Number")),
        "work_description": clean_html_artifacts(payload.get("Work Description")),
        "organisation_name": normalize_organisation_name(payload.get("Organisation Name")),
        "organisation_type": clean_html_artifacts(payload.get("Organisation Type")),
        "authority_name": clean_html_artifacts(payload.get("Name")),
        "authority_address": normalize_address(payload.get("Address")),
        "location": clean_html_artifacts(payload.get("Location")),
        "tender_document_url": clean_whitespace(payload.get("Tender Document")),
        "emd_raw": clean_whitespace(emd_raw),
        "emd_amount": emd_amount,
        "emd_currency": emd_currency,
        "tender_fee_raw": clean_whitespace(fee_raw),
        "tender_fee_amount": fee_amount,
        "tender_fee_currency": fee_currency,
        "e_published_date_iso": pub_date,
        "bid_submission_start_iso": start_date,
        "bid_submission_end_iso": end_date,
        "bid_opening_date_iso": open_date,
        "extra_details_json": json.dumps(extra_keys, ensure_ascii=False) if extra_keys else None,
        "parse_errors": json.dumps(parse_errors, ensure_ascii=False) if parse_errors else None,
    }


def flatten_aoc_details_row(row: dict[str, Any]) -> dict[str, Any]:
    """Flatten an `aoc_details` row while preserving `details_json_raw` and unknown keys."""
    raw_blob = row.get("details_json")
    parsed, json_ok, json_error = parse_details_json_blob(raw_blob)
    payload = parsed or {}

    contract_val, contract_curr, contract_err = parse_currency_value(payload.get("Contract Value"))
    bids_received, bids_err = parse_int_value(payload.get("Number of bids received"))
    contract_date, cdate_err = parse_procurement_date(payload.get("Contract Date"))
    published_date, pdate_err = parse_procurement_date(payload.get("Published Date"))
    award_pub_date, apub_err = parse_procurement_date(payload.get("Award Published Date"))
    scraped_at_iso, scraped_err = parse_procurement_date(row.get("scraped_at"))

    bidder_raw = clean_html_artifacts(payload.get("Name of the selected bidder(s)"))
    bidder_clean, bidder_match_key = normalize_company_name(bidder_raw)
    bidder_addr = normalize_address(payload.get("Address of the selected bidder(s)"))

    extra_keys = {k: v for k, v in payload.items() if k not in AOC_DETAILS_KNOWN_KEYS}
    parse_errors = [
        err
        for err in (
            json_error,
            contract_err,
            bids_err,
            cdate_err,
            pdate_err,
            apub_err,
            scraped_err,
        )
        if err
    ]

    return {
        "internal_id": clean_whitespace(row.get("internal_id")),
        "tender_id": clean_whitespace(row.get("tender_id")),
        "scraped_at_raw": row.get("scraped_at"),
        "scraped_at_iso": scraped_at_iso,
        "details_json_raw": raw_blob,
        "json_parse_ok": json_ok,
        "tender_type": clean_html_artifacts(payload.get("Tender Type")),
        "tender_ref_no": clean_whitespace(payload.get("Tender Ref. No.")),
        "organisation_name": normalize_organisation_name(payload.get("Organisation Name")),
        "tender_description": clean_html_artifacts(payload.get("Tender Description")),
        "tender_document_url": clean_whitespace(payload.get("Tender Document")),
        "contract_date_iso": contract_date,
        "published_date_iso": published_date,
        "award_published_date_iso": award_pub_date,
        "contract_value_raw": clean_whitespace(payload.get("Contract Value")),
        "contract_value_amount": contract_val,
        "contract_value_currency": contract_curr,
        "number_of_bids_received": bids_received,
        "selected_bidder_name_raw": payload.get("Name of the selected bidder(s)"),
        "selected_bidder_name_clean": bidder_clean,
        "selected_bidder_match_key": bidder_match_key,
        "selected_bidder_address": bidder_addr,
        "completion_period_raw": clean_whitespace(
            payload.get("Date of Completion/Completion Period in Days")
        ),
        "extra_details_json": json.dumps(extra_keys, ensure_ascii=False) if extra_keys else None,
        "parse_errors": json.dumps(parse_errors, ensure_ascii=False) if parse_errors else None,
    }
