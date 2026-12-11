# Owner: Vishal | Module: Procurement Data Access
"""Streaming, column-projected PyArrow access layer for Stage 3 Parquet datasets."""

from __future__ import annotations

from dataclasses import dataclass
import heapq
import json
import logging
import math
from pathlib import Path
import sqlite3
from typing import Any, Callable, Optional

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds
import pyarrow.parquet as pq

from app.core.config import BACKEND_DIR, settings
from app.shared.exceptions import TenderGuardException

logger = logging.getLogger(__name__)


def _clean_scalar(val: Any) -> Any:
    """Convert Arrow/NumPy/NaN values into clean JSON-safe Python primitives."""
    if val is None:
        return None
    if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
        return None
    if hasattr(val, "as_py"):
        val = val.as_py()
        if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
            return None
    if hasattr(val, "item") and not isinstance(val, (bytes, str)):
        try:
            val = val.item()
        except Exception:
            pass
    if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
        return None
    return val


def clean_record(record: dict[str, Any]) -> dict[str, Any]:
    """Sanitize every value in a dictionary extracted from Parquet/SQLite."""
    return {k: _clean_scalar(v) for k, v in record.items()}


@dataclass(frozen=True)
class AnalyticalDataPaths:
    """Resolved locations of Stage 3 cleaned, integrated, and engineered Parquet assets."""

    data_root: Path
    feature_version: str = "v1"

    @classmethod
    def from_settings(cls, data_root: Optional[Path] = None, version: Optional[str] = None) -> "AnalyticalDataPaths":
        if data_root is not None:
            root = Path(data_root)
        elif settings.ANALYTICAL_DATA_DIR:
            cfg_path = Path(settings.ANALYTICAL_DATA_DIR)
            root = cfg_path if cfg_path.is_absolute() else (BACKEND_DIR / cfg_path).resolve()
        else:
            root = BACKEND_DIR / "data"
        return cls(
            data_root=root,
            feature_version=version or settings.STAGE3_FEATURE_VERSION or "v1",
        )

    @property
    def raw_root(self) -> Path:
        return self.data_root / "raw" / "tenders_aoc"

    @property
    def clean_root(self) -> Path:
        return self.data_root / "processed" / "tenders_aoc_clean"

    @property
    def integrated_root(self) -> Path:
        return self.data_root / "processed" / "tenders_aoc_integrated"

    @property
    def features_root(self) -> Path:
        return self.data_root / "features" / "tenders_aoc" / self.feature_version

    @property
    def integrated_tenders_dir(self) -> Path:
        return self.integrated_root / "integrated_tenders"

    @property
    def unmatched_tenders_dir(self) -> Path:
        return self.integrated_root / "unmatched_tenders"

    @property
    def award_records_dir(self) -> Path:
        return self.integrated_root / "award_records"

    @property
    def unmatched_awards_dir(self) -> Path:
        return self.integrated_root / "unmatched_awards"

    @property
    def bidder_participation_dir(self) -> Path:
        return self.integrated_root / "bidder_participation"

    @property
    def company_profiles_dir(self) -> Path:
        return self.integrated_root / "company_profiles"

    @property
    def company_index_sqlite(self) -> Path:
        return self.integrated_root / "_company_index.sqlite"

    @property
    def bidder_features_file(self) -> Path:
        return self.features_root / "bidder_features.parquet"

    @property
    def tender_features_file(self) -> Path:
        return self.features_root / "tender_features.parquet"

    @property
    def relationship_edges_file(self) -> Path:
        return self.features_root / "relationship_edges.parquet"

    @property
    def graph_features_file(self) -> Path:
        return self.features_root / "graph_features.parquet"

    @property
    def feature_dictionary_file(self) -> Path:
        return self.features_root / "feature_dictionary.json"

    @property
    def feature_summary_file(self) -> Path:
        return self.features_root / "_feature_summary.json"

    @property
    def acquisition_report_file(self) -> Path:
        return self.raw_root / "acquisition_report.json"

    @property
    def cleaning_summary_file(self) -> Path:
        return self.clean_root / "_cleaning_summary.json"

    @property
    def integration_report_file(self) -> Path:
        return self.integrated_root / "_integration_report.json"

    @property
    def quality_report_file(self) -> Path:
        return self.data_root / "processed" / "stage_3_quality_report.json"


