# Owner: Vishal | Module: Bidder Data Pipeline
"""Unit tests for Stage 3.3 normalizers, details_parser, validators, and batch cleaning (synthetic fixtures)."""

import json
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from app.modules.bidder.pipeline.cleaning import (
    CleaningPipelineConfig,
    clean_aoc_listing_dataframe,
    clean_company_dataframe,
    clean_tenders_listing_dataframe,
    run_cleaning_pipeline,
)
from app.modules.bidder.pipeline.config import REGISTERED_COMPANIES_COLUMNS
from app.modules.bidder.pipeline.details_parser import (
    discover_details_keys,
    flatten_aoc_details_row,
    flatten_tender_details_row,
)
from app.modules.bidder.pipeline.normalizers import (
    clean_html_artifacts,
    normalize_cin,
    normalize_company_name,
    normalize_state_name,
    parse_currency_value,
    parse_procurement_date,
    validate_email,
)
from app.modules.bidder.pipeline.validators import (
    validate_aoc_details_batch,
    validate_company_batch,
)


def test_normalizers_currency_dates_html_cin_email_state() -> None:
    assert clean_html_artifacts("Office &ampamp#x0d\nFloor 3") == "Office Floor 3"
    assert parse_currency_value("₹ 20441") == (20441.0, "INR", None)
    assert parse_currency_value("1874075") == (1874075.0, None, None)
    assert parse_currency_value("1e17") == (1e17, None, None)
    assert parse_currency_value("") == (None, None, None)
    assert parse_currency_value("not-a-number")[2] is not None

    assert parse_procurement_date("11-Jun-2026 11:59 AM")[0] == "2026-06-11T11:59:00"
    assert parse_procurement_date("16-07-1998")[0] == "1998-07-16T00:00:00"
    assert parse_procurement_date("2026-06-18 11:05:10.031221+02")[0] == "2026-06-18T11:05:10.031221+02:00"
    assert parse_procurement_date("bad-date")[1] is not None

    assert normalize_cin(" f01450 ") == ("F01450", True)
    assert normalize_cin("BAD") == ("BAD", False)
    assert validate_email("  TEST@Example.COM ") == ("test@example.com", True)
    assert validate_email("invalid-email") == ("invalid-email", False)
    assert normalize_state_name("ORISSA") == "Odisha"
    assert normalize_company_name("M/s Acme\xa0Infra Pvt. Ltd.") == (
        "M/s Acme Infra Pvt. Ltd.",
        "ACME INFRA PRIVATE LIMITED",
    )


def test_details_json_flattening_and_malformed_json_handling() -> None:
    td_row = {
        "internal_id": "SYN-TD-1",
        "tender_id": "SYN-T-1",
        "scraped_at": "2026-06-16 03:12:18.054842+02:00",
        "details_json": json.dumps(
            {
                "EMD": "₹ 20441",
                "Tender Fee": "₹ 0",
                "Tender Type": "Open/Advertised",
                "Work Description": "Road survey &ampamp#x0d\nPhase 1",
                "Custom Extra Key": "keep-me",
            }
        ),
    }
    flat_td = flatten_tender_details_row(td_row)
    assert flat_td["json_parse_ok"] is True
    assert flat_td["emd_amount"] == 20441.0
    assert flat_td["emd_currency"] == "INR"
    assert flat_td["work_description"] == "Road survey Phase 1"
    assert json.loads(flat_td["extra_details_json"]) == {"Custom Extra Key": "keep-me"}

    # Full-dataset variant: 3.13M records use "EMD *" and "Tender Fee *"
    star_td = flatten_tender_details_row(
        {
            "internal_id": "SYN-TD-STAR",
            "tender_id": "SYN-T-STAR",
            "details_json": json.dumps({"EMD *": "₹ 5000", "Tender Fee *": "₹ 500"}),
        }
    )
    assert star_td["emd_amount"] == 5000.0
    assert star_td["tender_fee_amount"] == 500.0

    bad_aoc = {
        "internal_id": "SYN-AOC-BAD",
        "tender_id": "SYN-T-2",
        "scraped_at": "2026-06-18 11:05:10+02",
        "details_json": "{broken-json",
    }
    flat_bad = flatten_aoc_details_row(bad_aoc)
    assert flat_bad["json_parse_ok"] is False
    assert flat_bad["details_json_raw"] == "{broken-json"
    assert "malformed_json" in flat_bad["parse_errors"]

    disc = discover_details_keys([td_row["details_json"], bad_aoc["details_json"], None])
    assert disc["parsed_records"] == 1
    assert disc["malformed_records"] == 1
    assert disc["empty_records"] == 1


