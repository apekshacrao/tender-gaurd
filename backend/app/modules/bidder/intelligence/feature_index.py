# Owner: Vishal | Module: Bidder Intelligence (Stage 6.1 Optimization)
"""Fingerprint-verified SQLite point-lookup index for fast single-bidder retrieval from bidder_features.parquet."""

from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
import logging
from pathlib import Path
import sqlite3
from typing import Any, Optional

import pyarrow.parquet as pq

from app.modules.procurement.parquet_store import AnalyticalDataPaths, clean_record

logger = logging.getLogger(__name__)

INDEX_SCHEMA_VERSION = "stage6_idx_v1"


def compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class BidderFeatureIndex:
    """Read-only fingerprint-verified SQLite point lookup backed by atomic rebuilds.

    Safety guarantees:
    - Always compares source `file_size`, `mtime_ns`, and `schema_version` against the live
      `bidder_features.parquet` before serving any indexed row.
    - If the index file is missing, stale, locked, or corrupted, returns `None` so callers fall back
      transparently to direct `ParquetDatasetReader` scanning without stale reads.
    """

    def __init__(self, paths: AnalyticalDataPaths) -> None:
        self.paths = paths
        self.index_path = paths.data_root / "ml" / "stage6" / "bidder_feature_index.sqlite"

    def is_index_fresh(self) -> bool:
        src = self.paths.bidder_features_file
        if not src.exists() or not self.index_path.exists():
            return False
        try:
            st = src.stat()
            uri = f"file:{self.index_path.as_posix()}?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=2.0)) as conn:
                row = conn.execute(
                    "SELECT schema_version, source_size, source_mtime_ns FROM index_meta LIMIT 1"
                ).fetchone()
            if not row:
                return False
            return (
                str(row[0]) == INDEX_SCHEMA_VERSION
                and int(row[1]) == int(st.st_size)
                and int(row[2]) == int(st.st_mtime_ns)
            )
        except Exception as exc:
            logger.debug("Feature lookup index unavailable/stale: %s", exc)
            return False

    def lookup(self, bidder_id: str) -> Optional[dict[str, Any]]:
        """Return clean bidder feature row if index exists and matches Parquet fingerprint; else None."""
        key = bidder_id.strip()
        if not key or not self.is_index_fresh():
            return None
        key_upper = key.upper()
        try:
            uri = f"file:{self.index_path.as_posix()}?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=2.0)) as conn:
                hit = conn.execute(
                    "SELECT payload_json FROM bidder_features_idx WHERE key_upper = ? LIMIT 1",
                    (key_upper,),
                ).fetchone()
                if not hit:
                    hit = conn.execute(
                        "SELECT payload_json FROM bidder_features_idx WHERE resolved_cin = ? LIMIT 1",
                        (key_upper,),
                    ).fetchone()
            if not hit:
                return None
            return json.loads(hit[0])
        except Exception as exc:
            logger.warning("SQLite feature index lookup failed; falling back to Parquet: %s", exc)
            return None

    def build_index(self, *, batch_size: int = 25_000, verify_sha256: bool = True) -> dict[str, Any]:
        """Build fingerprint-stamped SQLite index atomically from bidder_features.parquet."""
        src = self.paths.bidder_features_file
        if not src.exists():
            raise FileNotFoundError(f"Source parquet missing: {src}")

        st = src.stat()
        src_sha = compute_file_sha256(src) if verify_sha256 else ""
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.index_path.with_suffix(".sqlite.tmp")
        if tmp_path.exists():
            tmp_path.unlink()

        pf = pq.ParquetFile(src)
        total_rows = 0
        with closing(sqlite3.connect(str(tmp_path))) as conn:
            conn.execute("PRAGMA journal_mode=OFF")
            conn.execute("PRAGMA synchronous=OFF")
            conn.execute(
                "CREATE TABLE index_meta (schema_version TEXT, source_size INTEGER, source_mtime_ns INTEGER, source_sha256 TEXT, row_count INTEGER)"
            )
            conn.execute(
                "CREATE TABLE bidder_features_idx (key_upper TEXT PRIMARY KEY, resolved_cin TEXT, payload_json TEXT NOT NULL)"
            )

            for batch in pf.iter_batches(batch_size=batch_size):
                rows = [clean_record(r) for r in batch.to_pylist()]
                inserts = []
                for row in rows:
                    raw_key = str(row.get("bidder_entity_key") or "").strip()
                    if not raw_key:
                        continue
                    key_up = raw_key.upper()
                    cin = str(row.get("matched_cin") or "").strip().upper() or None
                    res_cin = cin if (cin and cin == key_up) else None
                    inserts.append((key_up, res_cin, json.dumps(row, separators=(",", ":"))))
                conn.executemany(
                    "INSERT OR IGNORE INTO bidder_features_idx (key_upper, resolved_cin, payload_json) VALUES (?, ?, ?)",
                    inserts,
                )
                total_rows += len(inserts)

            conn.execute("CREATE INDEX idx_resolved_cin ON bidder_features_idx (resolved_cin)")
            conn.execute(
                "INSERT INTO index_meta (schema_version, source_size, source_mtime_ns, source_sha256, row_count) VALUES (?, ?, ?, ?, ?)",
                (INDEX_SCHEMA_VERSION, int(st.st_size), int(st.st_mtime_ns), src_sha, total_rows),
            )
            conn.commit()

        tmp_path.replace(self.index_path)
        return {
            "index_path": str(self.index_path),
            "schema_version": INDEX_SCHEMA_VERSION,
            "source_size": int(st.st_size),
            "source_sha256": src_sha,
            "indexed_rows": total_rows,
            "index_bytes": int(self.index_path.stat().st_size),
        }


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    parser = argparse.ArgumentParser(description="Build Stage 6 SQLite point-lookup index for bidder_features.parquet.")
    parser.parse_args()
    paths = AnalyticalDataPaths.from_settings()
    info = BidderFeatureIndex(paths).build_index()
    print(json.dumps(info, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
