# Owner: Vishal | Module: Bidder Data Pipeline
"""Streaming inspector for Hugging Face procurement datasets (`fireboy21/tenders_aoc`)."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date, datetime
from decimal import Decimal
import json
import logging
from pathlib import Path
from typing import Any, Iterable, Mapping

from datasets import (
    get_dataset_config_names,
    get_dataset_split_names,
    load_dataset,
    load_dataset_builder,
)
from huggingface_hub import HfApi, HfFileSystem

from app.modules.bidder.pipeline.config import DatasetInspectionConfig

logger = logging.getLogger(__name__)


def json_safe_value(value: Any) -> Any:
    """Convert non-JSON-native Python objects into JSON-serializable representations without mutating structure."""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, dict):
        return {str(k): json_safe_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe_value(v) for v in value]
    return value


def _is_missing(value: Any) -> bool:
    """Treat None and empty/whitespace strings as missing values for profiling."""
    if value is None:
        return True
    if isinstance(value, str) and value.strip() == "":
        return True
    return False


def profile_nested_details_json(records: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Profile keys inside `details_json` blobs when present in sampled records."""
    parsed_count = 0
    parse_errors = 0
    key_counts: Counter[str] = Counter()
    key_missing_counts: Counter[str] = Counter()
    all_keys: list[str] = []
    seen_keys: set[str] = set()

    parsed_blobs: list[dict[str, Any]] = []
    for rec in records:
        raw_blob = rec.get("details_json")
        if _is_missing(raw_blob):
            continue
        try:
            obj = json.loads(raw_blob) if isinstance(raw_blob, str) else raw_blob
            if isinstance(obj, dict):
                parsed_count += 1
                parsed_blobs.append(obj)
                for k in obj.keys():
                    if k not in seen_keys:
                        seen_keys.add(k)
                        all_keys.append(k)
        except Exception:
            parse_errors += 1

    if not parsed_count:
        return {}

    for blob in parsed_blobs:
        for k in all_keys:
            if _is_missing(blob.get(k)):
                key_missing_counts[k] += 1
            else:
                key_counts[k] += 1

    return {
        "parsed_blob_count": parsed_count,
        "parse_error_count": parse_errors,
        "keys": {
            k: {
                "non_null_count": key_counts[k],
                "missing_count": key_missing_counts[k],
                "missing_pct": round((key_missing_counts[k] / parsed_count) * 100.0, 2),
            }
            for k in all_keys
        },
    }


def profile_streamed_records(
    records: Iterable[Mapping[str, Any]],
    sample_limit: int,
    preview_limit: int = 2,
) -> dict[str, Any]:
    """Compute column presence, null rates, observed Python types, and sample previews from streamed records."""
    if sample_limit <= 0:
        raise ValueError("sample_limit must be positive")

    sampled_records: list[dict[str, Any]] = []
    observed_columns: list[str] = []
    seen_columns: set[str] = set()
    missing_counts: Counter[str] = Counter()
    non_null_counts: Counter[str] = Counter()
    observed_types: dict[str, set[str]] = defaultdict(set)
    distinct_samples: dict[str, set[str]] = defaultdict(set)

    for idx, raw_record in enumerate(records):
        if idx >= sample_limit:
            break
        record = dict(raw_record)
        sampled_records.append(record)
        for key in record.keys():
            if key not in seen_columns:
                seen_columns.add(key)
                observed_columns.append(key)

    total_sampled = len(sampled_records)
    for record in sampled_records:
        for col in observed_columns:
            val = record.get(col)
            if _is_missing(val):
                missing_counts[col] += 1
            else:
                non_null_counts[col] += 1
                observed_types[col].add(type(val).__name__)
                if len(distinct_samples[col]) < 1000:
                    distinct_samples[col].add(json.dumps(json_safe_value(val), sort_keys=True, default=str))

    column_profiles: dict[str, dict[str, Any]] = {}
    for col in observed_columns:
        miss = missing_counts[col]
        column_profiles[col] = {
            "non_null_count": non_null_counts[col],
            "missing_count": miss,
            "missing_pct": round((miss / total_sampled) * 100.0, 2) if total_sampled else 0.0,
            "observed_python_types": sorted(observed_types[col]),
            "distinct_in_sample": len(distinct_samples[col]),
        }

    nested_profile = profile_nested_details_json(sampled_records) if "details_json" in seen_columns else {}
    previews = [json_safe_value(rec) for rec in sampled_records[:preview_limit]]
    return {
        "records_sampled": total_sampled,
        "observed_columns": observed_columns,
        "column_profiles": column_profiles,
        "details_json_profile": nested_profile,
        "sample_previews": previews,
        "sampled_records": sampled_records,
    }


