# Owner: Sushanth | Module: Investigation
from collections.abc import Iterator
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
def api_context() -> Iterator[tuple[TestClient, str, str]]:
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
            email=f"{uuid4()}@example.test",
            full_name="Contract Test Officer",
            hashed_password="not-a-real-password",
            role="vigilance_officer",
        )
        tender = Tender(
            id=uuid4(),
            reference_code=f"CONTRACT-TEST-{uuid4().hex[:8]}",
            title="Shared API Contract Test Tender",
            department="Contract Test Department",
            estimated_budget=4500000,
            created_by=officer.id,
        )
        db.add_all([officer, tender])
        db.commit()
        officer_id = str(officer.id)
        tender_id = str(tender.id)

    app = FastAPI()
    app.include_router(router, prefix="/api/v1")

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


def _bidder_alert_payload(tender_id: str) -> dict:
    return {
        "alert_id": str(uuid4()),
        "tender_id": tender_id,
        "alert_type": "repeated_bidder_relationship",
        "risk_score": 88.5,
        "involved_company_ids": [str(uuid4()), str(uuid4())],
        "detected_patterns": ["shared_submission_ip", "identical_document_metadata"],
        "supporting_evidence": [
            {
                "type": "network_and_identity",
                "reference_id": str(uuid4()),
                "description": "Three bidders submitted bids from a shared IP address.",
            }
        ],
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def test_contract_8b_bidder_alert_payload(
    api_context: tuple[TestClient, str, str],
) -> None:
    client, tender_id, _ = api_context

    response = client.post(
        "/api/v1/investigations/ingest/bidder-alert",
        json=_bidder_alert_payload(tender_id),
    )

    assert response.status_code == 201
    envelope = response.json()
    assert set(envelope) == {"success", "message", "data", "error"}
    assert envelope["success"] is True
    assert isinstance(envelope["message"], str) and envelope["message"]
    assert isinstance(envelope["data"], dict)
    assert envelope["error"] is None


def test_contract_8d_contract_alert_payload(
    api_context: tuple[TestClient, str, str],
) -> None:
    client, tender_id, _ = api_context
    contract_id = str(uuid4())
    payload = {
        "contract_id": contract_id,
        "tender_id": tender_id,
        "company_id": str(uuid4()),
        "alert_type": "unusual_cost_increase",
        "risk_score": 82.0,
        "detected_changes": {
            "original_value": 4500000,
            "revised_value": 5600000,
            "percentage_increase": 24.44,
        },
        "supporting_evidence": [
            {
                "type": "contract_amendment",
                "reference_id": contract_id,
                "description": "Two deadline extensions without Liquidated Damages.",
            }
        ],
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    response = client.post(
        "/api/v1/investigations/ingest/contract-alert",
        json=payload,
    )

    assert response.status_code == 201
    assert response.json()["data"]["source_module"] == "contracts"


def test_section_9_paginated_list_format(
    api_context: tuple[TestClient, str, str],
) -> None:
    client, _, _ = api_context

    response = client.get(
        "/api/v1/investigations/cases",
        params={"page": 1, "page_size": 5},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert {"items", "total", "page", "page_size"} <= data.keys()
    assert data["page"] == 1
    assert data["page_size"] == 5
    assert isinstance(data["items"], list)
    assert isinstance(data["total"], int)


def test_section_10_shared_enum_transitions(
    api_context: tuple[TestClient, str, str],
) -> None:
    client, tender_id, officer_id = api_context
    create_response = client.post(
        "/api/v1/investigations/ingest/bidder-alert",
        json=_bidder_alert_payload(tender_id),
    )
    assert create_response.status_code == 201
    case_id = create_response.json()["data"]["id"]
    observed_statuses = [create_response.json()["data"]["case_status"]]

    for next_status in (
        "assigned",
        "investigating",
        "pending_information",
        "closed",
        "dismissed",
    ):
        response = client.patch(
            f"/api/v1/investigations/cases/{case_id}/status",
            json={
                "case_status": next_status,
                "officer_id": officer_id,
                "remarks": f"Transitioned to {next_status}.",
            },
        )
        assert response.status_code == 200
        observed_statuses.append(response.json()["data"]["case_status"])

    assert observed_statuses == [
        "open",
        "assigned",
        "investigating",
        "pending_information",
        "closed",
        "dismissed",
    ]

    final_response = client.get(f"/api/v1/investigations/cases/{case_id}")
    assert final_response.status_code == 200
    audit_logs = final_response.json()["data"]["logs"]
    status_logs = [log for log in audit_logs if log["action"] == "STATUS_CHANGED"]
    assert len(status_logs) == 5
    assert all(log["officer_id"] == officer_id for log in status_logs)


def test_section_10_shared_verification_enum_states(
    api_context: tuple[TestClient, str, str],
) -> None:
    client, tender_id, officer_id = api_context
    create_response = client.post(
        "/api/v1/investigations/ingest/bidder-alert",
        json=_bidder_alert_payload(tender_id),
    )
    assert create_response.status_code == 201
    case_id = create_response.json()["data"]["id"]

    evidence_response = client.post(
        f"/api/v1/investigations/cases/{case_id}/evidence",
        json={
            "evidence_type": "document",
            "description": "Verification state test evidence",
        },
    )
    assert evidence_response.status_code == 201
    evidence_id = evidence_response.json()["data"]["id"]

    observed_statuses = []
    for verification_status in (
        "unverified",
        "under_review",
        "verified",
        "rejected",
    ):
        response = client.patch(
            f"/api/v1/investigations/cases/{case_id}/evidence/{evidence_id}/verify",
            json={
                "verification_status": verification_status,
                "officer_id": officer_id,
                "remarks": f"Verification status set to {verification_status}.",
            },
        )
        assert response.status_code == 200
        observed_statuses.append(response.json()["data"]["verification_status"])

    assert observed_statuses == [
        "unverified",
        "under_review",
        "verified",
        "rejected",
    ]
