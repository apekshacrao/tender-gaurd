# Owner: Vishal | Module: Bidder Data Pipeline
"""Schema-aware, resumable batched SQLite-to-Parquet extractor with row-count validation."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import logging
from pathlib import Path
import sqlite3
from typing import Any, Optional

import pyarrow as pa
import pyarrow.parquet as pq

from app.modules.bidder.pipeline.config import SqliteExtractionConfig

logger = logging.getLogger(__name__)


@dataclass
class TableSchemaInfo:
    """Introspected metadata for a single SQLite table."""

    table_name: str
    columns: list[dict[str, Any]]
    row_count: int
    has_rowid: bool


@dataclass
class TableExtractionResult:
    """Extraction and validation summary for a single SQLite table."""

    table_name: str
    source_row_count: int
    expected_extracted_rows: int
    extracted_row_count: int
    batches_written: int
    errors_count: int
    row_count_valid: bool
    output_dir: str
    manifest_path: str


def _quote_ident(identifier: str) -> str:
    """Safely double-quote a SQLite identifier."""
    return '"' + identifier.replace('"', '""') + '"'


def open_sqlite_readonly(db_path: Path) -> sqlite3.Connection:
    """Open a local SQLite database strictly in read-only mode."""
    if not db_path.exists():
        raise FileNotFoundError(f"SQLite database not found: {db_path}")
    resolved = db_path.resolve()
    conn = sqlite3.connect(f"file:{resolved.as_posix()}?mode=ro", uri=True)
    # Preserve raw bytes/text safely even if legacy rows contain invalid UTF-8 sequences.
    conn.text_factory = lambda b: b.decode("utf-8", errors="replace")
    return conn


def inspect_sqlite_schema(conn: sqlite3.Connection) -> dict[str, TableSchemaInfo]:
    """Discover all user tables, column definitions, row counts, and rowid support."""
    cursor = conn.execute(
        "SELECT name, sql FROM sqlite_master "
        "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )
    tables: dict[str, TableSchemaInfo] = {}
    for table_name, create_sql in cursor.fetchall():
        quoted = _quote_ident(table_name)
        col_rows = conn.execute(f"PRAGMA table_info({quoted})").fetchall()
        columns = [
            {
                "cid": int(row[0]),
                "name": str(row[1]),
                "type": str(row[2] or ""),
                "notnull": bool(row[3]),
                "default": row[4],
                "pk": int(row[5]),
            }
            for row in col_rows
        ]
        row_count = int(conn.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0])

        has_rowid = True
        if create_sql and "WITHOUT ROWID" in create_sql.upper():
            has_rowid = False
        else:
            try:
                conn.execute(f"SELECT rowid FROM {quoted} LIMIT 1").fetchone()
            except sqlite3.OperationalError:
                has_rowid = False

        tables[table_name] = TableSchemaInfo(
            table_name=table_name,
            columns=columns,
            row_count=row_count,
            has_rowid=has_rowid,
        )
    return tables


def _infer_arrow_type(declared_sql_type: str) -> pa.DataType:
    upper = declared_sql_type.upper()
    if "INT" in upper:
        return pa.int64()
    if any(tok in upper for tok in ("REAL", "FLOA", "DOUB")):
        return pa.float64()
    if "BLOB" in upper:
        return pa.binary()
    return pa.string()


def _coerce_column_values(
    values: list[Any], target_type: pa.DataType
) -> tuple[pa.Array, int]:
    """Convert raw SQLite cell values into a consistent Arrow array, counting coerced anomalies."""
    if pa.types.is_int64(target_type):
        try:
            return pa.array([None if v is None else int(v) for v in values], type=pa.int64()), 0
        except (ValueError, TypeError):
            logger.warning("Mixed/non-integer values encountered in INT column; preserving as string.")
            return pa.array([None if v is None else str(v) for v in values], type=pa.string()), 1

    if pa.types.is_float64(target_type):
        try:
            return pa.array([None if v is None else float(v) for v in values], type=pa.float64()), 0
        except (ValueError, TypeError):
            logger.warning("Mixed/non-float values encountered in FLOAT column; preserving as string.")
            return pa.array([None if v is None else str(v) for v in values], type=pa.string()), 1

    if pa.types.is_binary(target_type):
        converted = [
            None if v is None else (v if isinstance(v, (bytes, bytearray)) else str(v).encode("utf-8"))
            for v in values
        ]
        return pa.array(converted, type=pa.binary()), 0

    converted_str: list[Optional[str]] = []
    for v in values:
        if v is None:
            converted_str.append(None)
        elif isinstance(v, bytes):
            converted_str.append(v.decode("utf-8", errors="replace"))
        else:
            converted_str.append(str(v))
    return pa.array(converted_str, type=pa.string()), 0


def _write_batch_parquet(
    rows: list[tuple[Any, ...]],
    col_specs: list[dict[str, Any]],
    target_path: Path,
    errors_path: Path,
    batch_index: int,
) -> int:
    """Serialize one batch of SQLite rows atomically to Parquet without mutating values."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(".parquet.tmp")
    arrays: dict[str, pa.Array] = {}
    type_warnings = 0

    for col_idx, spec in enumerate(col_specs):
        col_name = spec["name"]
        col_values = [row[col_idx] for row in rows]
        arrow_type = _infer_arrow_type(spec.get("type", ""))
        arr, warned = _coerce_column_values(col_values, arrow_type)
        if warned:
            type_warnings += 1
            _append_error(
                errors_path,
                {
                    "batch_index": batch_index,
                    "column": col_name,
                    "reason": f"SQLite dynamic type mismatch for declared type '{spec.get('type')}'",
                },
            )
        arrays[col_name] = arr

    table = pa.table(arrays)
    pq.write_table(table, tmp_path, compression="snappy")
    tmp_path.replace(target_path)
    return type_warnings