class ParquetDatasetReader:
    """Bounded-memory Parquet scanner supporting column projection, predicate pushdown, and pagination."""

    def __init__(self, target: Path) -> None:
        self.target = target

    def parquet_files(self) -> list[Path]:
        """Return ordered Parquet part files without reading data."""
        if not self.target.exists():
            return []
        if self.target.is_file():
            return [self.target]
        parts = sorted(self.target.glob("part_*.parquet"))
        if parts:
            return parts
        return sorted(self.target.glob("*.parquet"))

    def is_available(self) -> bool:
        return len(self.parquet_files()) > 0

    def total_rows(self) -> int:
        """Read row count from Parquet file footers in O(1) per file without loading row data."""
        total = 0
        for fp in self.parquet_files():
            try:
                total += int(pq.read_metadata(fp).num_rows)
            except Exception:
                continue
        return total

    def total_bytes(self) -> int:
        return sum(fp.stat().st_size for fp in self.parquet_files() if fp.exists())

    def available_columns(self) -> set[str]:
        files = self.parquet_files()
        if not files:
            return set()
        try:
            return set(pq.read_schema(files[0]).names)
        except (OSError, pa.ArrowException) as exc:
            logger.exception("Failed reading schema from analytical Parquet dataset")
            raise TenderGuardException(
                message="Analytical dataset could not be read",
                code="DATA_SOURCE_UNAVAILABLE",
                status_code=503,
            ) from exc

    def _build_dataset(self) -> Optional[ds.Dataset]:
        files = self.parquet_files()
        if not files:
            return None
        return ds.dataset([str(f) for f in files], format="parquet")

    def query_page(
        self,
        *,
        columns: list[str],
        filter_expr: Optional[pc.Expression] = None,
        row_predicate: Optional[Callable[[dict[str, Any]], bool]] = None,
        offset: int = 0,
        limit: int = 20,
        sort_by: Optional[str] = None,
        sort_desc: bool = False,
        max_scan_matches: Optional[int] = None,
    ) -> tuple[list[dict[str, Any]], int, bool]:
        """Scan projected columns with streaming batches and bounded memory."""
        try:
            return self._query_page_impl(
                columns=columns,
                filter_expr=filter_expr,
                row_predicate=row_predicate,
                offset=offset,
                limit=limit,
                sort_by=sort_by,
                sort_desc=sort_desc,
                max_scan_matches=max_scan_matches,
            )
        except (OSError, pa.ArrowException) as exc:
            logger.exception("Failed reading analytical Parquet dataset")
            raise TenderGuardException(
                message="Analytical dataset could not be read",
                code="DATA_SOURCE_UNAVAILABLE",
                status_code=503,
            ) from exc

    def _query_page_impl(
        self,
        *,
        columns: list[str],
        filter_expr: Optional[pc.Expression] = None,
        row_predicate: Optional[Callable[[dict[str, Any]], bool]] = None,
        offset: int = 0,
        limit: int = 20,
        sort_by: Optional[str] = None,
        sort_desc: bool = False,
        max_scan_matches: Optional[int] = None,
    ) -> tuple[list[dict[str, Any]], int, bool]:
        """Internal implementation for bounded-memory Parquet pagination and top-K sorting."""
        files = self.parquet_files()
        if not files:
            return [], 0, True

        avail = self.available_columns()
        selected = [c for c in columns if c in avail]
        if sort_by and sort_by in avail and sort_by not in selected:
            selected.append(sort_by)
        if not selected:
            return [], 0, True

        has_filter = filter_expr is not None or row_predicate is not None

        # Fast path: unsorted, unfiltered pagination stops scanning right at offset + limit
        if not has_filter and not sort_by:
            total = self.total_rows()
            if offset >= total:
                return [], total, True
            collected: list[dict[str, Any]] = []
            seen = 0
            for fp in files:
                pf = pq.ParquetFile(fp)
                f_rows = int(pf.metadata.num_rows)
                if seen + f_rows <= offset:
                    seen += f_rows
                    continue
                for batch in pf.iter_batches(batch_size=min(16_384, max(limit * 4, 1_024)), columns=selected):
                    b_rows = batch.num_rows
                    if seen + b_rows <= offset:
                        seen += b_rows
                        continue
                    start = max(0, offset - seen)
                    need = limit - len(collected)
                    sliced = batch.slice(start, min(need, b_rows - start))
                    collected.extend(clean_record(r) for r in sliced.to_pylist())
                    seen += b_rows
                    if len(collected) >= limit:
                        return collected, total, True
            return collected, total, True

        dataset = self._build_dataset()
        if dataset is None:
            return [], 0, True

        scanner = dataset.scanner(
            columns=selected,
            filter=filter_expr,
            batch_size=32_768,
        )

        # Unsorted filtered scan: collect page window + exact/capped match count
        if not sort_by:
            collected = []
            matched = 0
            exact = True
            for batch in scanner.to_batches():
                if row_predicate is None:
                    b_len = batch.num_rows
                    if matched < offset + limit:
                        if matched + b_len > offset:
                            start = max(0, offset - matched)
                            take = min(limit - len(collected), b_len - start)
                            if take > 0:
                                collected.extend(
                                    clean_record(r) for r in batch.slice(start, take).to_pylist()
                                )
                    matched += b_len
                else:
                    for raw_row in batch.to_pylist():
                        row = clean_record(raw_row)
                        if row_predicate(row):
                            if offset <= matched < offset + limit:
                                collected.append(row)
                            matched += 1
                if max_scan_matches is not None and matched >= max_scan_matches and len(collected) >= limit:
                    exact = False
                    break
            return collected, matched, exact

        # Sorted scan using bounded top-K heap of size (offset + limit) so memory stays O(K)
        k_limit = offset + limit
        heap: list[tuple[Any, int, dict[str, Any]]] = []
        matched = 0
        seq = 0
        exact = True
        for batch in scanner.to_batches():
            for raw_row in batch.to_pylist():
                row = clean_record(raw_row)
                if row_predicate is not None and not row_predicate(row):
                    continue
                matched += 1
                raw_sort_val = row.get(sort_by)
                if sort_desc:
                    sort_key = _NegSortKey(raw_sort_val)
                else:
                    sort_key = _AscSortKey(raw_sort_val)
                seq += 1
                entry = (sort_key, -seq, row)
                if len(heap) < k_limit:
                    heapq.heappush(heap, entry)
                elif entry > heap[0]:
                    heapq.heapreplace(heap, entry)
            if max_scan_matches is not None and matched >= max_scan_matches:
                exact = False
                break

        # heapq holds the *largest* elements under `<`! Wait: for ascending sort, we want the *smallest* K items.
        # `_AscSortKey` and `_NegSortKey` invert comparison so min-heap root is the *worst* item in top-K.
        ordered = [item[2] for item in sorted(heap, reverse=True)]
        return ordered[offset : offset + limit], matched, exact

    def find_matches(
        self,
        *,
        columns: list[str],
        filter_expr: Optional[pc.Expression] = None,
        row_predicate: Optional[Callable[[dict[str, Any]], bool]] = None,
        limit: Optional[int] = None,
    ) -> list[dict[str, Any]]:
        """Stream matching records without loading full partitions."""
        files = self.parquet_files()
        if not files:
            return []
        avail = self.available_columns()
        selected = [c for c in columns if c in avail]
        if not selected:
            return []
        try:
            dataset = self._build_dataset()
            if dataset is None:
                return []
            scanner = dataset.scanner(columns=selected, filter=filter_expr, batch_size=32_768)
            results: list[dict[str, Any]] = []
            for batch in scanner.to_batches():
                for raw_row in batch.to_pylist():
                    row = clean_record(raw_row)
                    if row_predicate is not None and not row_predicate(row):
                        continue
                    results.append(row)
                    if limit is not None and len(results) >= limit:
                        return results
            return results
        except (OSError, pa.ArrowException) as exc:
            logger.exception("Failed scanning analytical Parquet dataset")
            raise TenderGuardException(
                message="Analytical dataset could not be read",
                code="DATA_SOURCE_UNAVAILABLE",
                status_code=503,
            ) from exc