def test_company_and_aoc_validation_quarantines_without_dropping() -> None:
    raw_companies = pd.DataFrame(
        [
            {
                **{c: "" for c in REGISTERED_COMPANIES_COLUMNS},
                "CORPORATE_IDENTIFICATION_NUMBER": "F01450",
                "COMPANY_NAME": "Alpha Synthetic   ",
                "REGISTERED_STATE": "Orissa",
                "AUTHORIZED_CAP": "1000.0",
                "PAIDUP_CAPITAL": "500.0",
                "REGISTRAR_OF_COMPANIES": "ROC\xa0DELHI",
                "EMAIL_ADDR": "contact@alpha.example",
            },
            {
                **{c: "" for c in REGISTERED_COMPANIES_COLUMNS},
                "CORPORATE_IDENTIFICATION_NUMBER": "F01450",
                "COMPANY_NAME": "Alpha Duplicate",
                "REGISTERED_STATE": "Delhi",
                "AUTHORIZED_CAP": "-5.0",
                "PAIDUP_CAPITAL": "0.0",
                "EMAIL_ADDR": "not-an-email",
            },
        ]
    )
    cleaned = clean_company_dataframe(raw_companies)
    all_df, quarantined_df, stats = validate_company_batch(cleaned)

    assert len(all_df) == 2
    assert stats["clean_rows"] == 1
    assert stats["quarantined_rows"] == 1
    assert "duplicate_cin" in quarantined_df.iloc[0]["validation_flags"]
    assert "negative_authorized_cap" in quarantined_df.iloc[0]["validation_flags"]
    assert "invalid_email_format" in quarantined_df.iloc[0]["validation_flags"]

    aoc_bad = pd.DataFrame(
        [
            flatten_aoc_details_row(
                {
                    "internal_id": "SYN-1",
                    "tender_id": "SYN-T1",
                    "details_json": json.dumps(
                        {"Contract Value": "-100", "Number of bids received": "0"}
                    ),
                }
            )
        ]
    )
    _, aoc_q, aoc_stats = validate_aoc_details_batch(aoc_bad)
    assert aoc_stats["quarantined_rows"] == 1
    assert "negative_contract_value" in aoc_q.iloc[0]["validation_flags"]
    assert "non_positive_bids_received" in aoc_q.iloc[0]["validation_flags"]

    # Regression: a single error row in a batch must NOT taint valid rows with NaN parse_errors
    mixed_td = pd.DataFrame(
        [
            flatten_tender_details_row(
                {
                    "internal_id": "SYN-TD-OK",
                    "tender_id": "SYN-T-OK",
                    "details_json": json.dumps({"EMD *": "₹ 1000"}),
                }
            ),
            flatten_tender_details_row(
                {
                    "internal_id": "SYN-TD-ERR",
                    "tender_id": "SYN-T-ERR",
                    "details_json": json.dumps({"EMD *": "invalid-amount"}),
                }
            ),
        ]
    )
    from app.modules.bidder.pipeline.validators import validate_tender_details_batch

    _, td_q, td_stats = validate_tender_details_batch(mixed_td)
    assert td_stats["clean_rows"] == 1
    assert td_stats["quarantined_rows"] == 1
    assert list(td_q["internal_id"]) == ["SYN-TD-ERR"]


def test_cleaning_pipeline_checkpoint_resume_and_quarantine_files(tmp_path: Path) -> None:
    src_root = tmp_path / "extracted"
    clean_root = tmp_path / "clean"
    t_dir = src_root / "tenders_vps" / "tenders"
    t_dir.mkdir(parents=True)

    part1 = pd.DataFrame(
        [
            {
                "internal_id": "SYN-1",
                "tender_id": "T-1",
                "detail_url": "https://example.invalid/1",
                "status": "active",
                "organisation_name": "CPWD",
                "title": "Road Work",
                "reference_number": "REF-1",
                "portal_type": "org",
                "serial_number": "1",
                "e_published_date": "11-Jun-2026 11:59 AM",
                "bid_submission_closing_date": "18-Jun-2026 03:00 PM",
                "tender_opening_date": "18-Jun-2026 03:30 PM",
                "corrigendum_url": "",
                "scraped_at": "2026-06-16 02:41:39",
                "partition_id": 1,
            }
        ]
    )
    part2 = pd.DataFrame(
        [
            {
                **part1.iloc[0].to_dict(),
                "internal_id": "SYN-2",
                "tender_id": "T-2",
                "e_published_date": "20-Jun-2026 11:59 AM",
                "bid_submission_closing_date": "18-Jun-2026 03:00 PM",  # closing < publish
            }
        ]
    )
    pq.write_table(pa.Table.from_pandas(part1, preserve_index=False), t_dir / "part_000001.parquet")

    cfg = CleaningPipelineConfig(source_root=src_root, clean_root=clean_root, resume=True)
    first = run_cleaning_pipeline(cfg, datasets=("tenders",))
    assert first["tenders"]["parts_processed"] == 1
    assert first["tenders"]["clean_rows"] == 1

    pq.write_table(pa.Table.from_pandas(part2, preserve_index=False), t_dir / "part_000002.parquet")
    second = run_cleaning_pipeline(cfg, datasets=("tenders",))
    assert second["tenders"]["parts_processed"] == 2
    assert second["tenders"]["total_rows"] == 2
    assert second["tenders"]["quarantined_rows"] == 1
    assert (clean_root / "_quarantine" / "tenders" / "part_000002.parquet").exists()