def _append_error(errors_path: Path, payload: dict[str, Any]) -> None:
    errors_path.parent.mkdir(parents=True, exist_ok=True)
    with errors_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False) + "\n")


def _save_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def count_parquet_rows(parquet_dir: Path) -> int:
    """Count total rows across all committed Parquet batch files using Parquet footers (O(1) RAM)."""
    total = 0
    for pq_file in sorted(parquet_dir.glob("part_*.parquet")):
        total += int(pq.read_metadata(pq_file).num_rows)
    return total


def extract_table_to_parquet(
    conn: sqlite3.Connection,
    schema_info: TableSchemaInfo,
    table_output_dir: Path,
    batch_size: int,
    max_rows: Optional[int] = None,
    resume: bool = True,
    overwrite: bool = False,
) -> TableExtractionResult:
    """Extract a single SQLite table in batches with checkpoint resume and row-count validation."""
    if batch_size <= 0:
        raise ValueError("batch_size must be positive")
    if max_rows is not None and max_rows <= 0:
        raise ValueError("max_rows must be positive when specified")

    table_output_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = table_output_dir / "_checkpoint.json"
    manifest_path = table_output_dir / "_manifest.json"
    errors_path = table_output_dir / "_errors.jsonl"

    if overwrite or not resume:
        for old_file in table_output_dir.glob("part_*.parquet"):
            old_file.unlink(missing_ok=True)
        for stale in (checkpoint_path, manifest_path, errors_path):
            stale.unlink(missing_ok=True)

    prior: dict[str, Any] = {}
    if resume and not overwrite and checkpoint_path.exists():
        prior = json.loads(checkpoint_path.read_text(encoding="utf-8"))

    batches_written = int(prior.get("batches_written", 0))
    rows_extracted = int(prior.get("rows_extracted", 0))
    last_rowid = int(prior.get("last_rowid", 0))
    errors_count = int(prior.get("errors_count", 0))
    completed = bool(prior.get("completed", False))

    expected_target_rows = (
        min(schema_info.row_count, max_rows) if max_rows is not None else schema_info.row_count
    )

    if not (completed and rows_extracted >= expected_target_rows):
        quoted_table = _quote_ident(schema_info.table_name)
        col_list = ", ".join(_quote_ident(c["name"]) for c in schema_info.columns)

        while rows_extracted < expected_target_rows:
            remaining = expected_target_rows - rows_extracted
            fetch_limit = min(batch_size, remaining)

            if schema_info.has_rowid:
                sql = (
                    f"SELECT rowid, {col_list} FROM {quoted_table} "
                    f"WHERE rowid > ? ORDER BY rowid ASC LIMIT ?"
                )
                fetched = conn.execute(sql, (last_rowid, fetch_limit)).fetchall()
                if not fetched:
                    break
                last_rowid = int(fetched[-1][0])
                data_rows = [row[1:] for row in fetched]
            else:
                sql = f"SELECT {col_list} FROM {quoted_table} LIMIT ? OFFSET ?"
                data_rows = conn.execute(sql, (fetch_limit, rows_extracted)).fetchall()
                if not data_rows:
                    break

            batches_written += 1
            part_path = table_output_dir / f"part_{batches_written:06d}.parquet"
            errors_count += _write_batch_parquet(
                data_rows,
                schema_info.columns,
                part_path,
                errors_path,
                batches_written,
            )
            rows_extracted += len(data_rows)
            _save_json(
                checkpoint_path,
                {
                    "table_name": schema_info.table_name,
                    "batches_written": batches_written,
                    "rows_extracted": rows_extracted,
                    "last_rowid": last_rowid,
                    "errors_count": errors_count,
                    "completed": rows_extracted >= expected_target_rows,
                },
            )

        _save_json(
            checkpoint_path,
            {
                "table_name": schema_info.table_name,
                "batches_written": batches_written,
                "rows_extracted": rows_extracted,
                "last_rowid": last_rowid,
                "errors_count": errors_count,
                "completed": True,
            },
        )

    actual_parquet_rows = count_parquet_rows(table_output_dir)
    row_count_valid = actual_parquet_rows == expected_target_rows
    if not row_count_valid:
        logger.error(
            "Row-count mismatch for %s: expected %d, found %d in Parquet files.",
            schema_info.table_name,
            expected_target_rows,
            actual_parquet_rows,
        )

    result = TableExtractionResult(
        table_name=schema_info.table_name,
        source_row_count=schema_info.row_count,
        expected_extracted_rows=expected_target_rows,
        extracted_row_count=actual_parquet_rows,
        batches_written=batches_written,
        errors_count=errors_count,
        row_count_valid=row_count_valid,
        output_dir=str(table_output_dir),
        manifest_path=str(manifest_path),
    )
    _save_json(
        manifest_path,
        {
            **asdict(result),
            "columns": schema_info.columns,
            "has_rowid": schema_info.has_rowid,
        },
    )
    return result


