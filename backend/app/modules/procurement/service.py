# Owner: Vishal | Module: Procurement API
"""Service layer for Stage 4 historical tenders, awards, participants, and data availability/stats."""

from __future__ import annotations

import json
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.bidder.models import Bid
from app.modules.company.service import DataUnavailableException
from app.modules.procurement.repository import (
    AwardRepository,
    DataMetadataRepository,
    ProcurementTenderRepository,
)
from app.modules.procurement.schemas import (
    APIHealth,
    AwardDetail,
    AwardSummary,
    DataAvailability,
    DatasetStat,
    DataSourceStatus,
    DataStatistics,
    TenderDetail,
    TenderParticipant,
    TenderParticipantsResponse,
    TenderSummary,
)
from app.shared.exceptions import BadRequestException, NotFoundException
from app.shared.schemas import PaginatedResponse


def _parse_json_dict(raw: Any) -> Optional[dict[str, Any]]:
    if raw is None:
        return None
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {"value": parsed}
        except Exception:
            return {"raw": raw}
    return None


def _to_int_or_none(val: Any) -> Optional[int]:
    if val is None:
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def _to_tender_summary(row: dict[str, Any]) -> TenderSummary:
    return TenderSummary(
        internal_id=str(row.get("internal_id") or ""),
        tender_id=row.get("tender_id"),
        reference_number=row.get("tender_reference_number") or row.get("reference_number"),
        title=row.get("title_clean") or row.get("tender_title") or row.get("title_raw"),
        organisation_name=row.get("organisation_name") or row.get("organisation_name_clean"),
        location=row.get("location"),
        tender_category=row.get("tender_category"),
        status=row.get("status_clean"),
        published_date=row.get("e_published_date_iso_listing"),
        closing_date=row.get("bid_submission_closing_date_iso"),
        emd_amount=row.get("emd_amount"),
        emd_currency=row.get("emd_currency"),
        has_tender_details=bool(row.get("has_tender_details", False)),
    )


def _to_award_summary(row: dict[str, Any]) -> AwardSummary:
    return AwardSummary(
        internal_id=str(row.get("internal_id") or ""),
        tender_id=row.get("tender_id"),
        tender_ref_no=row.get("tender_ref_no") or row.get("ref_no"),
        title=row.get("title_clean") or row.get("title_raw"),
        organisation_name=row.get("organisation_name") or row.get("org_name_clean"),
        tender_type=row.get("tender_type"),
        contract_date=row.get("contract_date_iso"),
        aoc_date=row.get("aoc_date_iso"),
        contract_value_amount=row.get("contract_value_amount"),
        contract_value_raw=row.get("contract_value_raw"),
        number_of_bids_received=_to_int_or_none(row.get("number_of_bids_received")),
        selected_bidder_name=row.get("selected_bidder_name_clean") or row.get("selected_bidder_name_raw"),
        matched_cin=row.get("matched_cin"),
        resolution_status=row.get("resolution_status"),
        matched_tender_listing=row.get("matched_tender_listing"),
    )


