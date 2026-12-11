# Owner: Vishal | Module: Bidder Data Pipeline
"""Batch cleaning, normalization, quarantine, and validation reporting for Stage 3.3."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
import logging
from pathlib import Path
from typing import Any, Callable, Optional

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from app.modules.bidder.pipeline.config import PROCESSED_DATA_DIR
from app.modules.bidder.pipeline.details_parser import (
    discover_details_keys,
    flatten_aoc_details_row,
    flatten_tender_details_row,
)
from app.modules.bidder.pipeline.normalizers import (
    clean_html_artifacts,
    clean_whitespace,
    normalize_address,
    normalize_cin,
    normalize_column_name,
    normalize_company_name,
    normalize_organisation_name,
    normalize_state_name,
    parse_currency_value,
    parse_int_value,
    parse_procurement_date,
    validate_email,
)
from app.modules.bidder.pipeline.validators import (
    validate_aoc_details_batch,
    validate_aoc_listing_batch,
    validate_company_batch,
    validate_tender_details_batch,
    validate_tender_listing_batch,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CleaningPipelineConfig:
    """Configuration for batch cleaning and validation across extracted Parquet datasets."""

    source_root: Path = PROCESSED_DATA_DIR / "tenders_aoc"
    clean_root: Path = PROCESSED_DATA_DIR / "tenders_aoc_clean"
    resume: bool = True
    overwrite: bool = False


def clean_company_dataframe(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Standardize a batch of `registered_companies` rows while preserving all original fields."""
    df = raw_df.copy()
    renamed = {col: normalize_column_name(col) for col in df.columns}
    df = df.rename(columns=renamed)

    cins: list[Optional[str]] = []
    cin_valid: list[bool] = []
    names_clean: list[Optional[str]] = []
    names_key: list[Optional[str]] = []
    states: list[Optional[str]] = []
    reg_dates: list[Optional[str]] = []
    emails_clean: list[Optional[str]] = []
    emails_valid: list[bool] = []
    addresses: list[Optional[str]] = []
    auth_caps: list[Optional[float]] = []
    auth_errs: list[Optional[str]] = []
    paid_caps: list[Optional[float]] = []
    paid_errs: list[Optional[str]] = []

    for row in df.to_dict(orient="records"):
        cin, c_ok = normalize_cin(row.get("corporate_identification_number"))
        cins.append(cin)
        cin_valid.append(c_ok)

        cname, ckey = normalize_company_name(row.get("company_name"))
        names_clean.append(cname)
        names_key.append(ckey)

        states.append(normalize_state_name(row.get("registered_state")))
        rdate, _ = parse_procurement_date(row.get("date_of_registration"))
        reg_dates.append(rdate)

        em, e_ok = validate_email(row.get("email_addr"))
        emails_clean.append(em)
        emails_valid.append(e_ok)

        addresses.append(normalize_address(row.get("registered_office_address")))

        acap, _, aerr = parse_currency_value(row.get("authorized_cap"))
        auth_caps.append(acap)
        auth_errs.append(aerr)

        pcap, _, perr = parse_currency_value(row.get("paidup_capital"))
        paid_caps.append(pcap)
        paid_errs.append(perr)

    return pd.DataFrame(
        {
            "cin_raw": df.get("corporate_identification_number"),
            "cin_normalized": cins,
            "cin_format_valid": cin_valid,
            "company_name_raw": df.get("company_name"),
            "company_name_clean": names_clean,
            "company_name_match_key": names_key,
            "company_status": [clean_whitespace(v) for v in df.get("company_status", [])],
            "company_class": [clean_whitespace(v) for v in df.get("company_class", [])],
            "company_category": [clean_whitespace(v) for v in df.get("company_category", [])],
            "company_sub_category": [clean_whitespace(v) for v in df.get("company_sub_category", [])],
            "date_of_registration_raw": [clean_whitespace(v) for v in df.get("date_of_registration", [])],
            "date_of_registration_iso": reg_dates,
            "registered_state_raw": df.get("registered_state"),
            "registered_state_clean": states,
            "authorized_cap_raw": df.get("authorized_cap"),
            "authorized_cap_num": pd.Series(auth_caps, dtype="float64"),
            "authorized_cap_error": auth_errs,
            "paidup_capital_raw": df.get("paidup_capital"),
            "paidup_capital_num": pd.Series(paid_caps, dtype="float64"),
            "paidup_capital_error": paid_errs,
            "industrial_class": [clean_whitespace(v) for v in df.get("industrial_class", [])],
            "principal_business_activity": [
                clean_whitespace(v) for v in df.get("principal_business_activity_as_per_cin", [])
            ],
            "registered_office_address_raw": df.get("registered_office_address"),
            "registered_office_address_clean": addresses,
            "registrar_of_companies": [
                clean_whitespace(v) for v in df.get("registrar_of_companies", [])
            ],
            "email_raw": [clean_whitespace(v) for v in df.get("email_addr", [])],
            "email_clean": emails_clean,
            "email_valid": emails_valid,
            "latest_year_annual_return": [
                clean_whitespace(v) for v in df.get("latest_year_annual_return", [])
            ],
            "latest_year_financial_statement": [
                clean_whitespace(v) for v in df.get("latest_year_financial_statement", [])
            ],
        }
    )


