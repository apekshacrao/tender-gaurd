# Owner: Vishal | Module: Procurement API
"""Column-projected PyArrow repositories for Stage 3 historical tenders, awards, and metadata."""

from __future__ import annotations

from typing import Any, Optional

import pyarrow.compute as pc

from app.modules.procurement.parquet_store import (
    AnalyticalDataPaths,
    ParquetDatasetReader,
    read_json_safe,
)

_TENDER_SUMMARY_COLS = [
    "internal_id",
    "tender_id",
    "reference_number",
    "tender_reference_number",
    "title_clean",
    "title_raw",
    "tender_title",
    "organisation_name_clean",
    "organisation_name",
    "location",
    "tender_category",
    "status_clean",
    "e_published_date_iso_listing",
    "bid_submission_closing_date_iso",
    "emd_amount",
    "emd_currency",
    "has_tender_details",
]

_TENDER_DETAIL_COLS = _TENDER_SUMMARY_COLS + [
    "tender_type",
    "product_category",
    "product_sub_category",
    "work_description",
    "organisation_type",
    "authority_name",
    "authority_address",
    "tender_fee_amount",
    "tender_fee_currency",
    "bid_submission_start_iso",
    "bid_submission_end_iso",
    "bid_opening_date_iso",
    "detail_url",
    "tender_id_conflict",
    "is_quarantined_listing",
]

_AWARD_SUMMARY_COLS = [
    "internal_id",
    "tender_id",
    "tender_ref_no",
    "ref_no",
    "title_clean",
    "title_raw",
    "organisation_name",
    "org_name_clean",
    "tender_type",
    "contract_date_iso",
    "aoc_date_iso",
    "contract_value_amount",
    "contract_value_raw",
    "number_of_bids_received",
    "selected_bidder_name_clean",
    "selected_bidder_name_raw",
    "matched_cin",
    "resolution_status",
    "matched_tender_listing",
]

_AWARD_DETAIL_COLS = _AWARD_SUMMARY_COLS + [
    "tender_description",
    "published_date_iso",
    "award_published_date_iso",
    "completion_period_raw",
    "selected_bidder_match_key",
    "selected_bidder_address",
    "matched_company_name_raw",
    "match_method",
    "match_confidence",
    "match_evidence",
    "detail_url",
]

_PARTICIPATION_COLS = [
    "internal_id",
    "tender_id",
    "org_name_clean",
    "organisation_name",
    "aoc_date_iso",
    "contract_date_iso",
    "contract_value_amount",
    "number_of_bids_received",
    "selected_bidder_name_raw",
    "selected_bidder_name_clean",
    "selected_bidder_match_key",
    "selected_bidder_address",
    "matched_cin",
    "resolution_status",
]

_TENDER_SORT_MAP = {
    "published_date": "e_published_date_iso_listing",
    "closing_date": "bid_submission_closing_date_iso",
    "emd_amount": "emd_amount",
    "title": "title_clean",
    "tender_id": "tender_id",
}

_AWARD_SORT_MAP = {
    "contract_date": "contract_date_iso",
    "aoc_date": "aoc_date_iso",
    "contract_value": "contract_value_amount",
    "bids_received": "number_of_bids_received",
    "internal_id": "internal_id",
}


