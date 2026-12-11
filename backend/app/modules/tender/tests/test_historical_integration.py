# Owner: Chinmay | Module: Tender
from pathlib import Path
import shutil
from typing import Generator
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
import pymupdf
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.auth.models  # noqa: F401
from app.auth.models import User
from app.api.deps import get_db
from app.core.config import settings
from app.core.security import create_access_token
from app.database.base import Base
from app.modules.tender.config import TenderModuleSettings, get_tender_settings
from app.modules.tender.historical.historical_repository import (
    clear_historical_repository_cache,
    get_cached_historical_repository,
)
from app.modules.tender.router import router as tender_router
from app.shared.exceptions import register_exception_handlers

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "historical"


def _make_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(50, 50, 545, 780), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _copy_fixture_dataset(dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    for fname in (
        "historical_tenders.csv",
        "historical_awards.csv",
        "companies.csv",
        "tender_document_texts.csv",
    ):
        shutil.copy2(FIXTURES_DIR / fname, dest / fname)
    return dest


@pytest.fixture()
def api_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    db_path = tmp_path / "phase4c_test.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    monkeypatch.setattr(settings, "STORAGE_PATH", str(tmp_path / "storage"))
    monkeypatch.setattr(
        "app.modules.tender.historical.historical_repository.resolve_raw_data_dir",
        lambda raw_dir=None: FIXTURES_DIR if raw_dir is None else Path(raw_dir),
    )
    clear_historical_repository_cache()
    get_tender_settings.cache_clear()

    with TestingSessionLocal() as db:
        officer = User(
            id=uuid4(),
            email="tender.hist@example.test",
            full_name="Tender Hist Officer",
            hashed_password="not-a-real-password",
            role="procurement_officer",
        )
        db.add(officer)
        db.commit()
        token = create_access_token(subject=str(officer.id), extra_claims={"role": officer.role})

    test_app = FastAPI()
    register_exception_handlers(test_app)
    test_app.include_router(tender_router, prefix="/api/v1/tenders")

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    test_app.dependency_overrides[get_db] = override_get_db

    with TestClient(test_app, headers={"Authorization": f"Bearer {token}"}) as client:
        yield client

    get_tender_settings.cache_clear()
    engine.dispose()


def _create_and_upload(
    client: TestClient,
    *,
    reference_code: str,
    title: str,
    department: str,
    currency: str,
    estimated_budget: str,
    doc_text: str,
) -> str:
    resp = client.post(
        "/api/v1/tenders/",
        json={
            "reference_code": reference_code,
            "title": title,
            "department": department,
            "currency": currency,
            "estimated_budget": estimated_budget,
        },
    )
    assert resp.status_code == 201
    tender_id = resp.json()["data"]["id"]
    up = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("rfp.pdf", _make_pdf_bytes(doc_text), "application/pdf")},
    )
    assert up.status_code == 201
    return tender_id


def test_cached_historical_repository_reuses_loaded_instance() -> None:
    clear_historical_repository_cache()
    repo1 = get_cached_historical_repository()
    repo2 = get_cached_historical_repository()
    assert repo1 is not None
    assert repo1 is repo2