def write_raw_jsonl(records: Iterable[Mapping[str, Any]], output_path: Path) -> int:
    """Persist raw streamed records untouched as UTF-8 JSONL."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with output_path.open("w", encoding="utf-8") as fh:
        for record in records:
            fh.write(json.dumps(json_safe_value(dict(record)), ensure_ascii=False) + "\n")
            count += 1
    return count


def detect_cross_config_column_overlap(config_summaries: Mapping[str, Mapping[str, Any]]) -> dict[str, list[str]]:
    """Map column names that appear in 2 or more dataset configurations."""
    col_to_configs: dict[str, list[str]] = defaultdict(list)
    for cfg_name, summary in config_summaries.items():
        for col in summary.get("observed_columns", []):
            col_to_configs[col].append(cfg_name)
    return {
        col: cfgs
        for col, cfgs in sorted(col_to_configs.items())
        if len(cfgs) >= 2
    }


def fetch_hub_file_inventory(dataset_id: str) -> list[dict[str, Any]]:
    """List files and sizes hosted in the Hugging Face dataset repository."""
    api = HfApi()
    info = api.dataset_info(dataset_id, files_metadata=True)
    return [
        {"filename": s.rfilename, "size_bytes": s.size}
        for s in (info.siblings or [])
    ]


def stream_hub_csv_rows(dataset_id: str, filename: str, sample_limit: int) -> Iterable[dict[str, Any]]:
    """Stream rows from a CSV file hosted on Hugging Face Hub without downloading the full file."""
    fs = HfFileSystem()
    hub_path = f"datasets/{dataset_id}/{filename}"
    with fs.open(hub_path, "r", encoding="utf-8", errors="replace") as fh:
        reader = csv.DictReader(fh)
        for idx, row in enumerate(reader):
            if idx >= sample_limit:
                break
            yield dict(row)


def inspect_single_config(
    dataset_id: str,
    config_name: str,
    sample_size: int,
    raw_output_dir: Path,
    preview_records: int = 2,
    fallback_csv_filename: str | None = None,
) -> dict[str, Any]:
    """Inspect metadata and stream a bounded raw sample for one Hugging Face dataset config."""
    logger.info("Inspecting %s [%s] (sample_size=%d)", dataset_id, config_name, sample_size)
    result: dict[str, Any] = {
        "config": config_name,
        "status": "ok",
        "source_mode": "datasets_streaming",
        "splits": [],
        "builder_info": {},
        "declared_features": {},
    }

    try:
        splits = get_dataset_split_names(dataset_id, config_name)
        result["splits"] = list(splits)
    except Exception as exc:
        logger.info("Split listing unavailable via datasets for %s [%s]: %s", dataset_id, config_name, exc)

    try:
        builder = load_dataset_builder(dataset_id, config_name)
        info = builder.info
        split_meta: dict[str, Any] = {}
        if info.splits:
            for split_name, split_info in info.splits.items():
                split_meta[split_name] = {
                    "num_examples": split_info.num_examples,
                    "num_bytes": split_info.num_bytes,
                }
        result["builder_info"] = {
            "description": (info.description or "").strip(),
            "dataset_size": info.dataset_size,
            "download_size": info.download_size,
            "splits": split_meta,
        }
        if info.features:
            result["declared_features"] = {
                name: str(feat) for name, feat in info.features.items()
            }
    except Exception as exc:
        logger.info("Builder metadata unavailable via datasets for %s [%s]: %s", dataset_id, config_name, exc)

    target_split = result["splits"][0] if result["splits"] else "train"
    try:
        stream_ds = load_dataset(
            dataset_id,
            name=config_name,
            split=target_split,
            streaming=True,
        )
        profile = profile_streamed_records(
            stream_ds,
            sample_limit=sample_size,
            preview_limit=preview_records,
        )
        result["inspected_split"] = target_split
    except Exception as datasets_exc:
        if not fallback_csv_filename:
            logger.exception("Failed streaming %s [%s]: %s", dataset_id, config_name, datasets_exc)
            result["status"] = "error"
            result["error"] = f"{datasets_exc.__class__.__name__}: {datasets_exc}"
            return result

        logger.warning(
            "datasets.load_dataset failed for %s [%s] (%s); falling back to Hub CSV stream '%s'.",
            dataset_id,
            config_name,
            datasets_exc,
            fallback_csv_filename,
        )
        try:
            profile = profile_streamed_records(
                stream_hub_csv_rows(dataset_id, fallback_csv_filename, sample_size),
                sample_limit=sample_size,
                preview_limit=preview_records,
            )
            result["source_mode"] = "hub_csv_fallback"
            result["source_file"] = fallback_csv_filename
            result["datasets_stream_error"] = f"{datasets_exc.__class__.__name__}: {datasets_exc}"
        except Exception as csv_exc:
            logger.exception("Fallback CSV streaming failed for %s [%s]: %s", dataset_id, config_name, csv_exc)
            result["status"] = "error"
            result["error"] = f"{csv_exc.__class__.__name__}: {csv_exc}"
            result["datasets_stream_error"] = f"{datasets_exc.__class__.__name__}: {datasets_exc}"
            return result

    sampled_records = profile.pop("sampled_records")
    raw_path = raw_output_dir / f"{config_name}_sample.jsonl"
    written = write_raw_jsonl(sampled_records, raw_path)
    result.update(profile)
    result["raw_sample_path"] = str(raw_path)
    result["raw_records_written"] = written
    return result


def inspect_dataset(cfg: DatasetInspectionConfig) -> dict[str, Any]:
    """Inspect Hub file inventory and stream-profile all requested dataset configs."""
    hub_files: list[dict[str, Any]] = []
    hub_inventory_error: str | None = None
    try:
        hub_files = fetch_hub_file_inventory(cfg.dataset_id)
    except Exception as exc:
        hub_inventory_error = f"{exc.__class__.__name__}: {exc}"
        logger.warning("Failed fetching Hub file inventory for %s: %s", cfg.dataset_id, exc)

    available_configs: list[str] = []
    config_discovery_error: str | None = None
    try:
        available_configs = list(get_dataset_config_names(cfg.dataset_id))
    except Exception as exc:
        config_discovery_error = f"{exc.__class__.__name__}: {exc}"
        logger.warning("Failed listing config names via datasets for %s: %s", cfg.dataset_id, exc)

    target_configs = list(cfg.configs)
    if cfg.include_registered_companies and "registered_companies" in cfg.hub_csv_fallbacks:
        if "registered_companies" not in target_configs:
            target_configs.append("registered_companies")

    config_summaries: dict[str, dict[str, Any]] = {}
    for config_name in target_configs:
        config_summaries[config_name] = inspect_single_config(
            dataset_id=cfg.dataset_id,
            config_name=config_name,
            sample_size=cfg.sample_size,
            raw_output_dir=cfg.raw_output_dir,
            preview_records=cfg.preview_records,
            fallback_csv_filename=cfg.hub_csv_fallbacks.get(config_name),
        )

    report = {
        "dataset_id": cfg.dataset_id,
        "sample_size_per_config": cfg.sample_size,
        "hub_files": hub_files,
        "hub_inventory_error": hub_inventory_error,
        "available_configs": available_configs,
        "config_discovery_error": config_discovery_error,
        "requested_configs": target_configs,
        "configs": config_summaries,
        "shared_columns_across_configs": detect_cross_config_column_overlap(config_summaries),
    }

    cfg.report_output_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.report_output_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    logger.info("Saved dataset inspection report to %s", cfg.report_output_path)
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Stream-inspect Hugging Face fireboy21/tenders_aoc dataset configurations."
    )
    parser.add_argument("--dataset-id", default=DatasetInspectionConfig.dataset_id)
    parser.add_argument(
        "--configs",
        nargs="+",
        default=list(DatasetInspectionConfig.configs),
        help="Dataset configurations to inspect.",
    )
    parser.add_argument("--sample-size", type=int, default=200)
    parser.add_argument("--preview-records", type=int, default=2)
    parser.add_argument(
        "--skip-registered-companies",
        action="store_true",
        help="Skip streaming registered_companies.csv sample.",
    )
    return parser.parse_args()


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    args = parse_args()
    base_cfg = DatasetInspectionConfig()
    cfg = DatasetInspectionConfig(
        dataset_id=args.dataset_id,
        configs=tuple(args.configs),
        sample_size=args.sample_size,
        raw_output_dir=base_cfg.raw_output_dir,
        report_output_path=base_cfg.report_output_path,
        preview_records=args.preview_records,
        include_registered_companies=not args.skip_registered_companies,
    )
    report = inspect_dataset(cfg)
    for name, summary in report["configs"].items():
        print(
            f"[{summary['status'].upper()} | {summary.get('source_mode')}] {name}: "
            f"sampled={summary.get('records_sampled', 0)}, "
            f"cols={len(summary.get('observed_columns', []))}"
        )
    print(f"Shared columns: {list(report['shared_columns_across_configs'].keys())}")
    print(f"Report written to: {cfg.report_output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
