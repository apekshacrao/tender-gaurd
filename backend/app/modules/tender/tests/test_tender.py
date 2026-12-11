# Owner: Chinmay | Module: Tender
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from typing import Generator
from uuid import UUID, uuid4
import zipfile

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pymupdf
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.auth.models  # noqa: F401 - registers users table for Tender.created_by FK
from app.auth.models import User
from app.api.deps import get_db
from app.core.config import settings
from app.core.security import create_access_token
from app.database.base import Base
from app.modules.tender.ai.clause_analyzer import (
    CLAUSE_RULES,
    ClausePolicyThresholds,
    analyze_restrictive_clauses,
)
from app.modules.tender.ai.price_analyzer import (
    InMemoryBenchmarkProvider,
    PriceBenchmarkRecord,
    analyze_price_baseline,
    compute_benchmark_from_amounts,
    evaluate_price_baseline,
)
from app.modules.tender.ai.risk_aggregator import (
    RISK_DISCLAIMER,
    ScoringWeights,
    aggregate_tender_risk,
)
from app.modules.tender.ai.similarity import (
    HistoricalTenderRecord,
    check_document_similarity,
    evaluate_document_similarity,
)
from app.modules.tender.config import get_tender_settings
from app.modules.tender.document_parser import (
    extract_text_from_bytes,
    validate_tender_document,
)
from app.modules.tender.historical.historical_repository import clear_historical_repository_cache
from app.modules.tender.models import Tender, TenderAnalysis, TenderDocument
from app.modules.tender.router import router as tender_router
from app.shared.exceptions import BadRequestException, register_exception_handlers