def clean_tenders_listing_dataframe(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Standardize a batch of `tenders` rows."""
    records: list[dict[str, Any]] = []
    for row in raw_df.to_dict(orient="records"):
        pub_iso, pub_err = parse_procurement_date(row.get("e_published_date"))
        close_iso, close_err = parse_procurement_date(row.get("bid_submission_closing_date"))
        open_iso, open_err = parse_procurement_date(row.get("tender_opening_date"))
        scraped_iso, _ = parse_procurement_date(row.get("scraped_at"))
        part_id, _ = parse_int_value(row.get("partition_id"))
        status = clean_whitespace(row.get("status"))
        portal = clean_whitespace(row.get("portal_type"))

        records.append(
            {
                "internal_id": clean_whitespace(row.get("internal_id")),
                "tender_id": clean_whitespace(row.get("tender_id")),
                "reference_number": clean_whitespace(row.get("reference_number")),
                "title_raw": row.get("title"),
                "title_clean": clean_html_artifacts(row.get("title")),
                "organisation_name_raw": row.get("organisation_name"),
                "organisation_name_clean": normalize_organisation_name(row.get("organisation_name")),
                "status_clean": status.lower() if status else None,
                "portal_type_clean": portal.lower() if portal else None,
                "serial_number": clean_whitespace(row.get("serial_number")),
                "detail_url": clean_whitespace(row.get("detail_url")),
                "corrigendum_url": clean_whitespace(row.get("corrigendum_url")),
                "e_published_date_raw": row.get("e_published_date"),
                "e_published_date_iso": pub_iso,
                "e_published_date_error": pub_err,
                "bid_submission_closing_date_raw": row.get("bid_submission_closing_date"),
                "bid_submission_closing_date_iso": close_iso,
                "bid_submission_closing_date_error": close_err,
                "tender_opening_date_raw": row.get("tender_opening_date"),
                "tender_opening_date_iso": open_iso,
                "tender_opening_date_error": open_err,
                "scraped_at_iso": scraped_iso,
                "partition_id": part_id,
            }
        )
    return pd.DataFrame(records)


def clean_aoc_listing_dataframe(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Standardize a batch of `aoc_tenders` rows."""
    records: list[dict[str, Any]] = []
    for row in raw_df.to_dict(orient="records"):
        aoc_iso, aoc_err = parse_procurement_date(row.get("aoc_date"))
        close_iso, close_err = parse_procurement_date(row.get("closing_date"))
        yr_num, yr_err = parse_int_value(row.get("year"))
        part_id, _ = parse_int_value(row.get("partition_id"))
        portal = clean_whitespace(row.get("portal_type"))

        records.append(
            {
                "internal_id": clean_whitespace(row.get("internal_id")),
                "tender_id": clean_whitespace(row.get("tender_id")),
                "ref_no": clean_whitespace(row.get("ref_no")),
                "title_raw": row.get("title"),
                "title_clean": clean_html_artifacts(row.get("title")),
                "org_name_raw": row.get("org_name"),
                "org_name_clean": normalize_organisation_name(row.get("org_name")),
                "portal_type_clean": portal.lower() if portal else None,
                "year_num": yr_num,
                "year_error": yr_err,
                "sl_no": clean_whitespace(row.get("sl_no")),
                "aoc_date_raw": row.get("aoc_date"),
                "aoc_date_iso": aoc_iso,
                "aoc_date_error": aoc_err,
                "closing_date_raw": row.get("closing_date"),
                "closing_date_iso": close_iso,
                "closing_date_error": close_err,
                "detail_url": clean_whitespace(row.get("detail_url")),
                "partition_id": part_id,
            }
        )
    return pd.DataFrame(records)


def clean_tender_details_dataframe(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Flatten & normalize a batch of `tender_details` rows."""
    return pd.DataFrame([flatten_tender_details_row(r) for r in raw_df.to_dict(orient="records")])


def clean_aoc_details_dataframe(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Flatten & normalize a batch of `aoc_details` rows."""
    return pd.DataFrame([flatten_aoc_details_row(r) for r in raw_df.to_dict(orient="records")])


def _write_df_parquet(df: pd.DataFrame, target_path: Path) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(".parquet.tmp")
    table = pa.Table.from_pandas(df, preserve_index=False)
    pq.write_table(table, tmp_path, compression="snappy")
    tmp_path.replace(target_path)


def _save_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def clean_parquet_dataset(
    source_dir: Path,
    clean_dir: Path,
    quarantine_dir: Path,
    cleaner_fn: Callable[[pd.DataFrame], pd.DataFrame],
    validator_fn: Callable[[pd.DataFrame, set[str]], tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]],
    dataset_name: str,
    resume: bool = True,
    overwrite: bool = False,
    track_details_keys: bool = False,
) -> dict[str, Any]:
    """Process a directory of raw/extracted Parquet parts batch-by-batch with quarantine & reporting."""
    if not source_dir.exists():
        return {"dataset": dataset_name, "status": "missing_source", "source_dir": str(source_dir)}

    part_files = sorted(source_dir.glob("part_*.parquet"))
    if not part_files:
        return {"dataset": dataset_name, "status": "no_parquet_parts", "source_dir": str(source_dir)}

    clean_dir.mkdir(parents=True, exist_ok=True)
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = clean_dir / "_checkpoint.json"
    report_path = clean_dir / "_validation_report.json"

    if overwrite or not resume:
        for d in (clean_dir, quarantine_dir):
            for pf in d.glob("part_*.parquet"):
                pf.unlink(missing_ok=True)
        for stale in (checkpoint_path, report_path):
            stale.unlink(missing_ok=True)

    prior: dict[str, Any] = {}
    if resume and not overwrite and checkpoint_path.exists():
        prior = json.loads(checkpoint_path.read_text(encoding="utf-8"))

    completed_parts = set(prior.get("completed_parts", []))
    total_rows = int(prior.get("total_rows", 0))
    clean_rows = int(prior.get("clean_rows", 0))
    quarantined_rows = int(prior.get("quarantined_rows", 0))
    flag_counter: Counter[str] = Counter(prior.get("flag_counts", {}))
    details_key_counter: Counter[str] = Counter(prior.get("discovered_details_keys", {}))
    seen_ids: set[str] = set()

    for part_file in part_files:
        if part_file.name in completed_parts:
            continue

        raw_df = pq.read_table(part_file).to_pandas()
        if track_details_keys and "details_json" in raw_df.columns:
            discovered = discover_details_keys(raw_df["details_json"].tolist())
            details_key_counter.update(discovered["discovered_keys"])

        cleaned_df = cleaner_fn(raw_df)
        validated_df, quarantined_df, batch_stats = validator_fn(cleaned_df, seen_ids)

        _write_df_parquet(validated_df, clean_dir / part_file.name)
        if not quarantined_df.empty:
            _write_df_parquet(quarantined_df, quarantine_dir / part_file.name)

        total_rows += batch_stats["rows_checked"]
        clean_rows += batch_stats["clean_rows"]
        quarantined_rows += batch_stats["quarantined_rows"]
        flag_counter.update(batch_stats["flag_counts"])
        completed_parts.add(part_file.name)

        _save_json(
            checkpoint_path,
            {
                "dataset": dataset_name,
                "completed_parts": sorted(completed_parts),
                "total_rows": total_rows,
                "clean_rows": clean_rows,
                "quarantined_rows": quarantined_rows,
                "flag_counts": dict(flag_counter),
                "discovered_details_keys": dict(details_key_counter),
            },
        )

    report = {
        "dataset": dataset_name,
        "status": "completed",
        "source_dir": str(source_dir),
        "clean_dir": str(clean_dir),
        "quarantine_dir": str(quarantine_dir),
        "parts_processed": len(completed_parts),
        "total_rows": total_rows,
        "clean_rows": clean_rows,
        "quarantined_rows": quarantined_rows,
        "flag_counts": dict(flag_counter),
        "discovered_details_keys": dict(details_key_counter.most_common()) if track_details_keys else {},
    }
    _save_json(report_path, report)
    logger.info(
        "Cleaned %s: total=%d clean=%d quarantined=%d",
        dataset_name,
        total_rows,
        clean_rows,
        quarantined_rows,
    )
    return report


def run_cleaning_pipeline(
    cfg: CleaningPipelineConfig,
    datasets: Optional[tuple[str, ...]] = None,
) -> dict[str, Any]:
    """Run batch cleaning & validation for available extracted datasets."""
    specs: dict[str, tuple[Path, Callable, Callable, bool]] = {
        "registered_companies": (
            cfg.source_root / "registered_companies",
            clean_company_dataframe,
            validate_company_batch,
            False,
        ),
        "aoc_tenders": (
            cfg.source_root / "aoc_tenders" / "aoc_tenders",
            clean_aoc_listing_dataframe,
            validate_aoc_listing_batch,
            False,
        ),
        "aoc_details": (
            cfg.source_root / "aoc_tenders" / "aoc_details",
            clean_aoc_details_dataframe,
            validate_aoc_details_batch,
            True,
        ),
        "tenders": (
            cfg.source_root / "tenders_vps" / "tenders",
            clean_tenders_listing_dataframe,
            validate_tender_listing_batch,
            False,
        ),
        "tender_details": (
            cfg.source_root / "tenders_vps" / "tender_details",
            clean_tender_details_dataframe,
            validate_tender_details_batch,
            True,
        ),
    }

    target_names = list(datasets) if datasets else list(specs.keys())
    reports: dict[str, Any] = {}
    for name in target_names:
        if name not in specs:
            raise ValueError(f"Unknown dataset '{name}'. Expected one of {list(specs.keys())}")
        src_dir, cleaner_fn, validator_fn, track_keys = specs[name]
        reports[name] = clean_parquet_dataset(
            source_dir=src_dir,
            clean_dir=cfg.clean_root / name,
            quarantine_dir=cfg.clean_root / "_quarantine" / name,
            cleaner_fn=cleaner_fn,
            validator_fn=validator_fn,
            dataset_name=name,
            resume=cfg.resume,
            overwrite=cfg.overwrite,
            track_details_keys=track_keys,
        )

    summary_path = cfg.clean_root / "_cleaning_summary.json"
    merged_reports: dict[str, Any] = {}
    if summary_path.exists():
        try:
            merged_reports = json.loads(summary_path.read_text(encoding="utf-8"))
        except Exception:
            merged_reports = {}
    merged_reports.update(reports)
    _save_json(summary_path, merged_reports)
    return merged_reports


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Clean and validate extracted TenderGuard Parquet datasets.")
    parser.add_argument("--datasets", nargs="*", default=None, help="Subset of datasets to clean.")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--no-resume", action="store_true")
    return parser.parse_args()


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    args = parse_args()
    cfg = CleaningPipelineConfig(resume=not args.no_resume, overwrite=args.overwrite)
    summary = run_cleaning_pipeline(cfg, tuple(args.datasets) if args.datasets else None)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
