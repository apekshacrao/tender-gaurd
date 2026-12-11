# Owner: Shared | Module: Phase 5 End-to-End Lifecycle Integration
from collections.abc import Generator
from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient
import pymupdf
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import User
from app.core.config import settings
from app.database.base import Base
from app.database.session import get_db
from app.main import create_app


def _make_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(50, 50, 545, 780), text)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture()
def e2e_client(tmp_path, monkeypatch) -> Generator[tuple[TestClient, str, str], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    monkeypatch.setattr(settings, "STORAGE_PATH", str(tmp_path / "storage"))

    with TestingSessionLocal() as db:
        officer = User(
            id=uuid4(),
            email="e2e.officer@example.com",
            full_name="E2E Officer",
            hashed_password="not-a-real-password",
            role="supervisor",
        )
        db.add(officer)
        db.commit()
        officer_id = str(officer.id)

    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        # Register a supplier company for contract linkage
        comp_res = client.post(
            "/api/v1/bidders/companies",
            json={
                "name": "Bharat Grid Works Ltd",
                "registration_number": "CIN-E2E-001",
            },
        )
        assert comp_res.status_code == 201
        company_id = comp_res.json()["data"]["id"]
        yield client, officer_id, company_id

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_complete_cross_module_procurement_lifecycle_and_central_audit_trail(
    e2e_client: tuple[TestClient, str, str],
) -> None:
    client, officer_id, company_id = e2e_client

    # 1. Tender creation -> PDF v1 -> analysis -> finding decision -> PDF v2 -> approval
    t_res = client.post(
        "/api/v1/tenders/",
        json={
            "reference_code": "TND-E2E-001",
            "title": "Substation Upgrade",
            "department": "Energy",
            "estimated_budget": "1000000.00",
            "currency": "INR",
        },
    )
    assert t_res.status_code == 201
    tender_id = t_res.json()["data"]["id"]

    up1 = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("v1.pdf", _make_pdf("Equipment must be sole brand VoltMax."), "application/pdf")},
    )
    assert up1.status_code == 201

    an1 = client.post(f"/api/v1/tenders/{tender_id}/analyze")
    assert an1.status_code == 200
    review1 = client.get(f"/api/v1/tenders/{tender_id}/review").json()["data"]
    finding_id = review1["finding_reviews"][0]["id"]

    dec1 = client.post(
        f"/api/v1/tenders/{tender_id}/findings/{finding_id}/decision",
        json={"decision": "revision_requested", "comment": "Remove sole-brand lock."},
    )
    assert dec1.status_code == 200

    up2 = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("v2.pdf", _make_pdf("Equipment must meet IEC-61850 standards; equivalents accepted."), "application/pdf")},
    )
    assert up2.status_code == 201

    pub = client.patch(
        f"/api/v1/tenders/{tender_id}/status",
        json={"publication_status": "approved_for_publication", "reason": "All brand restrictions resolved."},
    )
    assert pub.status_code == 200

    # 2. Escalate to Investigation case -> upload evidence -> verify -> close -> dossier
    case_res = client.post(
        "/api/v1/investigations/cases",
        json={
            "source_module": "tender",
            "source_alert_id": finding_id,
            "tender_id": tender_id,
            "case_title": "Post-review audit of initial brand clause",
            "priority": "medium",
        },
    )
    assert case_res.status_code == 201
    case_id = case_res.json()["data"]["id"]

    ev_res = client.post(
        f"/api/v1/investigations/cases/{case_id}/evidence/upload",
        data={"evidence_type": "tender_document", "description": "Revised RFP v2"},
        files={"file": ("v2_check.txt", b"Equivalent clause verified.", "text/plain")},
    )
    assert ev_res.status_code == 201

    close_res = client.patch(
        f"/api/v1/investigations/cases/{case_id}/status",
        json={"case_status": "closed", "officer_id": officer_id, "remarks": "Clause remediated prior to publication."},
    )
    assert close_res.status_code == 200

    # 3. Awarded contract -> pending variation -> approve -> performance report
    ctr_res = client.post(
        "/api/v1/contracts/",
        json={
            "contract_number": "CTR-E2E-001",
            "tender_id": tender_id,
            "company_id": company_id,
            "title": "Substation Upgrade Execution",
            "original_value": "1000000.00",
            "currency": "INR",
        },
    )
    assert ctr_res.status_code == 201
    contract_id = ctr_res.json()["data"]["id"]

    chg_res = client.post(
        f"/api/v1/contracts/{contract_id}/changes",
        json={
            "change_type": "financial_variation",
            "description": "Transformer capacity upgrade",
            "cost_delta": "150000.00",
        },
    )
    assert chg_res.status_code == 201
    change_id = chg_res.json()["data"]["id"]

    chg_app = client.post(
        f"/api/v1/contracts/{contract_id}/changes/{change_id}/decision",
        json={"decision": "approved", "reason": "Grid load study approved."},
    )
    assert chg_app.status_code == 200

    perf = client.get(f"/api/v1/contracts/{contract_id}/performance-report").json()["data"]
    assert Decimal(perf["current_approved_value"]) == Decimal("1150000.00")
    assert Decimal(perf["cumulative_variation_pct"]) == Decimal("15.00")

    # 4. Central Audit Trail captures events across Tender, Investigation, and Contracts
    audit_res = client.get("/api/v1/audit/events?page=1&page_size=50")
    assert audit_res.status_code == 200
    actions = {ev["action"] for ev in audit_res.json()["data"]["items"]}
    assert "TENDER_FINDING_REVISION_REQUESTED" in actions
    assert "TENDER_PUBLICATION_DECISION" in actions
    assert "INVESTIGATION_CASE_CREATED" in actions
    assert "INVESTIGATION_STATUS_CHANGED" in actions
    assert "CONTRACT_REGISTERED" in actions
    assert "CONTRACT_CHANGE_APPROVED" in actions
