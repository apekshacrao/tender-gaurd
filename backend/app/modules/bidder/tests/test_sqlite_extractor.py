# Owner: Vishal | Module: Bidder Data Pipeline
"""Unit tests for schema-aware batched SQLite-to-Parquet extractor (synthetic SQLite DBs only)."""

import json
from pathlib import Path
import sqlite3

import pyarrow.parquet as pq

from app.modules.bidder.pipeline.config import SqliteExtractionConfig
from app.modules.bidder.pipeline.sqlite_extractor import (
    extract_sqlite_database,
    inspect_sqlite_schema,
    open_sqlite_readonly,
)


def _create_synthetic_aoc_sqlite(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        """
        CREATE TABLE aoc_tenders (
            internal_id TEXT PRIMARY KEY,
            portal_type TEXT,
            year INTEGER,
            title TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE aoc_details (
            internal_id TEXT,
            tender_id TEXT,
            details_json TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE aoc_list_queue (
            list_url TEXT PRIMARY KEY,
            status TEXT
        ) WITHOUT ROWID
        """
    )
    conn.executemany(
        "INSERT INTO aoc_tenders VALUES (?, ?, ?, ?)",
        [(f"SYN-ID-{i}", "central", 2025, f"Synthetic Tender {i}") for i in range(1, 6)],
    )
    conn.executemany(
        "INSERT INTO aoc_details VALUES (?, ?, ?)",
        [(f"SYN-ID-{i}", f"SYN-T-{i}", json.dumps({"Contract Value": str(i * 1000)})) for i in range(1, 4)],
    )
    conn.executemany(
        "INSERT INTO aoc_list_queue VALUES (?, ?)",
        [(f"https://example.invalid/page={i}", "completed") for i in range(1, 4)],
    )
    conn.commit()
    conn.close()


def test_inspect_sqlite_schema_discovers_tables_columns_and_rowid(tmp_path: Path) -> None:
    db_path = tmp_path / "synthetic_aoc.db"
    _create_synthetic_aoc_sqlite(db_path)

    conn = open_sqlite_readonly(db_path)
    try:
        schema = inspect_sqlite_schema(conn)
    finally:
        conn.close()

    assert sorted(schema.keys()) == ["aoc_details", "aoc_list_queue", "aoc_tenders"]
    assert schema["aoc_tenders"].row_count == 5
    assert schema["aoc_tenders"].has_rowid is True
    assert [c["name"] for c in schema["aoc_tenders"].columns] == [
        "internal_id",
        "portal_type",
        "year",
        "title",
    ]
    assert schema["aoc_list_queue"].has_rowid is False
    assert schema["aoc_list_queue"].row_count == 3


def test_batched_sqlite_extraction_and_resume_validates_row_counts(tmp_path: Path) -> None:
    db_path = tmp_path / "synthetic_aoc.db"
    _create_synthetic_aoc_sqlite(db_path)
    out_dir = tmp_path / "processed"

    # First run: extract capped sample of 3 rows per table with batch_size=2
    partial_cfg = SqliteExtractionConfig(
        db_path=db_path,
        output_dir=out_dir,
        batch_size=2,
        max_rows_per_table=3,
        resume=True,
    )
    partial_summary = extract_sqlite_database(partial_cfg)
    assert partial_summary["all_row_counts_valid"] is True
    assert partial_summary["tables"]["aoc_tenders"]["extracted_row_count"] == 3

    # Second run: resume full extraction without overwrite
    full_cfg = SqliteExtractionConfig(
        db_path=db_path,
        output_dir=out_dir,
        batch_size=2,
        max_rows_per_table=None,
        resume=True,
    )
    full_summary = extract_sqlite_database(full_cfg)
    assert full_summary["all_row_counts_valid"] is True
    assert full_summary["tables"]["aoc_tenders"]["extracted_row_count"] == 5
    assert full_summary["tables"]["aoc_details"]["extracted_row_count"] == 3
    assert full_summary["tables"]["aoc_list_queue"]["extracted_row_count"] == 3

    tender_rows: list[dict[str, object]] = []
    for pf in sorted((out_dir / "synthetic_aoc" / "aoc_tenders").glob("part_*.parquet")):
        tender_rows.extend(pq.read_table(pf).to_pylist())
    assert [r["internal_id"] for r in tender_rows] == [f"SYN-ID-{i}" for i in range(1, 6)]


def test_sqlite_extractor_detects_corrupt_row_count_mismatch(tmp_path: Path) -> None:
    db_path = tmp_path / "synthetic_mismatch.db"
    _create_synthetic_aoc_sqlite(db_path)
    out_dir = tmp_path / "processed_mismatch"

    cfg = SqliteExtractionConfig(
        db_path=db_path,
        output_dir=out_dir,
        tables=("aoc_tenders",),
        batch_size=10,
    )
    summary = extract_sqlite_database(cfg)
    assert summary["all_row_counts_valid"] is True

    # Simulate deleted Parquet part file and re-run resume (checkpoint says completed=True -> detects mismatch)
    (out_dir / "synthetic_mismatch" / "aoc_tenders" / "part_000001.parquet").unlink()
    mismatch_summary = extract_sqlite_database(cfg)
    assert mismatch_summary["all_row_counts_valid"] is False
    assert mismatch_summary["tables"]["aoc_tenders"]["row_count_valid"] is False
    assert mismatch_summary["tables"]["aoc_tenders"]["extracted_row_count"] == 0
