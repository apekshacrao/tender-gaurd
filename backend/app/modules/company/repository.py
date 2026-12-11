# Owner: Vishal | Module: Company Registry API
"""Parquet + optional SQLite-indexed repository for Stage 3 MCA company profiles."""

from __future__ import annotations

from typing import Any, Optional

import pyarrow.compute as pc

from app.modules.procurement.parquet_store import (
    AnalyticalDataPaths,
    ParquetDatasetReader,
    query_company_sqlite_by_cin,
)

_SUMMARY_COLUMNS = [
    "cin_normalized",
    "company_name_raw",
    "company_name_clean",
    "company_status",
    "registered_state_clean",
    "date_of_registration_iso",
    "authorized_cap_num",
    "paidup_capital_num",
]

_DETAIL_COLUMNS = _SUMMARY_COLUMNS + [
    "company_name_match_key",
    "registered_office_address_clean",
]

_SORT_FIELD_MAP = {
    "company_id": "cin_normalized",
    "company_name": "company_name_clean",
    "date_of_registration": "date_of_registration_iso",
    "authorized_capital": "authorized_cap_num",
    "paidup_capital": "paidup_capital_num",
    "registered_state": "registered_state_clean",
}


class CompanyProfileRepository:
    """Read-only repository over Stage 3 `company_profiles` Parquet parts (never exposes raw email PII)."""

    def __init__(self, paths: Optional[AnalyticalDataPaths] = None) -> None:
        self.paths = paths or AnalyticalDataPaths.from_settings()
        self.reader = ParquetDatasetReader(self.paths.company_profiles_dir)

    def is_available(self) -> bool:
        return self.reader.is_available() or self.paths.company_index_sqlite.exists()

    def total_rows(self) -> int:
        return self.reader.total_rows()

    def part_count(self) -> int:
        return len(self.reader.parquet_files())

    def list_companies(
        self,
        *,
        offset: int,
        limit: int,
        search: Optional[str] = None,
        state: Optional[str] = None,
        company_status: Optional[str] = None,
        sort_by: Optional[str] = None,
        sort_order: str = "asc",
    ) -> tuple[list[dict[str, Any]], int]:
        sort_col = _SORT_FIELD_MAP.get(sort_by or "")
        sort_desc = sort_order.lower() == "desc"

        q_norm = search.strip().lower() if search and search.strip() else None
        state_norm = state.strip().lower() if state and state.strip() else None
        status_norm = company_status.strip().lower() if company_status and company_status.strip() else None

        filter_expr = None
        if q_norm and len(q_norm) == 21 and q_norm[0] in {"u", "l"}:
            filter_expr = pc.field("cin_normalized") == q_norm.upper()

        def _predicate(row: dict[str, Any]) -> bool:
            if q_norm:
                cin = str(row.get("cin_normalized") or "").lower()
                name_c = str(row.get("company_name_clean") or "").lower()
                name_r = str(row.get("company_name_raw") or "").lower()
                if q_norm not in cin and q_norm not in name_c and q_norm not in name_r:
                    return False
            if state_norm:
                st = str(row.get("registered_state_clean") or "").lower()
                if state_norm not in st:
                    return False
            if status_norm:
                cst = str(row.get("company_status") or "").lower()
                if status_norm != cst:
                    return False
            return True

        has_predicate = any([q_norm and filter_expr is None, state_norm, status_norm])
        items, total, _ = self.reader.query_page(
            columns=_SUMMARY_COLUMNS,
            filter_expr=filter_expr,
            row_predicate=_predicate if has_predicate else None,
            offset=offset,
            limit=limit,
            sort_by=sort_col,
            sort_desc=sort_desc,
        )
        return items, total

    def get_company_by_cin(self, company_id: str) -> Optional[dict[str, Any]]:
        cin_upper = company_id.strip().upper()
        if not cin_upper:
            return None

        if self.reader.is_available():
            matches = self.reader.find_matches(
                columns=_DETAIL_COLUMNS,
                filter_expr=pc.field("cin_normalized") == cin_upper,
                limit=1,
            )
            if matches:
                return matches[0]

        sqlite_hit = query_company_sqlite_by_cin(self.paths.company_index_sqlite, cin_upper)
        return sqlite_hit
