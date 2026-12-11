# Owner: Vishal | Module: Bidder Analytical API
"""Parquet-backed analytical repositories for Stage 3 bidders, participations, awards, relationships, and features."""

from __future__ import annotations

import json
from typing import Any, Optional

import pyarrow.compute as pc

from app.modules.procurement.parquet_store import (
    AnalyticalDataPaths,
    ParquetDatasetReader,
    read_json_safe,
)

_BIDDER_SUMMARY_COLS = [
    "bidder_entity_key",
    "matched_cin",
    "bidder_display_name",
    "awards_received_count",
    "observed_tenders_count",
    "unique_organisations_count",
    "total_awarded_value",
    "first_award_date_iso",
    "last_award_date_iso",
]

_BIDDER_ALL_FEATURE_COLS = _BIDDER_SUMMARY_COLS + [
    "historical_award_rate",
    "unique_categories_count",
    "avg_contract_value",
    "median_contract_value",
    "recent_awards_count",
    "source_record_count",
    "max_org_award_count",
    "top_org_award_share",
    "max_consecutive_org_wins",
    "low_bid_count_awards",
    "low_bid_count_share",
    "single_bidder_awards",
    "org_rotation_partner_count",
    "graph_degree",
    "graph_weighted_degree",
    "graph_degree_centrality",
    "connected_component_size",
    "graph_community_id",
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
    "selected_bidder_name_clean",
    "selected_bidder_name_raw",
    "selected_bidder_match_key",
    "matched_cin",
    "resolution_status",
]

_AWARD_COLS = [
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
    "number_of_bids_received",
    "selected_bidder_name_clean",
    "selected_bidder_name_raw",
    "selected_bidder_match_key",
    "matched_cin",
    "match_method",
    "match_confidence",
    "resolution_status",
]

_REL_COLS = [
    "source_entity",
    "target_entity",
    "relationship_type",
    "confidence",
    "evidence",
    "source_record",
]

_BIDDER_SORT_MAP = {
    "bidder_id": "bidder_entity_key",
    "bidder_name": "bidder_display_name",
    "awards_received_count": "awards_received_count",
    "observed_tenders_count": "observed_tenders_count",
    "unique_organisations_count": "unique_organisations_count",
    "total_awarded_value": "total_awarded_value",
    "avg_contract_value": "avg_contract_value",
    "last_award_date": "last_award_date_iso",
}


