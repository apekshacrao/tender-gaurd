# Owner: Vishal | Module: Stage 4 Analytical APIs
"""Comprehensive Stage 4 tests using synthetic Parquet fixtures and an isolated SQLite DB."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.auth.models import User  # noqa: F401
from app.database.base import Base
from app.main import create_app
from app.modules.bidder.dependencies import get_analytical_data_paths
from app.modules.bidder.models import Bid, Company
from app.modules.procurement.parquet_store import AnalyticalDataPaths, ParquetDatasetReader
from app.modules.tender.models import Tender


def _write_pq(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), path)


def _seed_synthetic_stage3_tree(data_root: Path) -> AnalyticalDataPaths:
    paths = AnalyticalDataPaths(data_root=data_root, feature_version="v1")

    _write_pq(
        pd.DataFrame(
            [
                {
                    "cin_normalized": "U11111KA2020PTC000001",
                    "company_name_raw": "Alpha Infra Private Limited",
                    "company_name_clean": "Alpha Infra Private Limited",
                    "company_name_match_key": "ALPHA INFRA PRIVATE LIMITED",
                    "company_status": "Active",
                    "date_of_registration_iso": "2020-02-15",
                    "registered_state_clean": "Karnataka",
                    "authorized_cap_num": 5000000.0,
                    "paidup_capital_num": 2500000.0,
                    "registered_office_address_clean": "Plot 42 Electronics City Bengaluru",
                    "email_clean": "secret-private-email@alphainfra.example",
                },
                {
                    "cin_normalized": "U22222MH2019PTC000002",
                    "company_name_raw": "Beta Logistics Limited",
                    "company_name_clean": "Beta Logistics Limited",
                    "company_name_match_key": "BETA LOGISTICS LIMITED",
                    "company_status": "Active",
                    "date_of_registration_iso": "2019-06-01",
                    "registered_state_clean": "Maharashtra",
                    "authorized_cap_num": 1000000.0,
                    "paidup_capital_num": 500000.0,
                    "registered_office_address_clean": "14 Nariman Point Mumbai",
                    "email_clean": "contact@betalogistics.example",
                },
            ]
        ),
        paths.company_profiles_dir / "part_000001.parquet",
    )

    _write_pq(
        pd.DataFrame(
            [
                {
                    "internal_id": "T-INT-1",
                    "tender_id": "2025_KARNATAKA_1001",
                    "reference_number": "REF-1001",
                    "tender_reference_number": "REF-1001",
                    "title_clean": "Smart Road Upgrade Phase 1",
                    "title_raw": "Smart Road Upgrade Phase 1",
                    "tender_title": "Smart Road Upgrade Phase 1",
                    "organisation_name_clean": "Public Works Department Karnataka",
                    "organisation_name": "Public Works Department Karnataka",
                    "location": "Bengaluru",
                    "tender_category": "Works",
                    "tender_type": "Open Tender",
                    "product_category": "Civil Works",
                    "product_sub_category": "Roads",
                    "work_description": "Asphalt road resurfacing",
                    "organisation_type": "State Govt",
                    "authority_name": "Chief Engineer",
                    "authority_address": "KR Circle Bengaluru",
                    "status_clean": "Closed",
                    "e_published_date_iso_listing": "2025-01-05T00:00:00+00:00",
                    "bid_submission_closing_date_iso": "2025-01-25T00:00:00+00:00",
                    "bid_submission_start_iso": "2025-01-06T00:00:00+00:00",
                    "bid_submission_end_iso": "2025-01-25T00:00:00+00:00",
                    "bid_opening_date_iso": "2025-01-26T00:00:00+00:00",
                    "emd_amount": 50000.0,
                    "emd_currency": "INR",
                    "tender_fee_amount": 2500.0,
                    "tender_fee_currency": "INR",
                    "detail_url": "https://etenders.example/1001",
                    "has_tender_details": True,
                    "tender_id_conflict": False,
                    "is_quarantined_listing": False,
                },
                {
                    "internal_id": "T-INT-2",
                    "tender_id": "2025_MH_2002",
                    "reference_number": "REF-2002",
                    "tender_reference_number": "REF-2002",
                    "title_clean": "Hospital Medical Gases Supply",
                    "title_raw": "Hospital Medical Gases Supply",
                    "tender_title": "Hospital Medical Gases Supply",
                    "organisation_name_clean": "Health Department Maharashtra",
                    "organisation_name": "Health Department Maharashtra",
                    "location": "Pune",
                    "tender_category": "Goods",
                    "tender_type": "Limited Tender",
                    "product_category": "Medical Equipment",
                    "product_sub_category": None,
                    "work_description": "Medical oxygen manifold",
                    "organisation_type": "State Govt",
                    "authority_name": None,
                    "authority_address": None,
                    "status_clean": "Published",
                    "e_published_date_iso_listing": "2025-02-10T00:00:00+00:00",
                    "bid_submission_closing_date_iso": "2025-02-28T00:00:00+00:00",
                    "bid_submission_start_iso": "2025-02-11T00:00:00+00:00",
                    "bid_submission_end_iso": "2025-02-28T00:00:00+00:00",
                    "bid_opening_date_iso": "2025-03-01T00:00:00+00:00",
                    "emd_amount": 10000.0,
                    "emd_currency": "INR",
                    "tender_fee_amount": 1000.0,
                    "tender_fee_currency": "INR",
                    "detail_url": "https://etenders.example/2002",
                    "has_tender_details": True,
                    "tender_id_conflict": False,
                    "is_quarantined_listing": False,
                },
            ]
        ),
        paths.integrated_tenders_dir / "part_000001.parquet",
    )

    _write_pq(
        pd.DataFrame(
            [
                {
                    "internal_id": "A-INT-1",
                    "tender_id": "2025_KARNATAKA_1001",
                    "tender_ref_no": "REF-1001",
                    "ref_no": "REF-1001",
                    "title_clean": "Smart Road Upgrade Phase 1",
                    "title_raw": "Smart Road Upgrade Phase 1",
                    "organisation_name": "Public Works Department Karnataka",
                    "org_name_clean": "Public Works Department Karnataka",
                    "tender_type": "Open Tender",
                    "tender_description": "Resurfacing contract award",
                    "published_date_iso": "2025-01-05T00:00:00+00:00",
                    "contract_date_iso": "2025-02-05T00:00:00+00:00",
                    "aoc_date_iso": "2025-02-06T00:00:00+00:00",
                    "award_published_date_iso": "2025-02-07T00:00:00+00:00",
                    "contract_value_amount": 1200000.0,
                    "contract_value_raw": "1200000",
                    "number_of_bids_received": 2.0,
                    "completion_period_raw": "90",
                    "selected_bidder_name_raw": "Alpha Infra Pvt Ltd",
                    "selected_bidder_name_clean": "Alpha Infra Pvt Ltd",
                    "selected_bidder_match_key": "ALPHA INFRA PRIVATE LIMITED",
                    "selected_bidder_address": "Bengaluru",
                    "matched_cin": "U11111KA2020PTC000001",
                    "matched_company_name_raw": "Alpha Infra Private Limited",
                    "match_method": "exact_normalized_name",
                    "match_confidence": 0.94,
                    "resolution_status": "resolved",
                    "match_evidence": json.dumps({"state_match": True}),
                    "matched_tender_listing": True,
                    "detail_url": "https://etenders.example/aoc/1",
                },
                {
                    "internal_id": "A-INT-2",
                    "tender_id": "2025_MH_2002",
                    "tender_ref_no": "REF-2002",
                    "ref_no": "REF-2002",
                    "title_clean": "Hospital Medical Gases Supply",
                    "title_raw": "Hospital Medical Gases Supply",
                    "organisation_name": "Health Department Maharashtra",
                    "org_name_clean": "Health Department Maharashtra",
                    "tender_type": "Limited Tender",
                    "tender_description": "Oxygen pipeline installation",
                    "published_date_iso": "2025-02-10T00:00:00+00:00",
                    "contract_date_iso": "2025-03-05T00:00:00+00:00",
                    "aoc_date_iso": "2025-03-06T00:00:00+00:00",
                    "award_published_date_iso": "2025-03-07T00:00:00+00:00",
                    "contract_value_amount": 300000.0,
                    "contract_value_raw": "300000",
                    "number_of_bids_received": 5.0,
                    "completion_period_raw": "30",
                    "selected_bidder_name_raw": "Sole Proprietor XYZ",
                    "selected_bidder_name_clean": "Sole Proprietor XYZ",
                    "selected_bidder_match_key": "SOLE PROPRIETOR XYZ",
                    "selected_bidder_address": "Pune",
                    "matched_cin": None,
                    "matched_company_name_raw": None,
                    "match_method": "none",
                    "match_confidence": 0.0,
                    "resolution_status": "unresolved",
                    "match_evidence": json.dumps({"reason": "no_matching_company_candidate"}),
                    "matched_tender_listing": True,
                    "detail_url": "https://etenders.example/aoc/2",
                },
            ]
        ),
        paths.award_records_dir / "part_000001.parquet",
    )

    _write_pq(
        pd.DataFrame(
            [
                {
                    "internal_id": "A-INT-1",
                    "tender_id": "2025_KARNATAKA_1001",
                    "org_name_clean": "Public Works Department Karnataka",
                    "organisation_name": "Public Works Department Karnataka",
                    "aoc_date_iso": "2025-02-06T00:00:00+00:00",
                    "contract_date_iso": "2025-02-05T00:00:00+00:00",
                    "contract_value_amount": 1200000.0,
                    "number_of_bids_received": 2.0,
                    "selected_bidder_name_raw": "Alpha Infra Pvt Ltd",
                    "selected_bidder_name_clean": "Alpha Infra Pvt Ltd",
                    "selected_bidder_match_key": "ALPHA INFRA PRIVATE LIMITED",
                    "selected_bidder_address": "Bengaluru",
                    "matched_cin": "U11111KA2020PTC000001",
                    "resolution_status": "resolved",
                },
                {
                    "internal_id": "A-INT-2",
                    "tender_id": "2025_MH_2002",
                    "org_name_clean": "Health Department Maharashtra",
                    "organisation_name": "Health Department Maharashtra",
                    "aoc_date_iso": "2025-03-06T00:00:00+00:00",
                    "contract_date_iso": "2025-03-05T00:00:00+00:00",
                    "contract_value_amount": 300000.0,
                    "number_of_bids_received": 5.0,
                    "selected_bidder_name_raw": "Sole Proprietor XYZ",
                    "selected_bidder_name_clean": "Sole Proprietor XYZ",
                    "selected_bidder_match_key": "SOLE PROPRIETOR XYZ",
                    "selected_bidder_address": "Pune",
                    "matched_cin": None,
                    "resolution_status": "unresolved",
                },
            ]
        ),
        paths.bidder_participation_dir / "part_000001.parquet",
    )

    _write_pq(
        pd.DataFrame(
            [
                {
                    "bidder_entity_key": "U11111KA2020PTC000001",
                    "matched_cin": "U11111KA2020PTC000001",
                    "bidder_display_name": "Alpha Infra Pvt Ltd",
                    "awards_received_count": 1,
                    "observed_tenders_count": 1,
                    "historical_award_rate": None,
                    "unique_organisations_count": 1,
                    "unique_categories_count": 1,
                    "total_awarded_value": 1200000.0,
                    "avg_contract_value": 1200000.0,
                    "median_contract_value": 1200000.0,
                    "recent_awards_count": 1,
                    "source_record_count": 1,
                    "first_award_date_iso": "2025-02-05T00:00:00+00:00",
                    "last_award_date_iso": "2025-02-05T00:00:00+00:00",
                    "max_org_award_count": 1,
                    "top_org_award_share": 1.0,
                    "max_consecutive_org_wins": 1,
                    "low_bid_count_awards": 1,
                    "low_bid_count_share": 1.0,
                    "single_bidder_awards": 0,
                    "org_rotation_partner_count": 0,
                    "graph_degree": 3,
                    "graph_weighted_degree": 3.0,
                    "graph_degree_centrality": 0.5,
                    "connected_component_size": 4,
                    "graph_community_id": 0,
                },
                {
                    "bidder_entity_key": "SOLE PROPRIETOR XYZ",
                    "matched_cin": None,
                    "bidder_display_name": "Sole Proprietor XYZ",
                    "awards_received_count": 1,
                    "observed_tenders_count": 1,
                    "historical_award_rate": None,
                    "unique_organisations_count": 1,
                    "unique_categories_count": 1,
                    "total_awarded_value": 300000.0,
                    "avg_contract_value": 300000.0,
                    "median_contract_value": 300000.0,
                    "recent_awards_count": 1,
                    "source_record_count": 1,
                    "first_award_date_iso": "2025-03-05T00:00:00+00:00",
                    "last_award_date_iso": "2025-03-05T00:00:00+00:00",
                    "max_org_award_count": 1,
                    "top_org_award_share": 1.0,
                    "max_consecutive_org_wins": 1,
                    "low_bid_count_awards": 0,
                    "low_bid_count_share": 0.0,
                    "single_bidder_awards": 0,
                    "org_rotation_partner_count": 0,
                    "graph_degree": 1,
                    "graph_weighted_degree": 1.0,
                    "graph_degree_centrality": 0.16,
                    "connected_component_size": 2,
                    "graph_community_id": 1,
                },
            ]
        ),
        paths.bidder_features_file,
    )

    _write_pq(
        pd.DataFrame(
            [
                {
                    "source_entity": "U11111KA2020PTC000001",
                    "target_entity": "U22222MH2019PTC000002",
                    "relationship_type": "shared_registered_address",
                    "confidence": 0.75,
                    "evidence": json.dumps({"address": "PLOT 42 ELECTRONICS CITY"}),
                    "source_record": "registered_companies",
                }
            ]
        ),
        paths.relationship_edges_file,
    )

    paths.feature_dictionary_file.parent.mkdir(parents=True, exist_ok=True)
    paths.feature_dictionary_file.write_text(
        json.dumps(
            [
                {
                    "feature_name": "low_bid_count_share",
                    "description": "Fraction of awards where Number of bids received <= 2.",
                    "dtype": "float64",
                    "source_fields": "aoc_details.number_of_bids_received",
                    "calculation": "count(bids <= 2) / count(non-null bids)",
                    "missing_handling": "None when number_of_bids_received is absent",
                    "time_window": "Full observed period",
                    "limitations": "Portal scraping gaps may leave bid count null",
                }
            ]
        ),
        encoding="utf-8",
    )
    paths.quality_report_file.parent.mkdir(parents=True, exist_ok=True)
    paths.quality_report_file.write_text(
        json.dumps(
            {
                "generated_at": "2026-12-10T19:44:54+00:00",
                "acquisition": {"overall_status": "complete", "assets": {"tenders": {"extracted_row_counts": {"tenders": 2}}}},
                "integration": {"entity_resolution_summary": {"resolved": 1, "unresolved": 1}},
                "ml_readiness": {"anomaly_detection": {"isolation_forest_ready": True}},
            }
        ),
        encoding="utf-8",
    )
    return paths


@pytest.fixture()
def stage4_client(tmp_path: Path) -> Iterator[tuple[TestClient, sessionmaker, AnalyticalDataPaths]]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)

    paths = _seed_synthetic_stage3_tree(tmp_path / "data")
    app = create_app()

    def override_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_analytical_data_paths] = lambda: paths

    with TestClient(app) as client:
        yield client, TestingSession, paths

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_parquet_dataset_reader_pagination_and_topk_sort(tmp_path: Path) -> None:
    pq_path = tmp_path / "sample.parquet"
    _write_pq(
        pd.DataFrame(
            [
                {"id": "A", "val": 30.0},
                {"id": "B", "val": 10.0},
                {"id": "C", "val": 50.0},
                {"id": "D", "val": 20.0},
            ]
        ),
        pq_path,
    )
    reader = ParquetDatasetReader(pq_path)
    items_asc, total_asc, _ = reader.query_page(columns=["id", "val"], offset=0, limit=2, sort_by="val", sort_desc=False)
    assert total_asc == 4
    assert [r["id"] for r in items_asc] == ["B", "D"]

    items_desc, total_desc, _ = reader.query_page(columns=["id", "val"], offset=1, limit=2, sort_by="val", sort_desc=True)
    assert total_desc == 4
    assert [r["id"] for r in items_desc] == ["A", "D"]


def test_bidder_endpoints_and_feature_audit_caveats(stage4_client: tuple[TestClient, sessionmaker, AnalyticalDataPaths]) -> None:
    client, _, _ = stage4_client

    # List with filter + sort
    res = client.get("/api/v1/bidders?q=Alpha&resolved_only=true&min_awards=1&sort_by=total_awarded_value&sort_order=desc")
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["total"] == 1
    assert data["items"][0]["bidder_id"] == "U11111KA2020PTC000001"

    # Profile enriched with MCA registration data
    prof = client.get("/api/v1/bidders/U11111KA2020PTC000001")
    assert prof.status_code == 200
    pdata = prof.json()["data"]
    assert pdata["registered_state"] == "Karnataka"
    assert "winning AOC" in pdata["data_completeness_note"]

    # Participations
    parts = client.get("/api/v1/bidders/U11111KA2020PTC000001/participations?tender_id=2025_KARNATAKA_1001")
    assert parts.status_code == 200
    assert parts.json()["data"]["total"] == 1
    assert parts.json()["data"]["items"][0]["observation_scope"] == "selected_winning_bidder_only"

    # Awards & History
    awards = client.get("/api/v1/bidders/U11111KA2020PTC000001/awards?organisation=Public%20Works")
    assert awards.status_code == 200
    assert awards.json()["data"]["total"] == 1

    hist = client.get("/api/v1/bidders/U11111KA2020PTC000001/history")
    assert hist.status_code == 200
    assert hist.json()["data"]["total_awards"] == 1
    assert len(hist.json()["data"]["recent_participations"]) == 1

    # Relationships (non-accusatory)
    rels = client.get("/api/v1/bidders/U11111KA2020PTC000001/relationships")
    assert rels.status_code == 200
    rel_item = rels.json()["data"]["items"][0]
    assert rel_item["related_entity_id"] == "U22222MH2019PTC000002"
    assert "do NOT establish collusion" in rel_item["limitation_note"]

    # Features + audit caveats
    feat = client.get("/api/v1/bidders/U11111KA2020PTC000001/features")
    assert feat.status_code == 200
    fdata = feat.json()["data"]
    assert fdata["feature_version"] == "v1"
    assert fdata["features"]["historical_award_rate"] is None
    assert fdata["data_completeness"]["historical_award_rate_available"] is False
    assert any("low_bid_count_share" in n for n in fdata["feature_audit_notes"])
    assert "risk_score" not in fdata["features"]

    # Missing bidder -> 404
    assert client.get("/api/v1/bidders/NON_EXISTENT_BIDDER").status_code == 404
    # Operational route preserved
    assert client.get("/api/v1/bidders/companies").status_code == 200


def test_company_endpoints_omit_email_and_directors(stage4_client: tuple[TestClient, sessionmaker, AnalyticalDataPaths]) -> None:
    client, _, _ = stage4_client

    res = client.get("/api/v1/companies?state=Karnataka&status=Active&sort_by=authorized_capital&sort_order=desc")
    assert res.status_code == 200
    assert res.json()["data"]["total"] == 1

    prof = client.get("/api/v1/companies/U11111KA2020PTC000001")
    assert prof.status_code == 200
    body_text = json.dumps(prof.json())
    assert prof.json()["data"]["directors_available"] is False
    assert "secret-private-email" not in body_text
    assert client.get("/api/v1/companies/U99999ZZ9999PTC999999").status_code == 404


def test_procurement_tender_award_and_data_endpoints(stage4_client: tuple[TestClient, sessionmaker, AnalyticalDataPaths]) -> None:
    client, session_factory, _ = stage4_client

    # Historical tender list & filters
    t_list = client.get("/api/v1/procurement/tenders?state=Bengaluru&published_from=2025-01-01&published_to=2025-01-31")
    assert t_list.status_code == 200
    assert t_list.json()["data"]["total"] == 1
    assert t_list.json()["data"]["items"][0]["tender_id"] == "2025_KARNATAKA_1001"

    # Historical tender detail
    t_det = client.get("/api/v1/procurement/tenders/2025_KARNATAKA_1001")
    assert t_det.status_code == 200
    assert t_det.json()["data"]["emd_amount"] == 50000.0

    # Bridge & procurement tender awards + participants
    for prefix in ("/api/v1/procurement/tenders", "/api/v1/tenders"):
        aw_resp = client.get(f"{prefix}/2025_KARNATAKA_1001/awards")
        assert aw_resp.status_code == 200
        assert aw_resp.json()["data"]["total"] == 1

        part_resp = client.get(f"{prefix}/2025_KARNATAKA_1001/participants")
        assert part_resp.status_code == 200
        pdata = part_resp.json()["data"]
        assert len(pdata["selected_winning_bidders"]) == 1
        assert len(pdata["awarded_entities"]) == 1
        assert pdata["known_participants"] == []

    # Operational PostgreSQL bid also surfaces in known_participants for a UUID tender
    op_tender_id = uuid4()
    op_company_id = uuid4()
    with session_factory() as db:
        t = Tender(id=op_tender_id, reference_code="OP-T-1", title="Op Tender", department="IT", estimated_budget=Decimal("1000.00"))
        c = Company(id=op_company_id, name="Op Vendor", registration_number="OP-REG-1")
        db.add_all([t, c])
        db.flush()
        db.add(Bid(tender_id=op_tender_id, company_id=op_company_id, bid_amount=Decimal("950.00"), submitted_at=datetime.now(timezone.utc)))
        db.commit()

    op_part = client.get(f"/api/v1/tenders/{op_tender_id}/participants")
    assert op_part.status_code == 200
    assert len(op_part.json()["data"]["known_participants"]) == 1

    # Awards listing & detail
    aw_list = client.get("/api/v1/awards?resolution_status=resolved&sort_by=contract_value&sort_order=desc")
    assert aw_list.status_code == 200
    assert aw_list.json()["data"]["total"] == 1
    assert client.get("/api/v1/awards/A-INT-1").status_code == 200
    assert client.get("/api/v1/awards/MISSING-AWARD").status_code == 404

    # Data health, availability, statistics — no internal filesystem paths leaked
    health = client.get("/api/v1/data/health")
    assert health.status_code == 200
    assert health.json()["data"]["postgresql_connected"] is True
    assert health.json()["data"]["analytical_data_ready"] is True

    avail = client.get("/api/v1/data/availability")
    assert avail.status_code == 200
    assert avail.json()["data"]["overall_ready"] is True

    stats = client.get("/api/v1/data/statistics")
    assert stats.status_code == 200
    stats_text = json.dumps(stats.json())
    assert "C:\\" not in stats_text and "pytest" not in stats_text


def test_validation_missing_files_empty_datasets_and_auth(tmp_path: Path) -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)

    missing_paths = AnalyticalDataPaths(data_root=tmp_path / "does_not_exist", feature_version="v1")
    def _override_db() -> Iterator:
        with TestingSession() as db:
            yield db

    app = create_app()
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_analytical_data_paths] = lambda: missing_paths

    with TestClient(app) as client:
        # 422 on invalid pagination
        assert client.get("/api/v1/bidders?page=0&page_size=500").status_code == 422
        # 503 on missing Parquet files without path leakage
        miss_resp = client.get("/api/v1/bidders")
        assert miss_resp.status_code == 503
        assert miss_resp.json()["error"]["code"] == "DATA_SOURCE_UNAVAILABLE"
        assert "does_not_exist" not in json.dumps(miss_resp.json())

        # Health remains public even when analytical store is missing
        assert client.get("/health").status_code == 200
        assert client.get("/api/v1/data/health").status_code == 200
        assert client.get("/api/v1/data/availability").json()["data"]["overall_ready"] is False

        # Empty Parquet dataset returns 200 empty list & 404 on detail
        empty_paths = AnalyticalDataPaths(data_root=tmp_path / "empty_data", feature_version="v1")
        _write_pq(
            pd.DataFrame({"bidder_entity_key": pd.Series([], dtype="string"), "matched_cin": pd.Series([], dtype="string")}),
            empty_paths.bidder_features_file,
        )
        app.dependency_overrides[get_analytical_data_paths] = lambda: empty_paths
        emp_list = client.get("/api/v1/bidders")
        assert emp_list.status_code == 200
        assert emp_list.json()["data"]["total"] == 0
        assert client.get("/api/v1/bidders/ANY").status_code == 404

        # OpenAPI documentation builds cleanly
        openapi_resp = client.get("/openapi.json")
        assert openapi_resp.status_code == 200
        assert "/api/v1/bidders/{bidder_id}/features" in openapi_resp.json()["paths"]

        # Auth flow reuse
        assert client.get("/api/v1/auth/me").status_code == 401
        reg = client.post(
            "/api/v1/auth/register",
            json={"email": "analyst@example.com", "full_name": "Analyst", "password": "StrongPassword123"},
        )
        assert reg.status_code == 201
        tok = client.post(
            "/api/v1/auth/login",
            json={"email": "analyst@example.com", "password": "StrongPassword123"},
        ).json()["data"]["access_token"]
        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"})
        assert me.status_code == 200
        assert me.json()["data"]["email"] == "analyst@example.com"

        # Invalid date ordering -> 400 Bad Request
        assert client.get("/api/v1/awards?date_from=2025-05-01&date_to=2025-01-01").status_code == 400
        assert client.get("/api/v1/procurement/tenders?published_from=2025-05-01&published_to=2025-01-01").status_code == 400

        # Corrupt Parquet file -> 503 DATA_SOURCE_UNAVAILABLE without leaking filesystem path
        corrupt_paths = AnalyticalDataPaths(data_root=tmp_path / "corrupt_data", feature_version="v1")
        corrupt_paths.award_records_dir.mkdir(parents=True, exist_ok=True)
        (corrupt_paths.award_records_dir / "part_000001.parquet").write_bytes(b"NOT_A_PARQUET")
        app.dependency_overrides[get_analytical_data_paths] = lambda: corrupt_paths
        corrupt_resp = client.get("/api/v1/awards")
        assert corrupt_resp.status_code == 503
        assert "corrupt_data" not in json.dumps(corrupt_resp.json())

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_multi_partition_sorting_ties_large_offset_and_needs_review_isolation(tmp_path: Path) -> None:
    # 1. Multi-partition Parquet sorting, ties, None handling, and large offsets
    part_dir = tmp_path / "multi_parts"
    _write_pq(
        pd.DataFrame(
            [
                {"id": "P1-A", "score": 20.0},
                {"id": "P1-B", "score": None},
                {"id": "P1-C", "score": 10.0},
            ]
        ),
        part_dir / "part_000001.parquet",
    )
    _write_pq(
        pd.DataFrame(
            [
                {"id": "P2-A", "score": 20.0},
                {"id": "P2-B", "score": 30.0},
            ]
        ),
        part_dir / "part_000002.parquet",
    )
    reader = ParquetDatasetReader(part_dir)
    page1, total1, _ = reader.query_page(columns=["id", "score"], offset=0, limit=3, sort_by="score", sort_desc=False)
    assert total1 == 5
    # Ascending puts lowest first, preserves tie order (P1-C=10, P1-A=20, P2-A=20), nulls last
    assert [r["id"] for r in page1] == ["P1-C", "P1-A", "P2-A"]

    page_desc, total_desc, _ = reader.query_page(columns=["id", "score"], offset=0, limit=5, sort_by="score", sort_desc=True)
    assert total_desc == 5
    # Descending puts highest first (30, 20, 20, 10) and None last
    assert [r["id"] for r in page_desc] == ["P2-B", "P1-A", "P2-A", "P1-C", "P1-B"]

    # Large offset beyond total returns empty slice with exact total
    empty_page, total_far, _ = reader.query_page(columns=["id", "score"], offset=50, limit=10)
    assert total_far == 5
    assert empty_page == []

    # 2. Verify needs_review fuzzy awards are NOT silently merged into resolved CIN bidder history
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)
    paths = _seed_synthetic_stage3_tree(tmp_path / "iso_data")

    # Add a needs_review award with candidate matched_cin pointing to U11111KA2020PTC000001
    _write_pq(
        pd.DataFrame(
            [
                {
                    "internal_id": "A-REV-1",
                    "tender_id": "2025_KARNATAKA_1001",
                    "tender_ref_no": "REF-REV",
                    "ref_no": "REF-REV",
                    "title_clean": "Fuzzy Candidate Tender",
                    "title_raw": "Fuzzy Candidate Tender",
                    "organisation_name": "PWD",
                    "org_name_clean": "PWD",
                    "tender_type": "Open",
                    "contract_date_iso": "2025-02-20T00:00:00+00:00",
                    "aoc_date_iso": "2025-02-21T00:00:00+00:00",
                    "contract_value_amount": 50000.0,
                    "number_of_bids_received": 3.0,
                    "selected_bidder_name_raw": "Alpha Infra Enterprises",
                    "selected_bidder_name_clean": "Alpha Infra Enterprises",
                    "selected_bidder_match_key": "ALPHA INFRA ENTERPRISES",
                    "matched_cin": "U11111KA2020PTC000001",
                    "match_method": "fuzzy_name",
                    "match_confidence": 0.85,
                    "resolution_status": "needs_review",
                    "match_evidence": json.dumps({"name_similarity": 0.90}),
                }
            ]
        ),
        paths.award_records_dir / "part_000002.parquet",
    )
    # Also add unmatched tender fallback fixture
    _write_pq(
        pd.DataFrame(
            [
                {
                    "internal_id": "T-UNM-1",
                    "tender_id": "2025_UNMATCHED_999",
                    "title_clean": "Listing Without Detail",
                    "organisation_name_clean": "Rural Dept",
                    "has_tender_details": False,
                }
            ]
        ),
        paths.unmatched_tenders_dir / "part_000001.parquet",
    )

    def _override_db() -> Iterator:
        with TestingSession() as db:
            yield db

    app = create_app()
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_analytical_data_paths] = lambda: paths

    with TestClient(app) as client:
        cin_awards = client.get("/api/v1/bidders/U11111KA2020PTC000001/awards")
        assert cin_awards.status_code == 200
        # Only the 1 resolved award (A-INT-1) is returned, NOT A-REV-1
        assert cin_awards.json()["data"]["total"] == 1
        assert cin_awards.json()["data"]["items"][0]["internal_id"] == "A-INT-1"

        # needs_review award remains inspectable individually with its resolution_status preserved
        rev_award = client.get("/api/v1/awards/A-REV-1")
        assert rev_award.status_code == 200
        assert rev_award.json()["data"]["resolution_status"] == "needs_review"

        # Unmatched tender fallback works cleanly
        unm_tender = client.get("/api/v1/procurement/tenders/2025_UNMATCHED_999")
        assert unm_tender.status_code == 200
        assert unm_tender.json()["data"]["has_tender_details"] is False

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