class ProcurementTenderRepository:
    """Read-only repository over Stage 3 `integrated_tenders` (with `unmatched_tenders` fallback)."""

    def __init__(self, paths: Optional[AnalyticalDataPaths] = None) -> None:
        self.paths = paths or AnalyticalDataPaths.from_settings()
        self.reader = ParquetDatasetReader(self.paths.integrated_tenders_dir)
        self.unmatched_reader = ParquetDatasetReader(self.paths.unmatched_tenders_dir)

    def is_available(self) -> bool:
        return self.reader.is_available()

    def list_tenders(
        self,
        *,
        offset: int,
        limit: int,
        search: Optional[str] = None,
        tender_id: Optional[str] = None,
        organisation: Optional[str] = None,
        state: Optional[str] = None,
        status: Optional[str] = None,
        published_from: Optional[str] = None,
        published_to: Optional[str] = None,
        sort_by: Optional[str] = None,
        sort_order: str = "desc",
    ) -> tuple[list[dict[str, Any]], int]:
        sort_col = _TENDER_SORT_MAP.get(sort_by or "")
        sort_desc = sort_order.lower() != "asc"

        q_norm = search.strip().lower() if search and search.strip() else None
        tid_exact = tender_id.strip() if tender_id and tender_id.strip() else None
        org_norm = organisation.strip().lower() if organisation and organisation.strip() else None
        state_norm = state.strip().lower() if state and state.strip() else None
        status_norm = status.strip().lower() if status and status.strip() else None

        filter_expr = None
        if tid_exact:
            avail = self.reader.available_columns()
            if "tender_id" in avail:
                filter_expr = pc.field("tender_id") == tid_exact

        def _predicate(row: dict[str, Any]) -> bool:
            if q_norm:
                hay = " ".join(
                    str(row.get(k) or "")
                    for k in ("tender_id", "internal_id", "reference_number", "title_clean", "title_raw")
                ).lower()
                if q_norm not in hay:
                    return False
            if org_norm:
                org = f"{row.get('organisation_name_clean') or ''} {row.get('organisation_name') or ''}".lower()
                if org_norm not in org:
                    return False
            if state_norm:
                loc = str(row.get("location") or "").lower()
                if state_norm not in loc:
                    return False
            if status_norm:
                st = str(row.get("status_clean") or "").lower()
                if status_norm != st:
                    return False
            pub = row.get("e_published_date_iso_listing")
            if published_from and (not pub or str(pub)[:10] < published_from):
                return False
            if published_to and (not pub or str(pub)[:10] > published_to):
                return False
            return True

        has_pred = any([q_norm, org_norm, state_norm, status_norm, published_from, published_to])
        items, total, _ = self.reader.query_page(
            columns=_TENDER_SUMMARY_COLS,
            filter_expr=filter_expr,
            row_predicate=_predicate if has_pred else None,
            offset=offset,
            limit=limit,
            sort_by=sort_col,
            sort_desc=sort_desc,
        )
        return items, total

    def get_tender(self, tender_id: str) -> Optional[dict[str, Any]]:
        key = tender_id.strip()
        if not key:
            return None
        for rdr in (self.reader, self.unmatched_reader):
            if not rdr.is_available():
                continue
            avail = rdr.available_columns()
            preds = []
            if "tender_id" in avail:
                preds.append(pc.field("tender_id") == key)
            if "internal_id" in avail:
                preds.append(pc.field("internal_id") == key)
            if not preds:
                continue
            expr = preds[0] if len(preds) == 1 else (preds[0] | preds[1])
            hits = rdr.find_matches(columns=_TENDER_DETAIL_COLS, filter_expr=expr, limit=1)
            if hits:
                return hits[0]
        return None


