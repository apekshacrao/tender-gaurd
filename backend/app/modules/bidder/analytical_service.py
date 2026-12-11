# Owner: Vishal | Module: Bidder Analytical API
"""Service layer coordinating analytical Stage 3 bidder profiles, history, relationships, and features."""

from __future__ import annotations

import json
from typing import Any, Optional

from app.modules.bidder.analytical_repository import AnalyticalBidderRepository
from app.modules.bidder.schemas import (
    BidderAward,
    BidderFeatureDetail,
    BidderFeatureDictionaryEntry,
    BidderHistory,
    BidderParticipation,
    BidderProfile,
    BidderRelationship,
    BidderSummary,
)
from app.modules.company.repository import CompanyProfileRepository
from app.modules.company.service import DataUnavailableException
from app.shared.exceptions import BadRequestException, NotFoundException
from app.shared.schemas import PaginatedResponse


def _to_int_or_none(val: Any) -> Optional[int]:
    if val is None:
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def _parse_evidence(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {"value": parsed}
        except Exception:
            return {"raw": raw}
    return {}


def _to_bidder_summary(row: dict[str, Any]) -> BidderSummary:
    entity_key = str(row.get("bidder_entity_key") or "")
    cin = row.get("matched_cin")
    if cin and entity_key.upper() == str(cin).upper():
        res_status = "resolved"
    elif cin:
        res_status = "needs_review"
    else:
        res_status = "unresolved"
    return BidderSummary(
        bidder_id=entity_key,
        bidder_display_name=row.get("bidder_display_name"),
        matched_cin=cin,
        awards_received_count=int(row.get("awards_received_count") or 0),
        observed_tenders_count=int(row.get("observed_tenders_count") or 0),
        unique_organisations_count=int(row.get("unique_organisations_count") or 0),
        total_awarded_value=row.get("total_awarded_value"),
        first_award_date=row.get("first_award_date_iso"),
        last_award_date=row.get("last_award_date_iso"),
        resolution_status=res_status,
    )


def _to_participation(row: dict[str, Any]) -> BidderParticipation:
    return BidderParticipation(
        internal_id=str(row.get("internal_id") or ""),
        tender_id=row.get("tender_id"),
        organisation_name=row.get("organisation_name") or row.get("org_name_clean"),
        aoc_date=row.get("aoc_date_iso"),
        contract_date=row.get("contract_date_iso"),
        contract_value_amount=row.get("contract_value_amount"),
        number_of_bids_received=_to_int_or_none(row.get("number_of_bids_received")),
        selected_bidder_name=row.get("selected_bidder_name_clean") or row.get("selected_bidder_name_raw"),
        matched_cin=row.get("matched_cin"),
        resolution_status=row.get("resolution_status"),
    )


def _to_award(row: dict[str, Any]) -> BidderAward:
    return BidderAward(
        internal_id=str(row.get("internal_id") or ""),
        tender_id=row.get("tender_id"),
        tender_ref_no=row.get("tender_ref_no") or row.get("ref_no"),
        title=row.get("title_clean") or row.get("title_raw"),
        organisation_name=row.get("organisation_name") or row.get("org_name_clean"),
        tender_type=row.get("tender_type"),
        contract_date=row.get("contract_date_iso"),
        aoc_date=row.get("aoc_date_iso"),
        contract_value_amount=row.get("contract_value_amount"),
        number_of_bids_received=_to_int_or_none(row.get("number_of_bids_received")),
        selected_bidder_name=row.get("selected_bidder_name_clean") or row.get("selected_bidder_name_raw"),
        matched_cin=row.get("matched_cin"),
        match_method=row.get("match_method"),
        match_confidence=row.get("match_confidence"),
        resolution_status=row.get("resolution_status"),
    )


class AnalyticalBidderService:
    """Service layer exposing Stage 3 bidder entities, history, relationships, and engineered features."""

    def __init__(
        self,
        repo: Optional[AnalyticalBidderRepository] = None,
        company_repo: Optional[CompanyProfileRepository] = None,
    ) -> None:
        self.repo = repo or AnalyticalBidderRepository()
        self.company_repo = company_repo or CompanyProfileRepository(self.repo.paths)

    def _require_bidder_row(self, bidder_id: str) -> dict[str, Any]:
        if not self.repo.features_available():
            raise DataUnavailableException("Bidder analytical feature dataset is not currently available")
        cleaned = bidder_id.strip()
        if not cleaned or len(cleaned) > 255:
            raise BadRequestException("Invalid bidder identifier")
        row = self.repo.get_bidder_feature_row(cleaned)
        if not row:
            raise NotFoundException(f"Bidder '{cleaned}' was not found")
        return row

    def list_bidders(
        self,
        *,
        page: int,
        page_size: int,
        search: Optional[str] = None,
        resolved_only: Optional[bool] = None,
        min_awards: Optional[int] = None,
        sort_by: Optional[str] = None,
        sort_order: str = "desc",
    ) -> PaginatedResponse[BidderSummary]:
        if not self.repo.features_available():
            raise DataUnavailableException("Bidder analytical feature dataset is not currently available")
        if sort_order.lower() not in {"asc", "desc"}:
            raise BadRequestException("sort_order must be 'asc' or 'desc'")
        offset = (page - 1) * page_size
        rows, total = self.repo.list_bidders(
            offset=offset,
            limit=page_size,
            search=search,
            resolved_only=resolved_only,
            min_awards=min_awards,
            sort_by=sort_by,
            sort_order=sort_order,
        )
        return PaginatedResponse(
            items=[_to_bidder_summary(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_bidder_profile(self, bidder_id: str) -> BidderProfile:
        row = self._require_bidder_row(bidder_id)
        summary = _to_bidder_summary(row)
        comp_row = None
        # Only enrich with verified MCA company profile when entity is confirmed resolved (never for needs_review)
        if summary.resolution_status == "resolved" and summary.matched_cin and self.company_repo.is_available():
            comp_row = self.company_repo.get_company_by_cin(summary.matched_cin)

        return BidderProfile(
            **summary.model_dump(),
            avg_contract_value=row.get("avg_contract_value"),
            median_contract_value=row.get("median_contract_value"),
            unique_categories_count=int(row.get("unique_categories_count") or 0),
            recent_awards_count=int(row.get("recent_awards_count") or 0),
            company_registration_status=comp_row.get("company_status") if comp_row else None,
            registered_state=comp_row.get("registered_state_clean") if comp_row else None,
            registered_office_address=comp_row.get("registered_office_address_clean") if comp_row else None,
            date_of_registration=comp_row.get("date_of_registration_iso") if comp_row else None,
            authorized_capital=comp_row.get("authorized_cap_num") if comp_row else None,
            paidup_capital=comp_row.get("paidup_capital_num") if comp_row else None,
        )

    def list_bidder_participations(
        self,
        bidder_id: str,
        *,
        page: int,
        page_size: int,
        tender_id: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        sort_by: Optional[str] = None,
        sort_order: str = "desc",
    ) -> PaginatedResponse[BidderParticipation]:
        row = self._require_bidder_row(bidder_id)
        if not self.repo.participation_reader.is_available():
            raise DataUnavailableException("Bidder participation dataset is not currently available")
        if sort_order.lower() not in {"asc", "desc"}:
            raise BadRequestException("sort_order must be 'asc' or 'desc'")
        if date_from and date_to and date_from > date_to:
            raise BadRequestException("date_from cannot be after date_to")
        offset = (page - 1) * page_size
        rows, total = self.repo.list_bidder_participations(
            bidder_id,
            row,
            offset=offset,
            limit=page_size,
            tender_id=tender_id,
            date_from=date_from,
            date_to=date_to,
            sort_by=sort_by,
            sort_order=sort_order,
        )
        return PaginatedResponse(
            items=[_to_participation(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    def list_bidder_awards(
        self,
        bidder_id: str,
        *,
        page: int,
        page_size: int,
        tender_id: Optional[str] = None,
        organisation: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        sort_by: Optional[str] = None,
        sort_order: str = "desc",
    ) -> PaginatedResponse[BidderAward]:
        row = self._require_bidder_row(bidder_id)
        if not self.repo.awards_reader.is_available():
            raise DataUnavailableException("Award records dataset is not currently available")
        if sort_order.lower() not in {"asc", "desc"}:
            raise BadRequestException("sort_order must be 'asc' or 'desc'")
        if date_from and date_to and date_from > date_to:
            raise BadRequestException("date_from cannot be after date_to")
        offset = (page - 1) * page_size
        rows, total = self.repo.list_bidder_awards(
            bidder_id,
            row,
            offset=offset,
            limit=page_size,
            tender_id=tender_id,
            organisation=organisation,
            date_from=date_from,
            date_to=date_to,
            sort_by=sort_by,
            sort_order=sort_order,
        )
        return PaginatedResponse(
            items=[_to_award(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_bidder_history(self, bidder_id: str, limit: int = 20) -> BidderHistory:
        profile = self.get_bidder_profile(bidder_id)
        row = self.repo.get_bidder_feature_row(bidder_id.strip())
        part_rows, part_total = self.repo.list_bidder_participations(
            bidder_id, row, offset=0, limit=limit, sort_by="contract_date", sort_order="desc"
        )
        award_rows, award_total = self.repo.list_bidder_awards(
            bidder_id, row, offset=0, limit=limit, sort_by="contract_date", sort_order="desc"
        )
        return BidderHistory(
            profile=profile,
            total_participations=part_total,
            total_awards=award_total,
            recent_participations=[_to_participation(r) for r in part_rows],
            recent_awards=[_to_award(r) for r in award_rows],
        )

    def list_bidder_relationships(
        self,
        bidder_id: str,
        *,
        page: int,
        page_size: int,
        relationship_type: Optional[str] = None,
    ) -> PaginatedResponse[BidderRelationship]:
        row = self._require_bidder_row(bidder_id)
        if not self.repo.relationships_available():
            raise DataUnavailableException("Relationship edges dataset is not currently available")
        offset = (page - 1) * page_size
        edges, total = self.repo.list_bidder_relationships(
            bidder_id,
            row,
            offset=offset,
            limit=page_size,
            relationship_type=relationship_type,
        )
        entity_keys = {bidder_id.strip().upper(), str(row.get("bidder_entity_key") or "").upper()}
        if row.get("matched_cin"):
            entity_keys.add(str(row["matched_cin"]).upper())

        items = []
        for e in edges:
            src = str(e.get("source_entity") or "")
            dst = str(e.get("target_entity") or "")
            related = dst if src.upper() in entity_keys else src
            items.append(
                BidderRelationship(
                    source_entity=src,
                    target_entity=dst,
                    related_entity_id=related,
                    relationship_type=str(e.get("relationship_type") or ""),
                    weight_or_confidence=float(e.get("confidence") or 0.0),
                    evidence=_parse_evidence(e.get("evidence")),
                    source_record=str(e.get("source_record") or ""),
                )
            )
        return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)

    def get_bidder_features(self, bidder_id: str) -> BidderFeatureDetail:
        row = self._require_bidder_row(bidder_id)
        excluded = {"bidder_entity_key", "matched_cin", "bidder_display_name"}
        feat_values = {k: v for k, v in row.items() if k not in excluded}
        non_null = sum(1 for v in feat_values.values() if v is not None)
        dict_rows = self.repo.get_feature_dictionary()
        dict_entries = [BidderFeatureDictionaryEntry(**d) for d in dict_rows if isinstance(d, dict)]
        return BidderFeatureDetail(
            bidder_id=str(row.get("bidder_entity_key") or bidder_id.strip()),
            feature_version=self.repo.paths.feature_version,
            matched_cin=row.get("matched_cin"),
            bidder_display_name=row.get("bidder_display_name"),
            features=feat_values,
            feature_dictionary=dict_entries,
            data_completeness={
                "total_feature_fields": len(feat_values),
                "populated_feature_fields": non_null,
                "null_feature_fields": len(feat_values) - non_null,
                "historical_award_rate_available": False,
            },
        )
