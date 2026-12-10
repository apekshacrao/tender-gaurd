# Owner: Vishal | Module: Bidder Data Pipeline
"""Chunked, resumable Parquet ingestion for `registered_companies.csv`."""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass
import json
import logging
from pathlib import Path
import sqlite3
from typing import Any, Optional

from huggingface_hub import HfFileSystem
import pyarrow as pa
import pyarrow.parquet as pq

from app.modules.bidder.pipeline.config import CompanyCsvIngestionConfig

logger = logging.getLogger(__name__)


@dataclass
class CompanyIngestionStats:
    """Ingestion metrics persisted in the checkpoint and returned to callers."""

    source: str
    rows_read_from_source: int = 0
    rows_written: int = 0
    batches_written: int = 0
    duplicate_rows_skipped: int = 0
    malformed_rows_count: int = 0
    resumed_from_row: int = 0
    completed: bool = False


class _DedupeIndex:
    """Lightweight SQLite-backed key tracker to avoid duplicate records across resumed chunks."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS seen_keys (key_val TEXT PRIMARY KEY)"
        )
        self._conn.commit()

    def filter_new_batch(
        self, rows: list[dict[str, str]], key_col: Optional[str]
    ) -> tuple[list[dict[str, str]], int]:
        """Filter out rows whose `key_col` was already committed in an earlier or current batch."""
        if not key_col or not rows:
            return rows, 0

        kept: list[dict[str, str]] = []
        new_keys: list[tuple[str]] = []
        batch_seen: set[str] = set()
        skipped = 0

        candidate_keys = [
            row.get(key_col, "").strip()
            for row in rows
            if row.get(key_col, "").strip()
        ]
        existing: set[str] = set()
        if candidate_keys:
            # Query in slices <= 900 to stay well below SQLite's parameter limit.
            for idx in range(0, len(candidate_keys), 900):
                chunk = candidate_keys[idx : idx + 900]
                placeholders = ",".join("?" for _ in chunk)
                cur = self._conn.execute(
                    f"SELECT key_val FROM seen_keys WHERE key_val IN ({placeholders})",
                    chunk,
                )
                existing.update(r[0] for r in cur.fetchall())

        for row in rows:
            raw_key = row.get(key_col, "").strip()
            if not raw_key:
                kept.append(row)
                continue
            if raw_key in existing or raw_key in batch_seen:
                skipped += 1
                continue
            batch_seen.add(raw_key)
            new_keys.append((raw_key,))
            kept.append(row)

        if new_keys:
            self._conn.executemany(
                "INSERT OR IGNORE INTO seen_keys (key_val) VALUES (?)", new_keys
            )
            self._conn.commit()

        return kept, skipped

    def close(self) -> None:
        self._conn.close()


def _open_csv_stream(cfg: CompanyCsvIngestionConfig) -> Any:
    """Open either a local CSV file or a remote Hugging Face Hub CSV stream."""
    if cfg.local_source_path is not None:
        return cfg.local_source_path.open("r", encoding="utf-8", errors="replace", newline="")
    fs = HfFileSystem()
    hub_path = f"datasets/{cfg.dataset_id}/{cfg.filename}"
    return fs.open(hub_path, "r", encoding="utf-8", errors="replace", newline="")


def _write_parquet_batch(
    rows: list[dict[str, str]], columns: list[str], target_path: Path
) -> None:
    """Write a batch of raw string rows atomically to Parquet preserving all column names."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(".parquet.tmp")
    arrays = {col: pa.array([row[col] for row in rows], type=pa.string()) for col in columns}
    table = pa.table(arrays)
    pq.write_table(table, tmp_path, compression="snappy")
    tmp_path.replace(target_path)


def _load_checkpoint(checkpoint_path: Path) -> dict[str, Any]:
    if not checkpoint_path.exists():
        return {}
    return json.loads(checkpoint_path.read_text(encoding="utf-8"))


def _save_checkpoint(checkpoint_path: Path, payload: dict[str, Any]) -> None:
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = checkpoint_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp_path.replace(checkpoint_path)


def _append_malformed_row(
    malformed_path: Path, row_index: int, reason: str, raw_values: list[str]
) -> None:
    malformed_path.parent.mkdir(parents=True, exist_ok=True)
    with malformed_path.open("a", encoding="utf-8") as fh:
        fh.write(
            json.dumps(
                {
                    "source_row_index": row_index,
                    "reason": reason,
                    "raw_values": raw_values,
                },
                ensure_ascii=False,
            )
            + "\n"
        )


