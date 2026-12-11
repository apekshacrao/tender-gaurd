# Owner: Sushanth | Module: Investigation
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import User
from app.core.security import create_access_token
from app.database.base import Base
from app.database.session import get_db
from app.modules.investigation.router import router
from app.modules.tender.models import Tender


@pytest.fixture
def investigation_client() -> tuple[TestClient, str, str]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    test_session_factory = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
        expire_on_commit=False,
    )

    with test_session_factory() as db:
        officer = User(
            id=uuid4(),
            email="officer@example.test",
            full_name="Test Officer",
            hashed_password="not-a-real-password",
            role="vigilance_officer",
        )
        tender = Tender(
            id=uuid4(),
            reference_code="TEST-TENDER-001",
            title="Investigation Test Tender",
            department="Test Department",
            estimated_budget=100000,
            created_by=officer.id,
        )
        db.add_all([officer, tender])
        db.commit()
        officer_id = str(officer.id)
        tender_id = str(tender.id)

    app = FastAPI()
    app.include_router(router)

    def override_get_db():
        with test_session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    token = create_access_token(subject=officer_id, extra_claims={"role": "vigilance_officer"})
    with TestClient(app, headers={"Authorization": f"Bearer {token}"}) as client:
        yield client, tender_id, officer_id

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def _bidder_alert_payload(tender_id: str, alert_id: str | None = None) -> dict:
    return {
        "alert_id": alert_id or str(uuid4()),
        "tender_id": tender_id,
        "alert_type": "bid coordination",
        "risk_score": 88,
        "involved_company_ids": [],
        "detected_patterns": ["shared directors across bidders"],
        "supporting_evidence": [],
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def test_ingest_bidder_alert_creates_case(
    investigation_client: tuple[TestClient, str, str],
) -> None:
    client, tender_id, _ = investigation_client

    response = client.post(
        "/investigations/ingest/bidder-alert",
        json=_bidder_alert_payload(tender_id),
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["priority"] == "critical"
    assert len(data["evidence_items"]) >= 1


def test_duplicate_alert_ingestion_is_idempotent(
    investigation_client: tuple[TestClient, str, str],
) -> None:
    client, tender_id, _ = investigation_client
    alert_payload = _bidder_alert_payload(tender_id)

    first_response = client.post(
        "/investigations/ingest/bidder-alert",
        json=alert_payload,
    )
    second_response = client.post(
        "/investigations/ingest/bidder-alert",
        json=alert_payload,
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 201
    assert first_response.json()["data"]["id"] == second_response.json()["data"]["id"]


def test_assign_officer_updates_status_and_logs(
    investigation_client: tuple[TestClient, str, str],
) -> None:
    client, tender_id, officer_id = investigation_client
    case_response = client.post(
        "/investigations/ingest/bidder-alert",
        json=_bidder_alert_payload(tender_id),
    )
    case_id = case_response.json()["data"]["id"]

    response = client.post(
        f"/investigations/cases/{case_id}/assign",
        json={"officer_id": officer_id, "remarks": "Assigned for review"},
    )

    assert response.status_code == 200
    case_data = response.json()["data"]
    assert case_data["case_status"] == "assigned"
    assert any(log["action"] == "OFFICER_ASSIGNED" for log in case_data["logs"])


def test_add_evidence_and_update_status(
    investigation_client: tuple[TestClient, str, str],
) -> None:
    client, tender_id, officer_id = investigation_client
    case_response = client.post(
        "/investigations/ingest/bidder-alert",
        json=_bidder_alert_payload(tender_id),
    )
    case_id = case_response.json()["data"]["id"]

    evidence_response = client.post(
        f"/investigations/cases/{case_id}/evidence",
        json={
            "evidence_type": "document",
            "description": "Original bid document",
            "source_reference": "bid-document-1",
        },
    )
    assert evidence_response.status_code == 201
    evidence_id = evidence_response.json()["data"]["id"]

    verification_response = client.patch(
        f"/investigations/cases/{case_id}/evidence/{evidence_id}/verify",
        json={
            "verification_status": "verified",
            "officer_id": officer_id,
            "remarks": "Document authenticity confirmed",
        },
    )
    assert verification_response.status_code == 200
    assert verification_response.json()["data"]["verification_status"] == "verified"

    status_response = client.patch(
        f"/investigations/cases/{case_id}/status",
        json={
            "case_status": "investigating",
            "officer_id": officer_id,
            "remarks": "Review in progress",
        },
    )

    assert status_response.status_code == 200
    assert status_response.json()["data"]["case_status"] == "investigating"


def test_ai_brief_offline_fallback(
    investigation_client: tuple[TestClient, str, str],
) -> None:
    client, tender_id, _ = investigation_client
    case_response = client.post(
        "/investigations/ingest/bidder-alert",
        json=_bidder_alert_payload(tender_id),
    )
    case_id = case_response.json()["data"]["id"]

    response = client.get(f"/investigations/cases/{case_id}/ai-brief")

    assert response.status_code == 200
    brief = response.json()["data"]
    assert isinstance(brief["summary"], str)
    assert brief["summary"].strip()