def extract_sqlite_database(cfg: SqliteExtractionConfig) -> dict[str, Any]:
    """Inspect SQLite schema and extract selected/all tables in batches to Parquet."""
    db_stem = cfg.db_path.stem
    conn = open_sqlite_readonly(cfg.db_path)
    try:
        discovered = inspect_sqlite_schema(conn)
        target_tables = list(cfg.tables) if cfg.tables else list(discovered.keys())
        missing = [t for t in target_tables if t not in discovered]
        if missing:
            raise ValueError(
                f"Tables {missing} not found in {cfg.db_path.name}. Available: {list(discovered.keys())}"
            )

        table_results: dict[str, dict[str, Any]] = {}
        for table_name in target_tables:
            schema_info = discovered[table_name]
            logger.info(
                "Extracting SQLite table '%s' (%d rows, has_rowid=%s)",
                table_name,
                schema_info.row_count,
                schema_info.has_rowid,
            )
            res = extract_table_to_parquet(
                conn=conn,
                schema_info=schema_info,
                table_output_dir=cfg.output_dir / db_stem / table_name,
                batch_size=cfg.batch_size,
                max_rows=cfg.max_rows_per_table,
                resume=cfg.resume,
                overwrite=cfg.overwrite,
            )
            table_results[table_name] = asdict(res)
    finally:
        conn.close()

    all_valid = all(item["row_count_valid"] for item in table_results.values())
    summary = {
        "db_path": str(cfg.db_path),
        "db_stem": db_stem,
        "all_row_counts_valid": all_valid,
        "tables": table_results,
    }
    summary_path = cfg.output_dir / db_stem / "_extraction_summary.json"
    _save_json(summary_path, summary)
    return summary


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Inspect and extract local TenderGuard SQLite tables in batches to Parquet."
    )
    parser.add_argument("--db-path", type=Path, required=True, help="Path to local SQLite .db file.")
    parser.add_argument("--tables", nargs="*", default=None, help="Optional subset of table names.")
    parser.add_argument("--batch-size", type=int, default=25_000)
    parser.add_argument("--max-rows", type=int, default=None, help="Optional row cap per table.")
    parser.add_argument("--overwrite", action="store_true", help="Clear prior Parquet parts and restart.")
    parser.add_argument("--no-resume", action="store_true", help="Disable checkpoint resume.")
    return parser.parse_args()


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    args = parse_args()
    cfg = SqliteExtractionConfig(
        db_path=args.db_path,
        tables=tuple(args.tables) if args.tables else None,
        batch_size=args.batch_size,
        max_rows_per_table=args.max_rows,
        resume=not args.no_resume,
        overwrite=args.overwrite,
    )
    summary = extract_sqlite_database(cfg)
    print(json.dumps(summary, indent=2))
    return 0 if summary["all_row_counts_valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