class AwardRepository:
    """Read-only repository over Stage 3 `award_records` and `bidder_participation` Parquets."""

    def __init__(self, paths: Optional[AnalyticalDataPaths] = None) -> None:
        self.paths = paths or AnalyticalDataPaths.from_settings()
        self.awards_reader = ParquetDatasetReader(self.paths.award_records_dir)
        self.participation_reader = ParquetDatasetReader(self.paths.bidder_participation_dir)

    def is_available(self) -> bool:
        return self.awards_reader.is_available()

    def list_awards(
        self,
        *,
        offset: int,
        limit: int,
        search: Optional[str] = None,
        tender_id: Optional[str] = None,
        organisation: Optional[str] = None,
        bidder_id: Optional[str] = None,
        resolution_status: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        sort_by: Optional[str] = None,
        sort_order: str = "desc",
    ) -> tuple[list[dict[str, Any]], int]:
        sort_col = _AWARD_SORT_MAP.get(sort_by or "")
        sort_desc = sort_order.lower() != "asc"

        avail = self.awards_reader.available_columns()
        exprs = []
        if tender_id and tender_id.strip() and "tender_id" in avail:
            exprs.append(pc.field("tender_id") == tender_id.strip())
        if bidder_id and bidder_id.strip():
            bid_clean = bidder_id.strip()
            bid_exprs = []
            if "matched_cin" in avail:
                bid_exprs.append(pc.field("matched_cin") == bid_clean.upper())
            if "selected_bidder_match_key" in avail:
                bid_exprs.append(pc.field("selected_bidder_match_key") == bid_clean.upper())
            if "selected_bidder_name_clean" in avail:
                bid_exprs.append(pc.field("selected_bidder_name_clean") == bid_clean)
            if bid_exprs:
                combined = bid_exprs[0]
                for b in bid_exprs[1:]:
                    combined = combined | b
                exprs.append(combined)
        if resolution_status and resolution_status.strip() and "resolution_status" in avail:
            exprs.append(pc.field("resolution_status") == resolution_status.strip().lower())

        filter_expr = None
        if exprs:
            filter_expr = exprs[0]
            for e in exprs[1:]:
                filter_expr = filter_expr & e

        q_norm = search.strip().lower() if search and search.strip() else None
        org_norm = organisation.strip().lower() if organisation and organisation.strip() else None

        def _predicate(row: dict[str, Any]) -> bool:
            if q_norm:
                hay = " ".join(
                    str(row.get(k) or "")
                    for k in (
                        "internal_id",
                        "tender_id",
                        "title_clean",
                        "selected_bidder_name_clean",
                        "matched_cin",
                    )
                ).lower()
                if q_norm not in hay:
                    return False
            if org_norm:
                org = f"{row.get('organisation_name') or ''} {row.get('org_name_clean') or ''}".lower()
                if org_norm not in org:
                    return False
            dt = row.get("contract_date_iso") or row.get("aoc_date_iso")
            if date_from and (not dt or str(dt)[:10] < date_from):
                return False
            if date_to and (not dt or str(dt)[:10] > date_to):
                return False
            return True

        has_pred = any([q_norm, org_norm, date_from, date_to])
        items, total, _ = self.awards_reader.query_page(
            columns=_AWARD_SUMMARY_COLS,
            filter_expr=filter_expr,
            row_predicate=_predicate if has_pred else None,
            offset=offset,
            limit=limit,
            sort_by=sort_col,
            sort_desc=sort_desc,
        )
        return items, total

    def get_award(self, award_id: str) -> Optional[dict[str, Any]]:
        key = award_id.strip()
        if not key or not self.awards_reader.is_available():
            return None
        avail = self.awards_reader.available_columns()
        if "internal_id" not in avail:
            return None
        hits = self.awards_reader.find_matches(
            columns=_AWARD_DETAIL_COLS,
            filter_expr=pc.field("internal_id") == key,
            limit=1,
        )
        return hits[0] if hits else None

    def get_awards_for_tender(self, tender_id: str, limit: int = 100) -> list[dict[str, Any]]:
        key = tender_id.strip()
        if not key or not self.awards_reader.is_available():
            return []
        avail = self.awards_reader.available_columns()
        preds = []
        if "tender_id" in avail:
            preds.append(pc.field("tender_id") == key)
        if "internal_id" in avail:
            preds.append(pc.field("internal_id") == key)
        if not preds:
            return []
        expr = preds[0] if len(preds) == 1 else (preds[0] | preds[1])
        return self.awards_reader.find_matches(columns=_AWARD_SUMMARY_COLS, filter_expr=expr, limit=limit)

    def get_participations_for_tender(self, tender_id: str, limit: int = 100) -> list[dict[str, Any]]:
        key = tender_id.strip()
        if not key or not self.participation_reader.is_available():
            return []
        avail = self.participation_reader.available_columns()
        preds = []
        if "tender_id" in avail:
            preds.append(pc.field("tender_id") == key)
        if "internal_id" in avail:
            preds.append(pc.field("internal_id") == key)
        if not preds:
            return []
        expr = preds[0] if len(preds) == 1 else (preds[0] | preds[1])
        return self.participation_reader.find_matches(
            columns=_PARTICIPATION_COLS, filter_expr=expr, limit=limit
        )


class DataMetadataRepository:
    """Fast O(1) metadata repository reading Parquet footers and cached Stage 3 JSON summaries."""

    def __init__(self, paths: Optional[AnalyticalDataPaths] = None) -> None:
        self.paths = paths or AnalyticalDataPaths.from_settings()

    def get_source_inventory(self) -> list[dict[str, Any]]:
        specs = [
            ("integrated_tenders", "stage3_integrated", self.paths.integrated_tenders_dir),
            ("unmatched_tenders", "stage3_integrated", self.paths.unmatched_tenders_dir),
            ("award_records", "stage3_integrated", self.paths.award_records_dir),
            ("unmatched_awards", "stage3_integrated", self.paths.unmatched_awards_dir),
            ("bidder_participation", "stage3_integrated", self.paths.bidder_participation_dir),
            ("company_profiles", "stage3_integrated", self.paths.company_profiles_dir),
            ("bidder_features", "stage3_features", self.paths.bidder_features_file),
            ("tender_features", "stage3_features", self.paths.tender_features_file),
            ("relationship_edges", "stage3_features", self.paths.relationship_edges_file),
            ("graph_features", "stage3_features", self.paths.graph_features_file),
        ]
        results: list[dict[str, Any]] = []
        for name, layer, target in specs:
            rdr = ParquetDatasetReader(target)
            avail = rdr.is_available()
            results.append(
                {
                    "name": name,
                    "layer": layer,
                    "available": avail,
                    "record_count": rdr.total_rows() if avail else None,
                    "part_count": len(rdr.parquet_files()),
                }
            )
        return results

    def read_cached_reports(self) -> dict[str, Optional[dict[str, Any]]]:
        return {
            "quality_report": read_json_safe(self.paths.quality_report_file),
            "integration_report": read_json_safe(self.paths.integration_report_file),
            "feature_summary": read_json_safe(self.paths.feature_summary_file),
            "acquisition_report": read_json_safe(self.paths.acquisition_report_file),
        }