def ingest_company_csv(cfg: CompanyCsvIngestionConfig) -> dict[str, Any]:
    """Stream `registered_companies.csv` in chunks, preserving raw columns and writing Parquet batches."""
    if cfg.chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if cfg.max_rows is not None and cfg.max_rows <= 0:
        raise ValueError("max_rows must be positive when specified")

    cfg.processed_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = cfg.processed_dir / "_checkpoint.json"
    malformed_path = cfg.processed_dir / "_malformed_rows.jsonl"
    dedupe_db_path = cfg.processed_dir / "_seen_keys.sqlite"

    prior = _load_checkpoint(checkpoint_path) if cfg.resume else {}
    if not cfg.resume:
        for old_file in cfg.processed_dir.glob("part_*.parquet"):
            old_file.unlink(missing_ok=True)
        for stale in (checkpoint_path, malformed_path, dedupe_db_path):
            stale.unlink(missing_ok=True)

    start_source_row = int(prior.get("rows_read_from_source", 0)) if cfg.resume else 0
    source_label = str(cfg.local_source_path or f"datasets/{cfg.dataset_id}/{cfg.filename}")
    stats = CompanyIngestionStats(
        source=source_label,
        rows_read_from_source=start_source_row,
        rows_written=int(prior.get("rows_written", 0)) if cfg.resume else 0,
        batches_written=int(prior.get("batches_written", 0)) if cfg.resume else 0,
        duplicate_rows_skipped=int(prior.get("duplicate_rows_skipped", 0)) if cfg.resume else 0,
        malformed_rows_count=int(prior.get("malformed_rows_count", 0)) if cfg.resume else 0,
        resumed_from_row=start_source_row,
        completed=bool(prior.get("completed", False)) if cfg.resume else False,
    )

    if stats.completed and cfg.resume and cfg.max_rows is None:
        logger.info("Ingestion already completed per checkpoint at %s", checkpoint_path)
        return asdict(stats)

    if cfg.max_rows is not None and start_source_row >= cfg.max_rows and cfg.resume:
        logger.info(
            "Checkpoint already reached max_rows=%d (rows_read=%d).",
            cfg.max_rows,
            start_source_row,
        )
        return asdict(stats)

    dedupe = _DedupeIndex(dedupe_db_path)
    reached_eof = False
    try:
        with _open_csv_stream(cfg) as fh:
            reader = csv.reader(fh)
            try:
                header = next(reader)
            except StopIteration as exc:
                raise ValueError(f"CSV source {source_label} is empty; missing header row") from exc

            header = [col.strip("\ufeff") for col in header]
            if cfg.expected_columns:
                missing_cols = [c for c in cfg.expected_columns if c not in header]
                if missing_cols:
                    raise ValueError(f"CSV header missing expected columns: {missing_cols}")

            batch: list[dict[str, str]] = []
            current_row_idx = 0

            for raw_fields in reader:
                if current_row_idx < start_source_row:
                    current_row_idx += 1
                    continue

                if cfg.max_rows is not None and current_row_idx >= cfg.max_rows:
                    break

                current_row_idx += 1
                stats.rows_read_from_source = current_row_idx

                if len(raw_fields) != len(header):
                    stats.malformed_rows_count += 1
                    logger.warning(
                        "Malformed CSV row at index %d: expected %d columns, got %d",
                        current_row_idx,
                        len(header),
                        len(raw_fields),
                    )
                    _append_malformed_row(
                        malformed_path,
                        current_row_idx,
                        f"expected {len(header)} columns, got {len(raw_fields)}",
                        raw_fields,
                    )
                    continue

                batch.append(dict(zip(header, raw_fields)))
                if len(batch) >= cfg.chunk_size:
                    _commit_batch(batch, header, cfg, dedupe, stats, checkpoint_path)
                    batch = []
            else:
                reached_eof = cfg.max_rows is None or current_row_idx < cfg.max_rows

            if batch:
                _commit_batch(batch, header, cfg, dedupe, stats, checkpoint_path)

            stats.completed = reached_eof
            _save_checkpoint(
                checkpoint_path,
                {**asdict(stats), "columns": header},
            )
    finally:
        dedupe.close()

    logger.info(
        "Company CSV ingestion finished: read=%d written=%d batches=%d dupes=%d malformed=%d completed=%s",
        stats.rows_read_from_source,
        stats.rows_written,
        stats.batches_written,
        stats.duplicate_rows_skipped,
        stats.malformed_rows_count,
        stats.completed,
    )
    return asdict(stats)


def _commit_batch(
    batch: list[dict[str, str]],
    header: list[str],
    cfg: CompanyCsvIngestionConfig,
    dedupe: _DedupeIndex,
    stats: CompanyIngestionStats,
    checkpoint_path: Path,
) -> None:
    deduped, skipped = dedupe.filter_new_batch(batch, cfg.dedupe_key)
    stats.duplicate_rows_skipped += skipped
    if deduped:
        stats.batches_written += 1
        batch_file = cfg.processed_dir / f"part_{stats.batches_written:06d}.parquet"
        _write_parquet_batch(deduped, header, batch_file)
        stats.rows_written += len(deduped)
    _save_checkpoint(checkpoint_path, {**asdict(stats), "columns": header})


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ingest Hugging Face registered_companies.csv in chunked Parquet batches."
    )
    parser.add_argument("--chunk-size", type=int, default=10_000)
    parser.add_argument(
        "--max-rows",
        type=int,
        default=None,
        help="Optional cap on source rows to ingest (useful for bounded verification).",
    )
    parser.add_argument("--no-resume", action="store_true", help="Restart from row 0 and clear existing batches.")
    parser.add_argument("--local-csv", type=Path, default=None, help="Optional local CSV path instead of Hub stream.")
    return parser.parse_args()


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    args = parse_args()
    cfg = CompanyCsvIngestionConfig(
        chunk_size=args.chunk_size,
        max_rows=args.max_rows,
        resume=not args.no_resume,
        local_source_path=args.local_csv,
    )
    result = ingest_company_csv(cfg)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