def test_analyze_with_synthetic_disabled_vs_enabled(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    doc_text = (
        "Supply desktop computers with minimum 16 GB RAM, SSD storage and three-year onsite warranty. "
        "Equivalent models meeting specifications are acceptable.\n\n"
        "Equipment make: BrandAlpha X900."
    )
    tender_id = _create_and_upload(
        api_client,
        reference_code="TND-EDU-IT-01",
        title="School Lab Desktop Procurement",
        department="Department of Education",
        currency="INR",
        estimated_budget="3150000.00",
        doc_text=doc_text,
    )

    # 1. Default (TENDER_ALLOW_SYNTHETIC = False): synthetic CSV records MUST NOT contribute
    disabled_resp = api_client.post(
        f"/api/v1/tenders/{tender_id}/analyze",
        json={"category": "IT Procurement"},
    )
    assert disabled_resp.status_code == 200
    disabled = disabled_resp.json()["data"]
    assert disabled["allow_synthetic"] is False
    assert disabled["synthetic_data_used"] is False
    assert disabled["analysis_status"] == "partial"
    assert disabled["analysis_coverage"] == 0.5
    assert disabled["evaluated_components"] == ["clause_analyzer"]
    assert disabled["unavailable_components"] == ["similarity_analyzer", "price_analyzer"]
    assert disabled["unavailable_reasons"]["similarity_analyzer"] == "synthetic_disabled_no_real_corpus"
    assert disabled["unavailable_reasons"]["price_analyzer"] == "synthetic_disabled_no_real_benchmark"
    assert disabled["similarity_flags"] == []
    assert disabled["price_deviation_pct"] is None
    assert disabled["price_analysis"]["status"] == "benchmark_unavailable"
    assert disabled["provenance"]["synthetic_similarity_excluded_count"] == 2
    assert disabled["provenance"]["synthetic_price_excluded_count"] == 2
    assert "Real historical reference data is unavailable" in disabled["similarity_analysis"]["explanation"]

    # 2. Server env enabled (TENDER_ALLOW_SYNTHETIC = True): synthetic comparisons used with explicit provenance
    monkeypatch.setenv("TENDER_ALLOW_SYNTHETIC", "true")
    get_tender_settings.cache_clear()
    enabled_resp = api_client.post(
        f"/api/v1/tenders/{tender_id}/analyze",
        json={"category": "IT Procurement", "allow_synthetic": True},
    )
    assert enabled_resp.status_code == 200
    enabled = enabled_resp.json()["data"]
    assert enabled["allow_synthetic"] is True
    assert enabled["synthetic_data_used"] is True
    assert enabled["analysis_status"] == "complete"
    assert enabled["analysis_coverage"] == 1.0
    assert enabled["evaluated_components"] == ["clause_analyzer", "similarity_analyzer", "price_analyzer"]
    assert enabled["unavailable_components"] == []
    assert enabled["price_deviation_pct"] == 50.0
    assert enabled["price_analysis"]["data_used"]["benchmark_amount"] == "2100000.00"
    assert enabled["price_analysis"]["data_used"]["sample_size"] == 2
    assert enabled["price_analysis"]["data_used"]["source_record_ids"] == ["TG-004", "TG-005"]
    assert enabled["price_analysis"]["data_used"]["is_synthetic"] is True
    assert len(enabled["similarity_flags"]) == 2
    assert set(enabled["similarity_analysis"]["matched_tender_ids"]) == {"TG-004", "TG-005"}
    assert all(f["data_source"] == "synthetic_demo" and f["is_synthetic"] is True for f in enabled["similarity_flags"])
    assert "SYNTHETIC DEMO EVIDENCE USED" in enabled["summary"]
    assert enabled["provenance"]["similarity_data_sources"] == ["synthetic_demo"]
    assert enabled["provenance"]["price_data_sources"] == ["synthetic_demo"]


def test_category_mismatch_currency_mismatch_and_insufficient_benchmark(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TENDER_ALLOW_SYNTHETIC", "true")
    get_tender_settings.cache_clear()
    text = "Provide annual maintenance and support for department computers."

    # 1. Category mismatch (no records in Aerospace)
    t_cat = _create_and_upload(
        api_client,
        reference_code="TND-CAT-MISS",
        title="Aerospace Test",
        department="Department of Education",
        currency="INR",
        estimated_budget="1000000.00",
        doc_text=text,
    )
    cat_res = api_client.post(
        f"/api/v1/tenders/{t_cat}/analyze",
        json={"category": "Aerospace", "allow_synthetic": True},
    ).json()["data"]
    assert cat_res["similarity_analysis"]["corpus_size"] == 0
    assert cat_res["price_analysis"]["status"] == "benchmark_unavailable"
    assert cat_res["price_deviation_pct"] is None

    # 2. Currency mismatch (USD vs INR historical data)
    t_curr = _create_and_upload(
        api_client,
        reference_code="TND-USD-01",
        title="Education IT in USD",
        department="Department of Education",
        currency="USD",
        estimated_budget="50000.00",
        doc_text="Supply desktop computers with minimum 16 GB RAM.",
    )
    curr_res = api_client.post(
        f"/api/v1/tenders/{t_curr}/analyze",
        json={"category": "IT Procurement", "allow_synthetic": True},
    ).json()["data"]
    assert curr_res["price_analysis"]["status"] == "benchmark_unavailable"
    assert curr_res["price_deviation_pct"] is None
    assert "price_analyzer" in curr_res["unavailable_components"]

    # 3. Insufficient benchmark sample size (Maintenance in Department of Education has n=1 < 2)
    t_insuff = _create_and_upload(
        api_client,
        reference_code="TND-MAINT-01",
        title="Computer Maintenance",
        department="Department of Education",
        currency="INR",
        estimated_budget="750000.00",
        doc_text=text,
    )
    insuff_res = api_client.post(
        f"/api/v1/tenders/{t_insuff}/analyze",
        json={"category": "Maintenance", "allow_synthetic": True, "min_benchmark_sample_size": 2},
    ).json()["data"]
    assert insuff_res["price_analysis"]["status"] == "insufficient_data"
    assert insuff_res["price_analysis"]["data_used"]["sample_size"] == 1
    assert insuff_res["price_analysis"]["data_used"]["source_record_ids"] == ["TG-006"]
    assert insuff_res["price_deviation_pct"] is None
    assert insuff_res["unavailable_reasons"]["price_analyzer"] == "insufficient_data"


def test_empty_corpus_and_snapshot_immutability_when_csv_changes(
    api_client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    csv_dir = _copy_fixture_dataset(tmp_path / "mutable_raw")
    monkeypatch.setenv("TENDER_ALLOW_SYNTHETIC", "true")
    get_tender_settings.cache_clear()

    # Point cached repository to temp copy of raw CSVs
    monkeypatch.setattr(
        "app.modules.tender.historical.historical_repository.resolve_raw_data_dir",
        lambda raw_dir=None: csv_dir if raw_dir is None else Path(raw_dir),
    )
    clear_historical_repository_cache()

    tender_id = _create_and_upload(
        api_client,
        reference_code="TND-SNAP-01",
        title="District Road Resurfacing",
        department="Public Works Department",
        currency="INR",
        estimated_budget="7425000.00",
        doc_text="The contractor shall resurface the existing asphalt road.",
    )

    first = api_client.post(
        f"/api/v1/tenders/{tender_id}/analyze",
        json={"category": "Civil Works", "allow_synthetic": True},
    ).json()["data"]
    assert first["price_analysis"]["data_used"]["benchmark_amount"] == "4950000.00"
    assert first["price_deviation_pct"] == 50.0

    # Mutate historical CSVs on disk (change TG-001/TG-002 estimated values and clear text)
    tenders_csv = csv_dir / "historical_tenders.csv"
    tenders_csv.write_text(
        tenders_csv.read_text(encoding="utf-8").replace("4800000", "9000000").replace("5100000", "9500000"),
        encoding="utf-8",
    )
    clear_historical_repository_cache()

    # Repeated GET must return exact persisted snapshot without recomputing from changed CSVs
    retrieved = api_client.get(f"/api/v1/tenders/{tender_id}/analysis").json()["data"]
    assert retrieved == first


def test_analyze_with_completely_empty_historical_corpus(
    api_client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    empty_dir = tmp_path / "empty_raw"
    monkeypatch.setattr(
        "app.modules.tender.historical.historical_repository.resolve_raw_data_dir",
        lambda raw_dir=None: empty_dir if raw_dir is None else Path(raw_dir),
    )
    clear_historical_repository_cache()

    t_empty = _create_and_upload(
        api_client,
        reference_code="TND-EMPTY-CORPUS",
        title="Isolated Tender",
        department="Public Works Department",
        currency="INR",
        estimated_budget="500000.00",
        doc_text="Standard procurement specifications.",
    )
    empty_res = api_client.post(
        f"/api/v1/tenders/{t_empty}/analyze",
        json={"category": "Civil Works", "allow_synthetic": True},
    ).json()["data"]
    assert empty_res["similarity_analysis"]["corpus_status"] == "empty"
    assert empty_res["similarity_analysis"]["corpus_size"] == 0
    assert empty_res["price_analysis"]["status"] == "benchmark_unavailable"
    assert empty_res["analysis_status"] == "partial"
    assert empty_res["analysis_coverage"] == 0.5


def test_server_allow_synthetic_false_cannot_be_overridden_and_persists_effective_snapshot(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TENDER_ALLOW_SYNTHETIC", "false")
    get_tender_settings.cache_clear()

    doc_text = (
        "Supply desktop computers with minimum 16 GB RAM, SSD storage and three-year onsite warranty. "
        "Equivalent models meeting specifications are acceptable."
    )
    tender_id = _create_and_upload(
        api_client,
        reference_code="TND-HARDEN-OFF",
        title="Hardened Desktop Procurement",
        department="Department of Education",
        currency="INR",
        estimated_budget="3150000.00",
        doc_text=doc_text,
    )

    # API request asks for allow_synthetic=true, but server env disables it
    resp = api_client.post(
        f"/api/v1/tenders/{tender_id}/analyze",
        json={"category": "IT Procurement", "allow_synthetic": True},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["allow_synthetic"] is False
    assert data["synthetic_data_used"] is False
    assert data["similarity_flags"] == []
    assert data["price_deviation_pct"] is None
    assert data["provenance"]["allow_synthetic"] is False
    assert data["provenance"]["requested_allow_synthetic"] is True
    assert data["provenance"]["server_allow_synthetic"] is False
    assert data["provenance"]["synthetic_override_blocked"] is True
    assert data["provenance"]["synthetic_similarity_excluded_count"] == 2
    assert data["provenance"]["synthetic_price_excluded_count"] == 2

    # Persisted snapshot via GET must also reflect allow_synthetic=False
    fetched = api_client.get(f"/api/v1/tenders/{tender_id}/analysis").json()["data"]
    assert fetched["allow_synthetic"] is False
    assert fetched["synthetic_data_used"] is False
    assert fetched["provenance"]["synthetic_override_blocked"] is True


def test_server_allow_synthetic_true_truth_table(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TENDER_ALLOW_SYNTHETIC", "true")
    get_tender_settings.cache_clear()

    doc_text = (
        "Supply desktop computers with minimum 16 GB RAM, SSD storage and three-year onsite warranty. "
        "Equivalent models meeting specifications are acceptable."
    )
    tender_id = _create_and_upload(
        api_client,
        reference_code="TND-HARDEN-ON",
        title="Demo Enabled Desktops",
        department="Department of Education",
        currency="INR",
        estimated_budget="3150000.00",
        doc_text=doc_text,
    )

    # 1. env=true, request omitted -> follows dev/demo default (synthetic included)
    omitted = api_client.post(
        f"/api/v1/tenders/{tender_id}/analyze",
        json={"category": "IT Procurement"},
    ).json()["data"]
    assert omitted["allow_synthetic"] is True
    assert omitted["synthetic_data_used"] is True
    assert len(omitted["similarity_flags"]) == 2
    assert omitted["price_deviation_pct"] == 50.0

    # 2. env=true, request=true -> synthetic included
    explicit_true = api_client.post(
        f"/api/v1/tenders/{tender_id}/analyze",
        json={"category": "IT Procurement", "allow_synthetic": True},
    ).json()["data"]
    assert explicit_true["allow_synthetic"] is True
    assert explicit_true["synthetic_data_used"] is True

    # 3. env=true, request=false -> synthetic excluded per request
    explicit_false = api_client.post(
        f"/api/v1/tenders/{tender_id}/analyze",
        json={"category": "IT Procurement", "allow_synthetic": False},
    ).json()["data"]
    assert explicit_false["allow_synthetic"] is False
    assert explicit_false["synthetic_data_used"] is False
    assert explicit_false["similarity_flags"] == []
    assert explicit_false["price_deviation_pct"] is None
    assert explicit_false["provenance"]["server_allow_synthetic"] is True
    assert explicit_false["provenance"]["requested_allow_synthetic"] is False
    assert explicit_false["provenance"]["synthetic_override_blocked"] is False


def test_min_benchmark_sample_size_cannot_be_lowered_and_validates_inputs(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TENDER_ALLOW_SYNTHETIC", "true")
    monkeypatch.setenv("TENDER_MIN_BENCHMARK_SAMPLE_SIZE", "3")
    get_tender_settings.cache_clear()

    tender_id = _create_and_upload(
        api_client,
        reference_code="TND-MINSIZE-01",
        title="Sample Size Protected Tender",
        department="Department of Education",
        currency="INR",
        estimated_budget="3150000.00",
        doc_text="Supply desktop computers with minimum 16 GB RAM.",
    )

    # Request tries to lower minimum to 1, but env=3 enforces effective minimum=3 (IT Procurement has n=2)
    clamped = api_client.post(
        f"/api/v1/tenders/{tender_id}/analyze",
        json={"category": "IT Procurement", "allow_synthetic": True, "min_benchmark_sample_size": 1},
    ).json()["data"]
    assert clamped["price_analysis"]["status"] == "insufficient_data"
    assert clamped["price_analysis"]["data_used"]["sample_size"] == 2
    assert clamped["price_analysis"]["data_used"]["min_sample_size"] == 3
    assert clamped["price_deviation_pct"] is None
    assert clamped["provenance"]["min_benchmark_sample_size"] == 3
    assert clamped["provenance"]["requested_min_benchmark_sample_size"] == 1
    assert clamped["provenance"]["server_min_benchmark_sample_size"] == 3
    assert clamped["provenance"]["sample_size_override_clamped"] is True

    # Env=2, request asks for stricter minimum=3 -> allowed
    monkeypatch.setenv("TENDER_MIN_BENCHMARK_SAMPLE_SIZE", "2")
    get_tender_settings.cache_clear()
    stricter = api_client.post(
        f"/api/v1/tenders/{tender_id}/analyze",
        json={"category": "IT Procurement", "allow_synthetic": True, "min_benchmark_sample_size": 3},
    ).json()["data"]
    assert stricter["price_analysis"]["status"] == "insufficient_data"
    assert stricter["provenance"]["min_benchmark_sample_size"] == 3
    assert stricter["provenance"]["sample_size_override_clamped"] is False

    # Invalid/non-positive request values return 422
    bad_req = api_client.post(
        f"/api/v1/tenders/{tender_id}/analyze",
        json={"min_benchmark_sample_size": 0},
    )
    assert bad_req.status_code == 422

    # Invalid/non-positive env setting fails validation
    monkeypatch.setenv("TENDER_MIN_BENCHMARK_SAMPLE_SIZE", "0")
    with pytest.raises(ValidationError):
        TenderModuleSettings()