def _make_pdf_bytes(text: str) -> bytes:
    """Create a minimal valid single-page PDF containing the given wrapped text."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(50, 50, 545, 780), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _make_docx_bytes(paragraphs: list[str]) -> bytes:
    """Create a minimal valid DOCX zip archive containing word/document.xml."""
    body_xml = "".join(
        f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs
    )
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body_xml}</w:body>"
        "</w:document>"
    )
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr("word/document.xml", document_xml)
    return buf.getvalue()


@pytest.fixture()
def tender_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[tuple[TestClient, sessionmaker], None, None]:
    """Provide an isolated FastAPI TestClient and SQLite session factory for Tender API tests."""
    db_path = tmp_path / "tender_test.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    monkeypatch.setattr(settings, "STORAGE_PATH", str(tmp_path / "storage"))
    monkeypatch.setattr(
        "app.modules.tender.historical.historical_repository.resolve_raw_data_dir",
        lambda raw_dir=None: (tmp_path / "empty_historical") if raw_dir is None else Path(raw_dir),
    )
    clear_historical_repository_cache()
    get_tender_settings.cache_clear()

    with TestingSessionLocal() as db:
        officer = User(
            id=uuid4(),
            email="tender.officer@example.test",
            full_name="Tender Test Officer",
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
        yield client, TestingSessionLocal

    engine.dispose()


def test_analyze_restrictive_clauses_detects_lock_in() -> None:
    findings = analyze_restrictive_clauses("Bidder must supply sole brand hardware within 48 hours.")
    assert len(findings) == 2
    codes = {item["code"] for item in findings}
    assert "brand_lock_in" in codes
    assert "short_window" in codes


def test_analyze_price_baseline() -> None:
    deviation = analyze_price_baseline(Decimal("125000.00"), Decimal("100000.00"))
    assert deviation == 25.0


def test_validate_and_extract_pdf_and_docx() -> None:
    pdf_bytes = _make_pdf_bytes("Government highway procurement RFP")
    ext, mime = validate_tender_document("rfp.pdf", pdf_bytes, "application/pdf")
    assert ext == ".pdf"
    assert mime == "application/pdf"
    assert "Government highway procurement RFP" in extract_text_from_bytes(pdf_bytes, "rfp.pdf")

    docx_bytes = _make_docx_bytes(["Section 1: Scope", "Section 2: Eligibility"])
    ext_d, mime_d = validate_tender_document(
        "specs.docx",
        docx_bytes,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    assert ext_d == ".docx"
    assert mime_d == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    extracted_docx = extract_text_from_bytes(docx_bytes, "specs.docx")
    assert "Section 1: Scope" in extracted_docx
    assert "Section 2: Eligibility" in extracted_docx


def test_validate_rejects_invalid_documents() -> None:
    with pytest.raises(BadRequestException):
        validate_tender_document("notes.txt", b"plain text", "text/plain")
    with pytest.raises(BadRequestException):
        validate_tender_document("empty.pdf", b"", "application/pdf")
    with pytest.raises(BadRequestException):
        validate_tender_document("fake.pdf", b"not actually a pdf", "application/pdf")
    with pytest.raises(BadRequestException):
        validate_tender_document("bad.docx", b"PK\x03\x04corrupt", "application/octet-stream")


def test_tender_crud_and_validation(tender_client: tuple[TestClient, sessionmaker]) -> None:
    client, session_factory = tender_client

    # Invalid payload (blank title, invalid currency, too many decimals)
    bad_resp = client.post(
        "/api/v1/tenders/",
        json={
            "reference_code": "TND-001",
            "title": "   ",
            "department": "Transport",
            "estimated_budget": "100.123",
            "currency": "12",
        },
    )
    assert bad_resp.status_code == 422
    assert bad_resp.json()["success"] is False

    # Create tenders
    created_ids: list[str] = []
    for idx in range(3):
        resp = client.post(
            "/api/v1/tenders/",
            json={
                "reference_code": f" TND-2026-0{idx + 1} ",
                "title": f"Bridge Repair Phase {idx + 1}",
                "department": "Public Works",
                "estimated_budget": "250000.50",
                "currency": "usd",
            },
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["reference_code"] == f"TND-2026-0{idx + 1}"
        assert body["data"]["currency"] == "USD"
        created_ids.append(body["data"]["id"])

    # Duplicate reference_code returns 409 Conflict
    dup_resp = client.post(
        "/api/v1/tenders/",
        json={
            "reference_code": "TND-2026-01",
            "title": "Duplicate Tender",
            "department": "Public Works",
            "estimated_budget": "1000.00",
        },
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["error"]["code"] == "CONFLICT"

    # Paginated listing
    list_resp = client.get("/api/v1/tenders/?page=1&page_size=2")
    assert list_resp.status_code == 200
    list_data = list_resp.json()["data"]
    assert list_data["total"] == 3
    assert len(list_data["items"]) == 2
    assert list_data["page"] == 1
    assert list_data["page_size"] == 2

    # Detail retrieval and missing ID 404
    detail_resp = client.get(f"/api/v1/tenders/{created_ids[0]}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["data"]["id"] == created_ids[0]

    missing_resp = client.get(f"/api/v1/tenders/{uuid4()}")
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error"]["code"] == "NOT_FOUND"

    # Verify DB persistence
    with session_factory() as db:
        assert db.query(Tender).count() == 3


def test_tender_document_upload_persistence_and_errors(tender_client: tuple[TestClient, sessionmaker]) -> None:
    client, session_factory = tender_client

    create_resp = client.post(
        "/api/v1/tenders/",
        json={
            "reference_code": "TND-DOC-01",
            "title": "Hospital Equipment Tender",
            "department": "Health",
            "estimated_budget": "500000.00",
        },
    )
    tender_id = create_resp.json()["data"]["id"]

    # Missing tender ID returns 404
    missing_upload = client.post(
        f"/api/v1/tenders/{uuid4()}/documents",
        files={"file": ("rfp.pdf", _make_pdf_bytes("hello"), "application/pdf")},
    )
    assert missing_upload.status_code == 404

    # Invalid uploads return 400
    bad_ext = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("script.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 400

    spoofed_pdf = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("spoof.pdf", b"plain text pretending to be pdf", "application/pdf")},
    )
    assert spoofed_pdf.status_code == 400

    # Valid PDF upload #1
    pdf_one = _make_pdf_bytes("First RFP document text")
    up1 = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("rfp.pdf", pdf_one, "application/pdf")},
    )
    assert up1.status_code == 201
    doc1 = up1.json()["data"]
    assert doc1["file_name"] == "rfp.pdf"
    assert doc1["mime_type"] == "application/pdf"
    assert Path(doc1["file_path"]).exists()

    # Valid PDF upload #2 with identical filename must NOT overwrite #1
    pdf_two = _make_pdf_bytes("Second RFP revision text")
    up2 = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("rfp.pdf", pdf_two, "application/pdf")},
    )
    assert up2.status_code == 201
    doc2 = up2.json()["data"]
    assert doc2["id"] != doc1["id"]
    assert doc2["file_path"] != doc1["file_path"]
    assert Path(doc1["file_path"]).exists()
    assert Path(doc2["file_path"]).exists()

    # Valid DOCX upload
    docx_bytes = _make_docx_bytes(["Vendor Qualification Requirements", "Must provide ISO 9001."])
    up3 = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={
            "file": (
                "criteria.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert up3.status_code == 201
    doc3 = up3.json()["data"]
    assert doc3["file_name"] == "criteria.docx"
    assert Path(doc3["file_path"]).exists()

    # Verify extracted_text and metadata persisted in DB
    with session_factory() as db:
        saved_docs = db.query(TenderDocument).filter(TenderDocument.tender_id == UUID(tender_id)).all()
        assert len(saved_docs) == 3
        texts = {d.id: d.extracted_text for d in saved_docs}
        assert "First RFP document text" in (texts[UUID(doc1["id"])] or "")
        assert "Second RFP revision text" in (texts[UUID(doc2["id"])] or "")
        assert "Vendor Qualification Requirements" in (texts[UUID(doc3["id"])] or "")


def test_clause_analyzer_categories_and_false_positive_guards() -> None:
    # Standard compliant requirements should NOT trigger false positives
    clean_text = (
        "Bidders may supply Brand X model N9000 or equivalent certified hardware. "
        "Minimum 3 years of relevant experience and annual turnover of 1.5 times the estimated budget are required. "
        "Bids must be submitted within 21 days with a bid security of 2% and performance bond of 10%."
    )
    assert analyze_restrictive_clauses(clean_text, estimated_budget=Decimal("100000.00")) == []

    # Restrictive clauses across categories
    risky_text = (
        "Equipment make: Cisco Catalyst 9300. "
        "Bidders must demonstrate exact prior contract experience and at least 12 years of sector experience. "
        "Minimum annual turnover of 400000 USD is required, plus bid security of 8%. "
        "Only vendors registered within 10 km may participate, and connector must be exactly 14.25 mm with proprietary interface."
    )
    findings = analyze_restrictive_clauses(risky_text, estimated_budget=Decimal("100000.00"))
    codes = {f["code"] for f in findings}
    assert "named_brand_without_equivalent" in codes
    assert "tailored_experience" in codes
    assert "excessive_experience_years" in codes
    assert "disproportionate_turnover_amount" in codes
    assert "disproportionate_financial_guarantee" in codes
    assert "narrow_geographic_lockout" in codes
    assert "proprietary_technical_spec" in codes

    # Verify neutral classifications (no automatic confirmed_violation) & evidence attribution
    statuses = {f["code"]: f["finding_status"] for f in findings}
    assert statuses["tailored_experience"] == "requires_review"
    assert statuses["named_brand_without_equivalent"] == "potential_concern"
    assert statuses["zero_tolerance_technical_spec"] == "informational"
    assert all(rule.finding_status != "confirmed_violation" for rule in CLAUSE_RULES)
    for finding in findings:
        assert finding["finding_status"] in {"potential_concern", "requires_review", "informational"}
        assert finding["evidence_text"]
        assert finding["explanation"]
        assert finding["recommendation"]
        assert finding["component"] == "clause_analyzer"

    # Verify configurable policy thresholds
    strict_policy = ClausePolicyThresholds(max_bid_security_pct=2.0)
    relaxed_policy = ClausePolicyThresholds(max_bid_security_pct=10.0)
    assert len(analyze_restrictive_clauses("Bid security of 4% required.", thresholds=strict_policy)) == 1
    assert analyze_restrictive_clauses("Bid security of 8% required.", thresholds=relaxed_policy) == []


def test_similarity_empty_self_exclusion_and_boundaries() -> None:
    query = (
        "Section 1 Scope: Supply and installation of modular solar microgrid inverters and battery racks.\n\n"
        "Section 2 Eligibility: Bidder must provide ISO 9001 certification and 5 year warranty."
    )

    # Empty corpus handled gracefully
    empty_res = evaluate_document_similarity(query, [])
    assert empty_res["corpus_status"] == "empty"
    assert empty_res["corpus_size"] == 0
    assert empty_res["flags"] == []

    # Self-exclusion + synthetic fixture distinction + threshold boundary
    self_id = uuid4()
    other_synth_id = uuid4()
    unrelated_id = uuid4()
    corpus = [
        HistoricalTenderRecord(
            tender_id=str(self_id),
            reference_code="TND-SELF",
            title="Current Tender",
            text=query,
            is_synthetic=False,
        ),
        HistoricalTenderRecord(
            tender_id=str(other_synth_id),
            reference_code="SYNTH-2025-01",
            title="Synthetic Past Microgrid RFP",
            text=(
                "Section 1 Scope: Supply and installation of modular solar microgrid inverters and battery racks.\n\n"
                "Section 2 Eligibility: Bidder must provide ISO 9001 certification and 5 year warranty."
            ),
            is_synthetic=True,
        ),
        HistoricalTenderRecord(
            tender_id=str(unrelated_id),
            reference_code="HIST-2024-99",
            title="Municipal Asphalt Resurfacing",
            text="Paving of regional highways with hot mix asphalt concrete and drainage culverts.",
            is_synthetic=False,
        ),
    ]

    res = evaluate_document_similarity(query, corpus, exclude_tender_id=self_id, threshold=0.65)
    assert res["corpus_status"] == "mixed"
    assert res["corpus_size"] == 2  # self excluded
    assert res["real_records_count"] == 1
    assert res["synthetic_records_count"] == 1
    assert len(res["flags"]) == 1
    flag = res["flags"][0]
    assert flag["reference_code"] == "SYNTH-2025-01"
    assert flag["source_type"] == "synthetic_fixture"
    assert flag["similarity_score"] >= 0.99
    assert len(flag["matched_sections"]) >= 1

    # Strict threshold boundary excludes lower match when section threshold also raised
    strict = evaluate_document_similarity(
        "Supply modular solar microgrid equipment with local transformer upgrade",
        [corpus[1]],
        threshold=0.95,
        section_threshold=0.95,
    )
    assert strict["flags"] == []
    assert check_document_similarity(query, []) == []


def test_price_analysis_high_low_and_missing_benchmark() -> None:
    # Missing benchmark never invents a risk score or zero deviation
    missing = evaluate_price_baseline(
        Decimal("250000.00"),
        department="Health",
        currency="USD",
        benchmark=None,
    )
    assert missing["status"] == "benchmark_unavailable"
    assert missing["deviation_pct"] is None
    assert missing["risk_points"] is None
    assert missing["finding"] is None
    assert "No validated price benchmark" in missing["explanation"]

    # Synthetic benchmark fixture provider
    synth_benchmark = compute_benchmark_from_amounts(
        [Decimal("100000.00"), Decimal("110000.00"), Decimal("90000.00")],
        department="Transport",
        currency="USD",
        source_label="synthetic_transport_fixture",
        is_synthetic=True,
    )
    assert synth_benchmark is not None
    provider = InMemoryBenchmarkProvider([synth_benchmark])
    matched = provider.get_benchmark(department="Transport", currency="USD")
    assert matched is not None

    # Unusually high (+50%)
    high = evaluate_price_baseline(
        Decimal("150000.00"),
        department="Transport",
        currency="USD",
        benchmark=matched,
    )
    assert high["status"] == "anomalous_high"
    assert high["deviation_pct"] == 50.0
    assert high["risk_points"] > 0
    assert high["finding"]["code"] == "estimated_budget_above_benchmark"

    # Unusually low (-40%)
    low = evaluate_price_baseline(
        Decimal("60000.00"),
        department="Transport",
        currency="USD",
        benchmark=matched,
    )
    assert low["status"] == "anomalous_low"
    assert low["deviation_pct"] == -40.0
    assert low["finding"]["code"] == "estimated_budget_below_benchmark"

    # Normal range (+10%)
    normal = evaluate_price_baseline(
        Decimal("110000.00"),
        department="Transport",
        currency="USD",
        benchmark=matched,
    )
    assert normal["status"] == "within_expected_range"
    assert normal["risk_points"] == 0.0
    assert normal["finding"] is None


def test_risk_aggregation_weights_and_non_accusatory_framing() -> None:
    clauses = analyze_restrictive_clauses("Supply sole brand routers within 48 hours.")
    sim_res = {
        "corpus_status": "synthetic_only",
        "corpus_size": 1,
        "real_records_count": 0,
        "synthetic_records_count": 1,
        "flags": [
            {
                "reference_code": "SYNTH-01",
                "similarity_score": 0.9,
                "severity": "high",
                "finding_status": "potential_concern",
                "evidence_text": "Supply sole brand routers within 48 hours.",
                "explanation": "Synthetic similarity test",
                "recommendation": "Review shared clauses",
            }
        ],
        "explanation": "Compared 1 synthetic record",
    }
    price_res = {
        "status": "anomalous_high",
        "deviation_pct": 50.0,
        "risk_points": 85.0,
        "finding": {
            "code": "estimated_budget_above_benchmark",
            "category": "price_baseline_deviation",
            "component": "price_analyzer",
            "severity": "high",
            "finding_status": "potential_concern",
            "evidence_text": "150000 vs 100000",
            "reason": "50% above benchmark",
            "explanation": "Budget significantly above median.",
            "recommendation": "Verify unit rates.",
        },
        "data_used": {},
        "explanation": "Budget significantly above median.",
    }

    report = aggregate_tender_risk(
        clauses=clauses,
        similarity_result=sim_res,
        price_result=price_res,
        has_document_text=True,
        weights=ScoringWeights(clause_weight=0.5, similarity_weight=0.3, price_weight=0.2),
    )
    assert report["risk_score"] >= 75.0
    assert report["risk_classification"] == "high"
    assert report["analysis_status"] == "complete"
    assert report["analysis_coverage"] == 1.0
    assert report["evaluated_components"] == ["clause_analyzer", "similarity_analyzer", "price_analyzer"]
    assert report["unavailable_components"] == []
    assert len(report["findings"]) == 4
    assert len(report["recommendations"]) >= 3
    assert report["disclaimer"] == RISK_DISCLAIMER
    assert "do not constitute proof of corruption" in report["disclaimer"].lower()
    assert report["scoring_weights"]["configured"]["clause_analyzer"] == 0.5


def test_risk_aggregation_coverage_variants() -> None:
    empty_sim = {"status": "unavailable", "corpus_status": "empty", "corpus_size": 0, "flags": []}
    missing_price = {"status": "benchmark_unavailable", "deviation_pct": None, "risk_points": None, "finding": None}

    # 1. Only clause analyzer available -> capped by clause_weight (50.0), never 100.0
    many_clauses = analyze_restrictive_clauses(
        "Sole brand hardware only. Exact prior contract required. Submit within 48 hours. "
        "Minimum 15 years experience. Bid security of 12%."
    )
    clause_only = aggregate_tender_risk(
        clauses=many_clauses,
        similarity_result=empty_sim,
        price_result=missing_price,
        has_document_text=True,
    )
    assert clause_only["analysis_status"] == "partial"
    assert clause_only["analysis_coverage"] == 0.5
    assert clause_only["evaluated_components"] == ["clause_analyzer"]
    assert clause_only["unavailable_components"] == ["similarity_analyzer", "price_analyzer"]
    assert clause_only["risk_score"] == 50.0
    assert clause_only["scoring_weights"]["max_possible_score"] == 50.0
    assert clause_only["scoring_weights"]["component_subscores"]["similarity_analyzer"] is None
    assert clause_only["scoring_weights"]["component_subscores"]["price_analyzer"] is None

    # 2. Only price analyzer available (no document text)
    price_only = aggregate_tender_risk(
        clauses=[],
        similarity_result=empty_sim,
        price_result={
            "status": "anomalous_high",
            "deviation_pct": 50.0,
            "risk_points": 80.0,
            "finding": {"code": "estimated_budget_above_benchmark", "finding_status": "potential_concern"},
        },
        has_document_text=False,
    )
    assert price_only["analysis_status"] == "partial"
    assert price_only["analysis_coverage"] == 0.2
    assert price_only["evaluated_components"] == ["price_analyzer"]
    assert price_only["unavailable_components"] == ["clause_analyzer", "similarity_analyzer"]
    assert price_only["risk_score"] == 16.0
    assert price_only["scoring_weights"]["component_subscores"]["clause_analyzer"] is None

    # 3. No components available -> risk_score is None (never treated as zero risk)
    none_available = aggregate_tender_risk(
        clauses=[],
        similarity_result=empty_sim,
        price_result=missing_price,
        has_document_text=False,
    )
    assert none_available["analysis_status"] == "insufficient_data"
    assert none_available["risk_classification"] == "insufficient_data"
    assert none_available["analysis_coverage"] == 0.0
    assert none_available["risk_score"] is None
    assert none_available["evaluated_components"] == []
    assert len(none_available["unavailable_components"]) == 3

    # 4. All components available with zero findings
    all_clean = aggregate_tender_risk(
        clauses=[],
        similarity_result={"status": "evaluated", "corpus_status": "historical_available", "corpus_size": 3, "flags": []},
        price_result={"status": "within_expected_range", "deviation_pct": 2.5, "risk_points": 0.0, "finding": None},
        has_document_text=True,
    )
    assert all_clean["analysis_status"] == "complete"
    assert all_clean["analysis_coverage"] == 1.0
    assert all_clean["risk_score"] == 0.0
    assert all_clean["risk_classification"] == "low"
    assert all_clean["findings"] == []


def test_tender_analyze_api_and_persistence_with_historical_data(
    tender_client: tuple[TestClient, sessionmaker],
) -> None:
    client, session_factory = tender_client

    # Missing tender analysis endpoints return 404
    assert client.post(f"/api/v1/tenders/{uuid4()}/analyze").status_code == 404
    assert client.get(f"/api/v1/tenders/{uuid4()}/analysis").status_code == 404

    # Seed 2 historical tenders in the same department & currency via API
    hist_text = (
        "Section 1 Technical Scope: Supply and installation of municipal LED street lighting poles.\n\n"
        "Section 2 Qualification: Bidder must hold electrical safety certification and 3 years experience."
    )
    for idx, budget in enumerate(("100000.00", "110000.00"), start=1):
        t_resp = client.post(
            "/api/v1/tenders/",
            json={
                "reference_code": f"HIST-LED-0{idx}",
                "title": f"Historical LED Tender {idx}",
                "department": "Energy",
                "estimated_budget": budget,
                "currency": "USD",
            },
        )
        assert t_resp.status_code == 201
        tid = t_resp.json()["data"]["id"]
        up = client.post(
            f"/api/v1/tenders/{tid}/documents",
            files={"file": (f"hist_{idx}.pdf", _make_pdf_bytes(hist_text), "application/pdf")},
        )
        assert up.status_code == 201

    # Target tender: high budget vs historical Energy median (105,000), restrictive clauses, cloned text
    target_resp = client.post(
        "/api/v1/tenders/",
        json={
            "reference_code": "TND-LED-2026",
            "title": "District LED Upgrade",
            "department": "Energy",
            "estimated_budget": "180000.00",
            "currency": "USD",
        },
    )
    target_id = target_resp.json()["data"]["id"]

    # Requesting GET analysis before running POST analyze returns 404
    assert client.get(f"/api/v1/tenders/{target_id}/analysis").status_code == 404

    target_doc_text = (
        f"{hist_text}\n\n"
        "Section 3 Special Terms: Equipment must be sole brand LuminaX with no equivalents accepted, "
        "and bids must be submitted within 48 hours."
    )
    up_target = client.post(
        f"/api/v1/tenders/{target_id}/documents",
        files={"file": ("target_rfp.pdf", _make_pdf_bytes(target_doc_text), "application/pdf")},
    )
    assert up_target.status_code == 201

    analyze_resp = client.post(f"/api/v1/tenders/{target_id}/analyze")
    assert analyze_resp.status_code == 200
    report = analyze_resp.json()["data"]
    assert report["risk_score"] > 50.0
    assert report["risk_classification"] in {"elevated", "high"}
    assert len(report["restrictive_clauses"]) >= 2
    assert len(report["similarity_flags"]) >= 1
    assert report["similarity_flags"][0]["source_type"] == "historical_record"
    assert report["price_deviation_pct"] > 50.0
    assert report["price_analysis"]["status"] == "anomalous_high"
    assert report["price_analysis"]["data_used"]["sample_size"] == 2
    assert len(report["findings"]) >= 4
    assert len(report["recommendations"]) >= 1
    assert "do not constitute proof of corruption" in report["disclaimer"].lower()

    # Retrieve persisted analysis via GET endpoint
    get_resp = client.get(f"/api/v1/tenders/{target_id}/analysis")
    assert get_resp.status_code == 200
    retrieved = get_resp.json()["data"]
    assert retrieved["id"] == report["id"]
    assert retrieved["risk_score"] == report["risk_score"]
    assert retrieved["analysis_status"] == "complete"
    assert retrieved["analysis_coverage"] == 1.0
    assert retrieved["price_deviation_pct"] == report["price_deviation_pct"]
    assert retrieved["risk_classification"] == report["risk_classification"]
    assert len(retrieved["findings"]) == len(report["findings"])

    # Verify DB persistence directly
    with session_factory() as db:
        row = db.query(TenderAnalysis).filter(TenderAnalysis.tender_id == UUID(target_id)).first()
        assert row is not None
        assert row.risk_score == report["risk_score"]
        assert row.report_snapshot["analysis_status"] == "complete"
        assert len(row.restrictive_clauses) == len(report["restrictive_clauses"])
        assert len(row.similarity_flags) == len(report["similarity_flags"])

    # Historical report remains unchanged even when benchmark/corpus data changes in DB
    for idx, new_budget in enumerate(("900000.00", "950000.00", "990000.00"), start=1):
        extra = client.post(
            "/api/v1/tenders/",
            json={
                "reference_code": f"HIST-LED-LATE-{idx}",
                "title": f"Later High-Value Energy Tender {idx}",
                "department": "Energy",
                "estimated_budget": new_budget,
                "currency": "USD",
            },
        )
        assert extra.status_code == 201

    after_change = client.get(f"/api/v1/tenders/{target_id}/analysis").json()["data"]
    assert after_change["risk_score"] == report["risk_score"]
    assert after_change["price_deviation_pct"] == report["price_deviation_pct"]
    assert after_change["price_analysis"]["data_used"]["sample_size"] == 2
    assert after_change["price_analysis"]["data_used"]["benchmark_amount"] == "105000.00"
    assert after_change["similarity_analysis"]["corpus_size"] == report["similarity_analysis"]["corpus_size"]


def test_tender_analyze_api_unavailable_components_snapshot(
    tender_client: tuple[TestClient, sessionmaker],
) -> None:
    client, session_factory = tender_client

    # Tender with no document and no description -> insufficient_data, risk_score=None, price_deviation_pct=None
    t_resp = client.post(
        "/api/v1/tenders/",
        json={
            "reference_code": "TND-NODATA-01",
            "title": "Empty Scope Tender",
            "department": "Water",
            "estimated_budget": "120000.00",
            "currency": "USD",
        },
    )
    assert t_resp.status_code == 201
    tid = t_resp.json()["data"]["id"]

    analyze_resp = client.post(f"/api/v1/tenders/{tid}/analyze")
    assert analyze_resp.status_code == 200
    data = analyze_resp.json()["data"]
    assert data["risk_score"] is None
    assert data["risk_classification"] == "insufficient_data"
    assert data["analysis_status"] == "insufficient_data"
    assert data["analysis_coverage"] == 0.0
    assert data["evaluated_components"] == []
    assert data["price_deviation_pct"] is None
    assert data["price_analysis"]["status"] == "benchmark_unavailable"
    assert data["similarity_analysis"]["corpus_status"] == "empty"
    assert data["similarity_analysis"]["max_similarity_score"] is None

    # Retrieval preserves None values and snapshot
    get_resp = client.get(f"/api/v1/tenders/{tid}/analysis")
    assert get_resp.status_code == 200
    fetched = get_resp.json()["data"]
    assert fetched["risk_score"] is None
    assert fetched["price_deviation_pct"] is None
    assert fetched["analysis_status"] == "insufficient_data"

    with session_factory() as db:
        row = db.query(TenderAnalysis).filter(TenderAnalysis.tender_id == UUID(tid)).first()
        assert row is not None
        assert row.risk_score is None
        assert row.price_deviation_pct is None
