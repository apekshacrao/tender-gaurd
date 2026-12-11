# Owner: Vishal | Module: Bidder Data Pipeline
"""Unit tests for chunked `registered_companies.csv` Parquet ingestion (synthetic fixtures only)."""

import csv
import json
from pathlib import Path

import pyarrow.parquet as pq

from app.modules.bidder.pipeline.company_csv_ingestor import ingest_company_csv
from app.modules.bidder.pipeline.config import (
    REGISTERED_COMPANIES_COLUMNS,
    CompanyCsvIngestionConfig,
)


def _make_synthetic_company_row(cin: str, name: str, state: str = "Karnataka") -> dict[str, str]:
    row = {col: "" for col in REGISTERED_COMPANIES_COLUMNS}
    row["CORPORATE_IDENTIFICATION_NUMBER"] = cin
    row["COMPANY_NAME"] = name
    row["COMPANY_STATUS"] = "ACTV"
    row["REGISTERED_STATE"] = state
    row["AUTHORIZED_CAP"] = "100000.0"
    row["PAIDUP_CAPITAL"] = "50000.0"
    row["REGISTERED_OFFICE_ADDRESS"] = f"100 Test Road, {state}"
    row["EMAIL_ADDR"] = f"{cin.lower()}@example.invalid"
    row["DATE_OF_REGISTRATION"] = "01-01-2020"
    return row


def _write_synthetic_csv(csv_path: Path, rows: list[list[str]]) -> None:
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(list(REGISTERED_COMPANIES_COLUMNS))
        writer.writerows(rows)


def test_chunked_csv_ingestion_preserves_columns_and_skips_dupes_and_malformed(tmp_path: Path) -> None:
    csv_path = tmp_path / "synthetic_companies.csv"
    r1 = _make_synthetic_company_row("SYN-CIN-001", "Alpha Synthetic Ltd  ")
    r2 = _make_synthetic_company_row("SYN-CIN-002", "Beta Synthetic Pvt Ltd")
    r3_dup = _make_synthetic_company_row("SYN-CIN-001", "Alpha Duplicate Row")
    r4 = _make_synthetic_company_row("SYN-CIN-003", "Gamma Synthetic LLP")

    raw_rows = [
        [r1[c] for c in REGISTERED_COMPANIES_COLUMNS],
        [r2[c] for c in REGISTERED_COMPANIES_COLUMNS],
        ["MALFORMED", "ONLY_THREE_COLS", "BAD"],
        [r3_dup[c] for c in REGISTERED_COMPANIES_COLUMNS],
        [r4[c] for c in REGISTERED_COMPANIES_COLUMNS],
    ]
    _write_synthetic_csv(csv_path, raw_rows)

    out_dir = tmp_path / "processed"
    cfg = CompanyCsvIngestionConfig(
        local_source_path=csv_path,
        processed_dir=out_dir,
        chunk_size=2,
        resume=False,
    )
    stats = ingest_company_csv(cfg)

    assert stats["completed"] is True
    assert stats["rows_read_from_source"] == 5
    assert stats["malformed_rows_count"] == 1
    assert stats["duplicate_rows_skipped"] == 1
    assert stats["rows_written"] == 3

    parquet_files = sorted(out_dir.glob("part_*.parquet"))
    assert len(parquet_files) == 2

    all_records: list[dict[str, str]] = []
    for pf in parquet_files:
        table = pq.read_table(pf)
        assert tuple(table.column_names) == REGISTERED_COMPANIES_COLUMNS
        all_records.extend(table.to_pylist())

    assert [r["CORPORATE_IDENTIFICATION_NUMBER"] for r in all_records] == [
        "SYN-CIN-001",
        "SYN-CIN-002",
        "SYN-CIN-003",
    ]
    # Original trailing spaces must be preserved untouched.
    assert all_records[0]["COMPANY_NAME"] == "Alpha Synthetic Ltd  "

    malformed_lines = (out_dir / "_malformed_rows.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(malformed_lines) == 1
    assert json.loads(malformed_lines[0])["source_row_index"] == 3


def test_chunked_csv_ingestion_resumes_from_checkpoint(tmp_path: Path) -> None:
    csv_path = tmp_path / "synthetic_companies_resume.csv"
    rows = [
        [_make_synthetic_company_row(f"SYN-RES-{i:03d}", f"Company {i}")[c] for c in REGISTERED_COMPANIES_COLUMNS]
        for i in range(1, 6)
    ]
    _write_synthetic_csv(csv_path, rows)

    out_dir = tmp_path / "processed_resume"
    first_cfg = CompanyCsvIngestionConfig(
        local_source_path=csv_path,
        processed_dir=out_dir,
        chunk_size=2,
        max_rows=3,
        resume=True,
    )
    first_stats = ingest_company_csv(first_cfg)
    assert first_stats["rows_written"] == 3
    assert first_stats["completed"] is False

    resume_cfg = CompanyCsvIngestionConfig(
        local_source_path=csv_path,
        processed_dir=out_dir,
        chunk_size=2,
        max_rows=None,
        resume=True,
    )
    second_stats = ingest_company_csv(resume_cfg)
    assert second_stats["resumed_from_row"] == 3
    assert second_stats["rows_written"] == 5
    assert second_stats["completed"] is True

    total_parquet_rows = sum(pq.read_metadata(p).num_rows for p in out_dir.glob("part_*.parquet"))
    assert total_parquet_rows == 5