class AnalyticalBidderRepository:
    """Read-only repository over Stage 3 bidder features, participations, awards, and relationships."""

    def __init__(self, paths: Optional[AnalyticalDataPaths] = None) -> None:
        self.paths = paths or AnalyticalDataPaths.from_settings()
        self.features_reader = ParquetDatasetReader(self.paths.bidder_features_file)
        self.participation_reader = ParquetDatasetReader(self.paths.bidder_participation_dir)
        self.awards_reader = ParquetDatasetReader(self.paths.award_records_dir)
        self.relationships_reader = ParquetDatasetReader(self.paths.relationship_edges_file)

    def features_available(self) -> bool:
        return self.features_reader.is_available()

    def relationships_available(self) -> bool:
        return self.relationships_reader.is_available()

    def list_bidders(
        self,
        *,
        offset: int,
        limit: int,
        search: Optional[str] = None,
        resolved_only: Optional[bool] = None,
        min_awards: Optional[int] = None,
        sort_by: Optional[str] = None,
        sort_order: str = "desc",
    ) -> tuple[list[dict[str, Any]], int]:
        sort_col = _BIDDER_SORT_MAP.get(sort_by or "")
        sort_desc = sort_order.lower() != "asc"

        avail = self.features_reader.available_columns()
        exprs = []
        if resolved_only is True and "matched_cin" in avail:
            if "bidder_entity_key" in avail:
                exprs.append(
                    pc.is_valid(pc.field("matched_cin"))
                    & (pc.field("bidder_entity_key") == pc.field("matched_cin"))
                )
            else:
                exprs.append(pc.is_valid(pc.field("matched_cin")))
        elif resolved_only is False and "matched_cin" in avail:
            if "bidder_entity_key" in avail:
                exprs.append(
                    pc.is_null(pc.field("matched_cin"))
                    | (pc.field("bidder_entity_key") != pc.field("matched_cin"))
                )
            else:
                exprs.append(pc.is_null(pc.field("matched_cin")))
        if min_awards is not None and "awards_received_count" in avail:
            exprs.append(pc.field("awards_received_count") >= min_awards)

        filter_expr = None
        if exprs:
            filter_expr = exprs[0]
            for e in exprs[1:]:
                filter_expr = filter_expr & e

        q_norm = search.strip().lower() if search and search.strip() else None

        def _predicate(row: dict[str, Any]) -> bool:
            if not q_norm:
                return True
            hay = " ".join(
                str(row.get(k) or "")
                for k in ("bidder_entity_key", "bidder_display_name", "matched_cin")
            ).lower()
            return q_norm in hay

        items, total, _ = self.features_reader.query_page(
            columns=_BIDDER_SUMMARY_COLS,
            filter_expr=filter_expr,
            row_predicate=_predicate if q_norm else None,
            offset=offset,
            limit=limit,
            sort_by=sort_col,
            sort_desc=sort_desc,
        )
        return items, total

    def get_bidder_feature_row(self, bidder_id: str) -> Optional[dict[str, Any]]:
        key = bidder_id.strip()
        if not key or not self.features_reader.is_available():
            return None
        avail = self.features_reader.available_columns()
        preds = []
        if "bidder_entity_key" in avail:
            preds.append(pc.field("bidder_entity_key") == key)
            if key.upper() != key:
                preds.append(pc.field("bidder_entity_key") == key.upper())
        if "matched_cin" in avail and "bidder_entity_key" in avail:
            preds.append(
                (pc.field("matched_cin") == key.upper())
                & (pc.field("bidder_entity_key") == pc.field("matched_cin"))
            )
        elif "matched_cin" in avail:
            preds.append(pc.field("matched_cin") == key.upper())
        if not preds:
            return None
        expr = preds[0]
        for p in preds[1:]:
            expr = expr | p
        hits = self.features_reader.find_matches(
            columns=_BIDDER_ALL_FEATURE_COLS,
            filter_expr=expr,
            limit=1,
        )
        return hits[0] if hits else None

    def _build_bidder_filter(
        self, avail: set[str], bidder_id: str, feature_row: Optional[dict[str, Any]]
    ) -> Optional[pc.Expression]:
        resolved_cin = feature_row.get("matched_cin") if feature_row else None
        entity_key = str(feature_row.get("bidder_entity_key") or bidder_id.strip()) if feature_row else bidder_id.strip()
        is_resolved_entity = bool(
            resolved_cin and entity_key.strip().upper() == str(resolved_cin).strip().upper()
        )

        if is_resolved_entity:
            cin_str = str(resolved_cin).strip().upper()
            if "matched_cin" in avail and "resolution_status" in avail:
                return (pc.field("matched_cin") == cin_str) & (pc.field("resolution_status") == "resolved")
            if "matched_cin" in avail:
                return pc.field("matched_cin") == cin_str

        # Unresolved or needs_review entity: match only on normalized bidder key/name, never pulling resolved CIN records
        keys = {entity_key, entity_key.upper(), bidder_id.strip(), bidder_id.strip().upper()}
        preds = []
        for k in sorted(keys):
            if "selected_bidder_match_key" in avail:
                preds.append(pc.field("selected_bidder_match_key") == k)
            if "selected_bidder_name_clean" in avail:
                preds.append(pc.field("selected_bidder_name_clean") == k)
        if not preds:
            return None
        expr = preds[0]
        for p in preds[1:]:
            expr = expr | p
        if "resolution_status" in avail:
            expr = expr & (pc.field("resolution_status") != "resolved")
        return expr

    def list_bidder_participations(
        self,
        bidder_id: str,
        feature_row: Optional[dict[str, Any]],
        *,
        offset: int,
        limit: int,
        tender_id: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        sort_by: Optional[str] = None,
        sort_order: str = "desc",
    ) -> tuple[list[dict[str, Any]], int]:
        if not self.participation_reader.is_available():
            return [], 0
        avail = self.participation_reader.available_columns()
        filter_expr = self._build_bidder_filter(avail, bidder_id, feature_row)
        if tender_id and tender_id.strip() and "tender_id" in avail:
            t_expr = pc.field("tender_id") == tender_id.strip()
            filter_expr = t_expr if filter_expr is None else (filter_expr & t_expr)

        sort_map = {
            "contract_date": "contract_date_iso",
            "aoc_date": "aoc_date_iso",
            "contract_value": "contract_value_amount",
            "tender_id": "tender_id",
        }
        sort_col = sort_map.get(sort_by or "")
        sort_desc = sort_order.lower() != "asc"

        def _pred(row: dict[str, Any]) -> bool:
            dt = row.get("contract_date_iso") or row.get("aoc_date_iso")
            if date_from and (not dt or str(dt)[:10] < date_from):
                return False
            if date_to and (not dt or str(dt)[:10] > date_to):
                return False
            return True

        has_pred = bool(date_from or date_to)
        items, total, _ = self.participation_reader.query_page(
            columns=_PARTICIPATION_COLS,
            filter_expr=filter_expr,
            row_predicate=_pred if has_pred else None,
            offset=offset,
            limit=limit,
            sort_by=sort_col,
            sort_desc=sort_desc,
        )
        return items, total

    def list_bidder_awards(
        self,
        bidder_id: str,
        feature_row: Optional[dict[str, Any]],
        *,
        offset: int,
        limit: int,
        tender_id: Optional[str] = None,
        organisation: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        sort_by: Optional[str] = None,
        sort_order: str = "desc",
    ) -> tuple[list[dict[str, Any]], int]:
        if not self.awards_reader.is_available():
            return [], 0
        avail = self.awards_reader.available_columns()
        filter_expr = self._build_bidder_filter(avail, bidder_id, feature_row)
        if tender_id and tender_id.strip() and "tender_id" in avail:
            t_expr = pc.field("tender_id") == tender_id.strip()
            filter_expr = t_expr if filter_expr is None else (filter_expr & t_expr)

        sort_map = {
            "contract_date": "contract_date_iso",
            "aoc_date": "aoc_date_iso",
            "contract_value": "contract_value_amount",
            "tender_id": "tender_id",
        }
        sort_col = sort_map.get(sort_by or "")
        sort_desc = sort_order.lower() != "asc"
        org_norm = organisation.strip().lower() if organisation and organisation.strip() else None

        def _pred(row: dict[str, Any]) -> bool:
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

        has_pred = bool(org_norm or date_from or date_to)
        items, total, _ = self.awards_reader.query_page(
            columns=_AWARD_COLS,
            filter_expr=filter_expr,
            row_predicate=_pred if has_pred else None,
            offset=offset,
            limit=limit,
            sort_by=sort_col,
            sort_desc=sort_desc,
        )
        return items, total

    def sample_bidder_award_ids(
        self,
        bidder_id: str,
        feature_row: Optional[dict[str, Any]],
        *,
        limit: int = 5,
    ) -> list[str]:
        """Short-circuiting sample lookup of tender/internal IDs using `find_matches` (avoids 4.5M-row sort/count)."""
        if not self.awards_reader.is_available() or limit <= 0:
            return []
        avail = self.awards_reader.available_columns()
        filter_expr = self._build_bidder_filter(avail, bidder_id, feature_row)
        hits = self.awards_reader.find_matches(
            columns=["tender_id", "internal_id"],
            filter_expr=filter_expr,
            limit=limit,
        )
        return [
            str(h.get("tender_id") or h.get("internal_id"))
            for h in hits
            if h.get("tender_id") or h.get("internal_id")
        ]

    def list_bidder_relationships(
        self,
        bidder_id: str,
        feature_row: Optional[dict[str, Any]],
        *,
        offset: int,
        limit: int,
        relationship_type: Optional[str] = None,
    ) -> tuple[list[dict[str, Any]], int]:
        if not self.relationships_reader.is_available():
            return [], 0
        avail = self.relationships_reader.available_columns()
        keys = {bidder_id.strip(), bidder_id.strip().upper()}
        if feature_row:
            for k in ("bidder_entity_key", "matched_cin"):
                if feature_row.get(k):
                    keys.add(str(feature_row[k]))
        preds = []
        for k in sorted(keys):
            if "source_entity" in avail:
                preds.append(pc.field("source_entity") == k)
            if "target_entity" in avail:
                preds.append(pc.field("target_entity") == k)
        if not preds:
            return [], 0
        expr = preds[0]
        for p in preds[1:]:
            expr = expr | p
        if relationship_type and relationship_type.strip() and "relationship_type" in avail:
            expr = expr & (pc.field("relationship_type") == relationship_type.strip())

        items, total, _ = self.relationships_reader.query_page(
            columns=_REL_COLS,
            filter_expr=expr,
            offset=offset,
            limit=limit,
            sort_by="confidence",
            sort_desc=True,
        )
        return items, total

    def get_feature_dictionary(self) -> list[dict[str, Any]]:
        raw = read_json_safe(self.paths.feature_dictionary_file)
        if isinstance(raw, list):
            return raw
        if self.paths.feature_dictionary_file.exists():
            try:
                parsed = json.loads(self.paths.feature_dictionary_file.read_text(encoding="utf-8"))
                if isinstance(parsed, list):
                    return parsed
            except Exception:
                return []
        return []
