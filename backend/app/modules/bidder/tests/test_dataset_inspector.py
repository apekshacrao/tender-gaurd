# Owner: Vishal | Module: Bidder Data Pipeline
"""Unit tests for streaming dataset inspection utilities (uses synthetic fixtures only)."""

from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
from typing import Any

from app.modules.bidder.pipeline.config import DatasetInspectionConfig
from app.modules.bidder.pipeline.inspector import (
    detect_cross_config_column_overlap,
    inspect_dataset,
    profile_nested_details_json,
    profile_streamed_records,
    write_raw_jsonl,
)


def test_profile_streamed_records_handles_missing_and_limits() -> None:
    synthetic_rows = [
        {"tender_id": "SYN-1", "amount": Decimal("100.50"), "buyer": "Dept A"},
        {"tender_id": "SYN-2", "amount": None, "buyer": ""},
        {"tender_id": "SYN-3", "amount": Decimal("250.00"), "buyer": "Dept B"},
    ]
    profile = profile_streamed_records(synthetic_rows, sample_limit=2, preview_limit=1)

    assert profile["records_sampled"] == 2
    assert profile["observed_columns"] == ["tender_id", "amount", "buyer"]
    assert profile["column_profiles"]["amount"]["missing_count"] == 1
    assert profile["column_profiles"]["amount"]["missing_pct"] == 50.0
    assert profile["column_profiles"]["buyer"]["missing_count"] == 1
    assert len(profile["sample_previews"]) == 1
    assert profile["sample_previews"][0]["amount"] == "100.50"


def test_profile_nested_details_json_handles_missing_and_bad_json() -> None:
    synthetic_rows = [
        {"details_json": json.dumps({"Contract Value": "1000", "Selected": ""})},
        {"details_json": json.dumps({"Contract Value": "2000", "Selected": "Acme"})},
        {"details_json": "{not-valid-json"},
    ]
    nested = profile_nested_details_json(synthetic_rows)
    assert nested["parsed_blob_count"] == 2
    assert nested["parse_error_count"] == 1
    assert nested["keys"]["Contract Value"]["non_null_count"] == 2
    assert nested["keys"]["Selected"]["missing_count"] == 1


def test_write_raw_jsonl_preserves_fields(tmp_path: Path) -> None:
    out_file = tmp_path / "raw_sample.jsonl"
    ts = datetime(2026, 1, 15, 10, 30, tzinfo=timezone.utc)
    synthetic_rows = [
        {"id": "SYN-10", "published_at": ts, "meta": {"nested": True}},
    ]

    written = write_raw_jsonl(synthetic_rows, out_file)
    assert written == 1
    parsed = json.loads(out_file.read_text(encoding="utf-8").strip())
    assert parsed == {
        "id": "SYN-10",
        "published_at": "2026-01-15T10:30:00+00:00",
        "meta": {"nested": True},
    }


def test_detect_cross_config_column_overlap() -> None:
    summaries = {
        "tenders": {"observed_columns": ["tender_id", "title", "buyer_name"]},
        "aoc_tenders": {"observed_columns": ["tender_id", "award_value"]},
        "aoc_details": {"observed_columns": ["aoc_id", "tender_id", "bidder_name"]},
    }
    overlap = detect_cross_config_column_overlap(summaries)
    assert overlap == {"tender_id": ["tenders", "aoc_tenders", "aoc_details"]}


def test_inspect_dataset_fallback_and_error_capture(monkeypatch: Any, tmp_path: Path) -> None:
    import app.modules.bidder.pipeline.inspector as insp_mod

    monkeypatch.setattr(
        insp_mod,
        "fetch_hub_file_inventory",
        lambda _id: [{"filename": "top_10_tenders_vps__tenders.csv", "size_bytes": 123}],
    )
    monkeypatch.setattr(insp_mod, "get_dataset_config_names", lambda _id: ["tenders", "broken_cfg"])
    monkeypatch.setattr(insp_mod, "get_dataset_split_names", lambda _id, _cfg: ["train"])

    class FakeInfo:
        description = "Synthetic fixture info"
        dataset_size = 1024
        download_size = 512
        splits = None
        features = None

    class FakeBuilder:
        info = FakeInfo()

    monkeypatch.setattr(insp_mod, "load_dataset_builder", lambda _id, _cfg: FakeBuilder())

    def fake_load_dataset(_id: str, name: str, split: str, streaming: bool) -> list[dict[str, Any]]:
        assert streaming is True
        if name == "fallback_cfg":
            raise FileNotFoundError("No parquet files")
        if name == "broken_cfg":
            raise RuntimeError("Simulated stream error")
        return [{"tender_id": "SYN-99", "status": "awarded"}]

    monkeypatch.setattr(insp_mod, "load_dataset", fake_load_dataset)
    monkeypatch.setattr(
        insp_mod,
        "stream_hub_csv_rows",
        lambda _id, _fn, _limit: iter([{"internal_id": "SYN-F1", "tender_id": "SYN-T1"}]),
    )

    cfg = DatasetInspectionConfig(
        dataset_id="synthetic/mock",
        configs=("tenders", "fallback_cfg", "broken_cfg"),
        sample_size=10,
        raw_output_dir=tmp_path / "raw",
        report_output_path=tmp_path / "raw" / "report.json",
        hub_csv_fallbacks={"fallback_cfg": "fallback.csv"},
        include_registered_companies=False,
    )
    report = inspect_dataset(cfg)

    assert report["configs"]["tenders"]["status"] == "ok"
    assert report["configs"]["tenders"]["source_mode"] == "datasets_streaming"
    assert report["configs"]["fallback_cfg"]["status"] == "ok"
    assert report["configs"]["fallback_cfg"]["source_mode"] == "hub_csv_fallback"
    assert report["configs"]["broken_cfg"]["status"] == "error"
    assert "RuntimeError" in report["configs"]["broken_cfg"]["error"]
    assert cfg.report_output_path.exists()