class _AscSortKey:
    """Wrapper so a Python min-heap of size K keeps the K *smallest* items (worst = largest = root)."""

    __slots__ = ("val",)

    def __init__(self, val: Any) -> None:
        self.val = val

    def _norm(self) -> tuple[int, Any]:
        if self.val is None:
            return (1, "")
        if isinstance(self.val, (int, float)):
            return (0, float(self.val))
        return (0, str(self.val).lower())

    def __lt__(self, other: "_AscSortKey") -> bool:
        # Inverted so heapq (min-heap) pops the *largest* value when keeping K smallest
        a = self._norm()
        b = other._norm()
        if a[0] != b[0]:
            return a[0] > b[0]
        return a[1] > b[1]

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _AscSortKey):
            return NotImplemented
        return self._norm() == other._norm()


class _NegSortKey:
    """Wrapper so a Python min-heap of size K keeps the K *largest* items (worst = smallest = root)."""

    __slots__ = ("val",)

    def __init__(self, val: Any) -> None:
        self.val = val

    def _norm(self) -> tuple[int, Any]:
        if self.val is None:
            return (0, "")
        if isinstance(self.val, (int, float)):
            return (1, float(self.val))
        return (1, str(self.val).lower())

    def __lt__(self, other: "_NegSortKey") -> bool:
        # Normal order so heapq (min-heap) pops the *smallest* (or None) value when keeping K largest
        a = self._norm()
        b = other._norm()
        if a[0] != b[0]:
            return a[0] < b[0]
        return a[1] < b[1]

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _NegSortKey):
            return NotImplemented
        return self._norm() == other._norm()


def query_company_sqlite_by_cin(db_path: Path, cin: str) -> Optional[dict[str, Any]]:
    """Fast indexed CIN lookup against Stage 3 `_company_index.sqlite` when available."""
    if not db_path.exists():
        return None
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                "SELECT cin_normalized, company_name_raw, company_name_match_key, "
                "registered_state_clean, registered_office_address_clean "
                "FROM companies WHERE cin_normalized = ? LIMIT 1",
                (cin.strip().upper(),),
            ).fetchone()
            return clean_record(dict(row)) if row else None
        finally:
            conn.close()
    except sqlite3.Error:
        return None


def read_json_safe(path: Path) -> Optional[dict[str, Any]]:
    """Load JSON metadata safely without raising on missing or corrupt files."""
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
