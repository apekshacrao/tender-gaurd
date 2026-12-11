# Owner: Sushanth | Module: Investigation Workbench
from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import User
from app.core.config import settings
from app.database.base import Base
from app.database.session import get_db
from app.main import create_app
from app.modules.tender.models import Tender


@pytest.fixture()
def workbench_client(tmp_path, monkeypatch) -> Generator[tuple[TestClient, str, str], None, None]:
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
            email="vig.workbench@example.com",
            full_name="Vigilance Officer",
            hashed_password="not-a-real-password",
            role="vigilance_officer",
        )
        tender = Tender(
            id=uuid4(),
            reference_code="TND-WB-001",
            title="Workbench Test Tender",
            department="PWD",
            estimated_budget=500000,
            created_by=officer.id,
        )
        db.add_all([officer, tender])
        db.commit()
        officer_id = str(officer.id)
        tender_id = str(tender.id)

    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, tender_id, officer_id

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_investigation_workbench_tender_source_evidence_file_and_disposition(
    workbench_client: tuple[TestClient, str, str],
) -> None:
    client, tender_id, officer_id = workbench_client
    due = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()

    # 1. Create case from tender alert source with case_number & description
    c_res = client.post(
        "/api/v1/investigations/cases",
        json={
            "source_module": "tender",
            "source_alert_id": str(uuid4()),
            "tender_id": tender_id,
            "case_title": "Restrictive Specification Escalation",
            "description": "Escalated from Tender Publication Review Gate.",
            "priority": "high",
            "due_date": due,
        },
    )
    assert c_res.status_code == 201
    case_data = c_res.json()["data"]
    case_id = case_data["id"]
    assert case_data["case_number"].startswith("CASE-")
    assert case_data["source_module"] == "tender"

    # 2. Assign officer with priority & due date
    a_res = client.post(
        f"/api/v1/investigations/cases/{case_id}/assign",
        json={
            "officer_id": officer_id,
            "priority": "critical",
            "due_date": due,
            "remarks": "Assigned for priority specification audit.",
        },
    )
    assert a_res.status_code == 200
    assert a_res.json()["data"]["priority"] == "critical"
    assert a_res.json()["data"]["case_status"] == "assigned"

    # 3. Upload evidence file -> verify checksum, no raw file_path leaked, download works
    up_res = client.post(
        f"/api/v1/investigations/cases/{case_id}/evidence/upload",
        data={
            "evidence_type": "tender_document",
            "description": "Original tender specification excerpt",
            "linked_finding": "brand_lock_in",
        },
        files={"file": ("spec_excerpt.txt", b"Sole brand requirement evidence.", "text/plain")},
    )
    assert up_res.status_code == 201
    ev = up_res.json()["data"]
    assert ev["file_name"] == "spec_excerpt.txt"
    assert len(ev["checksum_sha256"]) == 64
    assert "file_path" not in ev

    dl_res = client.get(f"/api/v1/investigations/cases/{case_id}/evidence/{ev['id']}/download")
    assert dl_res.status_code == 200
    assert dl_res.content == b"Sole brand requirement evidence."

    # 4. Closing without reason fails 400; closing with documented reason succeeds
    bad_close = client.patch(
        f"/api/v1/investigations/cases/{case_id}/status",
        json={"case_status": "closed", "officer_id": officer_id, "remarks": ""},
    )
    assert bad_close.status_code == 400

    good_close = client.patch(
        f"/api/v1/investigations/cases/{case_id}/status",
        json={
            "case_status": "closed",
            "officer_id": officer_id,
            "remarks": "Specification revised; no further action required.",
        },
    )
    assert good_close.status_code == 200
    assert good_close.json()["data"]["disposition_reason"] == "Specification revised; no further action required."

    # 5. Structured dossier report includes case_number & evidence_inventory
    rep = client.get(f"/api/v1/investigations/cases/{case_id}/dossier-report")
    assert rep.status_code == 200
    assert rep.json()["data"]["case_number"] == case_data["case_number"]
    assert len(rep.json()["data"]["evidence_inventory"]) == 1