class ProcurementService:
    """Business logic for Stage 4 procurement tenders, awards, participants, and metadata."""

    def __init__(
        self,
        tender_repo: Optional[ProcurementTenderRepository] = None,
        award_repo: Optional[AwardRepository] = None,
        meta_repo: Optional[DataMetadataRepository] = None,
    ) -> None:
        self.tender_repo = tender_repo or ProcurementTenderRepository()
        self.award_repo = award_repo or AwardRepository()
        self.meta_repo = meta_repo or DataMetadataRepository()

    def list_tenders(
        self,
        *,
        page: int,
        page_size: int,
        search: Optional[str] = None,
        tender_id: Optional[str] = None,
        organisation: Optional[str] = None,
        state: Optional[str] = None,
        status: Optional[str] = None,
        published_from: Optional[str] = None,
        published_to: Optional[str] = None,
        sort_by: Optional[str] = None,
        sort_order: str = "desc",
    ) -> PaginatedResponse[TenderSummary]:
        if sort_order.lower() not in {"asc", "desc"}:
            raise BadRequestException("sort_order must be 'asc' or 'desc'")
        if published_from and published_to and published_from > published_to:
            raise BadRequestException("published_from cannot be after published_to")
        if not self.tender_repo.is_available():
            raise DataUnavailableException("Integrated tenders dataset is not currently available")

        offset = (page - 1) * page_size
        rows, total = self.tender_repo.list_tenders(
            offset=offset,
            limit=page_size,
            search=search,
            tender_id=tender_id,
            organisation=organisation,
            state=state,
            status=status,
            published_from=published_from,
            published_to=published_to,
            sort_by=sort_by,
            sort_order=sort_order,
        )
        return PaginatedResponse(
            items=[_to_tender_summary(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_tender(self, tender_id: str) -> TenderDetail:
        if not self.tender_repo.is_available():
            raise DataUnavailableException("Integrated tenders dataset is not currently available")
        cleaned = tender_id.strip()
        if not cleaned or len(cleaned) > 128:
            raise BadRequestException("Invalid tender identifier")
        row = self.tender_repo.get_tender(cleaned)
        if not row:
            raise NotFoundException(f"Historical tender '{cleaned}' was not found")

        summary = _to_tender_summary(row)
        return TenderDetail(
            **summary.model_dump(),
            tender_type=row.get("tender_type"),
            product_category=row.get("product_category"),
            product_sub_category=row.get("product_sub_category"),
            work_description=row.get("work_description"),
            organisation_type=row.get("organisation_type"),
            authority_name=row.get("authority_name"),
            authority_address=row.get("authority_address"),
            tender_fee_amount=row.get("tender_fee_amount"),
            tender_fee_currency=row.get("tender_fee_currency"),
            bid_submission_start=row.get("bid_submission_start_iso"),
            bid_submission_end=row.get("bid_submission_end_iso"),
            bid_opening_date=row.get("bid_opening_date_iso"),
            detail_url=row.get("detail_url"),
            tender_id_conflict=bool(row.get("tender_id_conflict", False)),
            is_quarantined=bool(row.get("is_quarantined_listing", False)),
        )

    def list_tender_awards(
        self, tender_id: str, page: int, page_size: int
    ) -> PaginatedResponse[AwardSummary]:
        if not self.award_repo.is_available():
            raise DataUnavailableException("Award records dataset is not currently available")
        cleaned = tender_id.strip()
        if not cleaned or len(cleaned) > 128:
            raise BadRequestException("Invalid tender identifier")
        offset = (page - 1) * page_size
        rows, total = self.award_repo.list_awards(
            tender_id=cleaned,
            offset=offset,
            limit=page_size,
            sort_by="contract_date",
            sort_order="desc",
        )
        if total == 0 and offset == 0 and self.tender_repo.is_available() and not self.tender_repo.get_tender(cleaned):
            raise NotFoundException(f"Tender '{cleaned}' was not found")
        return PaginatedResponse(
            items=[_to_award_summary(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_tender_participants(
        self, tender_id: str, db: Optional[Session] = None
    ) -> TenderParticipantsResponse:
        cleaned = tender_id.strip()
        if not cleaned or len(cleaned) > 128:
            raise BadRequestException("Invalid tender identifier")

        known_participants: list[TenderParticipant] = []
        if db is not None:
            try:
                tender_uuid = UUID(cleaned)
                db_bids = db.query(Bid).filter(Bid.tender_id == tender_uuid).all()
                for b in db_bids:
                    known_participants.append(
                        TenderParticipant(
                            bidder_id=str(b.company_id),
                            participant_role="known_operational_bidder",
                            contract_value_amount=float(b.bid_amount),
                            contract_date=b.submitted_at.isoformat() if b.submitted_at else None,
                            source_record_id=str(b.id),
                            data_source="postgresql:bids",
                        )
                    )
            except ValueError:
                pass

        part_rows = self.award_repo.get_participations_for_tender(cleaned, limit=200)
        award_rows = self.award_repo.get_awards_for_tender(cleaned, limit=200)

        if not known_participants and not part_rows and not award_rows:
            has_any_data = self.award_repo.is_available() or self.tender_repo.is_available()
            if not has_any_data:
                raise DataUnavailableException("Procurement datasets are not currently available")
            if self.tender_repo.is_available() and not self.tender_repo.get_tender(cleaned):
                raise NotFoundException(f"Tender '{cleaned}' was not found")

        selected_winners = [
            TenderParticipant(
                bidder_id=str(
                    r.get("matched_cin")
                    or r.get("selected_bidder_match_key")
                    or r.get("selected_bidder_name_clean")
                    or r.get("internal_id")
                ),
                display_name=r.get("selected_bidder_name_clean") or r.get("selected_bidder_name_raw"),
                matched_cin=r.get("matched_cin"),
                participant_role="selected_winning_bidder",
                resolution_status=r.get("resolution_status"),
                contract_value_amount=r.get("contract_value_amount"),
                contract_date=r.get("contract_date_iso") or r.get("aoc_date_iso"),
                source_record_id=r.get("internal_id"),
                data_source="stage3_parquet:bidder_participation",
            )
            for r in part_rows
        ]
        awarded_entities = [
            TenderParticipant(
                bidder_id=str(
                    r.get("matched_cin")
                    or r.get("selected_bidder_name_clean")
                    or r.get("selected_bidder_name_raw")
                    or r.get("internal_id")
                ),
                display_name=r.get("selected_bidder_name_clean") or r.get("selected_bidder_name_raw"),
                matched_cin=r.get("matched_cin"),
                participant_role="awarded_entity",
                resolution_status=r.get("resolution_status"),
                contract_value_amount=r.get("contract_value_amount"),
                contract_date=r.get("contract_date_iso") or r.get("aoc_date_iso"),
                source_record_id=r.get("internal_id"),
                data_source="stage3_parquet:award_records",
            )
            for r in award_rows
        ]

        return TenderParticipantsResponse(
            tender_id=cleaned,
            known_participants=known_participants,
            selected_winning_bidders=selected_winners,
            awarded_entities=awarded_entities,
            total_observed=len(known_participants) + len(selected_winners) + len(awarded_entities),
        )

    def list_awards(
        self,
        *,
        page: int,
        page_size: int,
        search: Optional[str] = None,
        tender_id: Optional[str] = None,
        organisation: Optional[str] = None,
        bidder_id: Optional[str] = None,
        resolution_status: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        sort_by: Optional[str] = None,
        sort_order: str = "desc",
    ) -> PaginatedResponse[AwardSummary]:
        if sort_order.lower() not in {"asc", "desc"}:
            raise BadRequestException("sort_order must be 'asc' or 'desc'")
        if date_from and date_to and date_from > date_to:
            raise BadRequestException("date_from cannot be after date_to")
        if not self.award_repo.is_available():
            raise DataUnavailableException("Award records dataset is not currently available")
        offset = (page - 1) * page_size
        rows, total = self.award_repo.list_awards(
            offset=offset,
            limit=page_size,
            search=search,
            tender_id=tender_id,
            organisation=organisation,
            bidder_id=bidder_id,
            resolution_status=resolution_status,
            date_from=date_from,
            date_to=date_to,
            sort_by=sort_by,
            sort_order=sort_order,
        )
        return PaginatedResponse(
            items=[_to_award_summary(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_award(self, award_id: str) -> AwardDetail:
        if not self.award_repo.is_available():
            raise DataUnavailableException("Award records dataset is not currently available")
        cleaned = award_id.strip()
        if not cleaned or len(cleaned) > 128:
            raise BadRequestException("Invalid award identifier")
        row = self.award_repo.get_award(cleaned)
        if not row:
            raise NotFoundException(f"Award record '{cleaned}' was not found")

        summary = _to_award_summary(row)
        return AwardDetail(
            **summary.model_dump(),
            tender_description=row.get("tender_description"),
            published_date=row.get("published_date_iso"),
            award_published_date=row.get("award_published_date_iso"),
            completion_period_raw=row.get("completion_period_raw"),
            selected_bidder_match_key=row.get("selected_bidder_match_key"),
            selected_bidder_address=row.get("selected_bidder_address"),
            matched_company_name=row.get("matched_company_name_raw"),
            match_method=row.get("match_method"),
            match_confidence=row.get("match_confidence"),
            match_evidence=_parse_json_dict(row.get("match_evidence")),
            detail_url=row.get("detail_url"),
        )

    def _check_postgres(self, db: Optional[Session]) -> bool:
        if db is None:
            return False
        try:
            db.execute(text("SELECT 1"))
            return True
        except Exception:
            return False

    def get_availability(self, db: Optional[Session] = None) -> DataAvailability:
        pg_ok = self._check_postgres(db)
        inv = self.meta_repo.get_source_inventory()
        sources = [
            DataSourceStatus(
                name="postgresql_operational",
                layer="postgresql",
                available=pg_ok,
                detail="Operational application tables" if pg_ok else "Database unavailable",
            )
        ]
        for item in inv:
            sources.append(
                DataSourceStatus(
                    name=item["name"],
                    layer=item["layer"],
                    available=item["available"],
                    record_count=item["record_count"],
                    part_count=item["part_count"],
                    detail="Ready" if item["available"] else "Parquet dataset missing",
                )
            )
        analytical_ok = any(s.available and s.layer != "postgresql" for s in sources)
        return DataAvailability(
            overall_ready=pg_ok and analytical_ok,
            postgresql_available=pg_ok,
            sources=sources,
        )

    def get_statistics(self) -> DataStatistics:
        reports = self.meta_repo.read_cached_reports()
        qr = reports.get("quality_report") or {}
        integ = reports.get("integration_report") or qr.get("integration") or {}
        acq = reports.get("acquisition_report") or qr.get("acquisition") or {}

        inv = self.meta_repo.get_source_inventory()
        datasets = [
            DatasetStat(
                name=item["name"],
                layer=item["layer"],
                record_count=int(item["record_count"] or 0),
                part_count=item["part_count"],
                available=item["available"],
            )
            for item in inv
        ]

        total_acq_rows = 0
        for asset in (acq.get("assets") or {}).values():
            for cnt in (asset.get("extracted_row_counts") or {}).values():
                total_acq_rows += int(cnt)

        return DataStatistics(
            data_version=self.meta_repo.paths.feature_version,
            acquisition_status=str(acq.get("overall_status") or ("available" if any(d.available for d in datasets) else "unavailable")),
            last_processed_at=qr.get("generated_at") or acq.get("generated_at"),
            total_source_rows_acquired=total_acq_rows or None,
            datasets=datasets,
            entity_resolution_summary={
                str(k): int(v) for k, v in (integ.get("entity_resolution_summary") or {}).items()
            },
            ml_readiness_summary=qr.get("ml_readiness") or {},
        )

    def get_api_health(self, db: Optional[Session] = None) -> APIHealth:
        pg_ok = self._check_postgres(db)
        inv = self.meta_repo.get_source_inventory()
        analytical_ok = any(item["available"] for item in inv)
        return APIHealth(
            status="healthy" if (pg_ok or analytical_ok) else "degraded",
            postgresql_connected=pg_ok,
            analytical_data_ready=analytical_ok,
            feature_version=self.meta_repo.paths.feature_version,
        )
