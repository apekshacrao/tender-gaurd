# Owner: Apeksha | Module: Contract Variation Oversight
from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.database.session import get_db
from app.main import create_app
from app.modules.bidder.models import Company
from app.modules.tender.models import Tender


@pytest.fixture()
def oversight_client() -> Generator[tuple[TestClient, str, str], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    with TestingSessionLocal() as db:
        tender = Tender(
            id=uuid4(),
            reference_code="TND-CTR-001",
            title="Highway Bridge Contract Tender",
            department="PWD",
            estimated_budget=Decimal("1000000.00"),
        )
        company = Company(
            id=uuid4(),
            name="Apex Infra Pvt Ltd",
            registration_number="CIN-APEX-001",
        )
        db.add_all([tender, company])
        db.commit()
        tender_id = str(tender.id)
        company_id = str(company.id)

    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, tender_id, company_id

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_contract_variation_approval_workflow_and_performance_report(
    oversight_client: tuple[TestClient, str, str],
) -> None:
    client, tender_id, company_id = oversight_client

    # 1. Register contract
    c_res = client.post(
        "/api/v1/contracts/",
        json={
            "contract_number": "CTR-OV-001",
            "tender_id": tender_id,
            "company_id": company_id,
            "title": "Bridge Strengthening Works",
            "original_value": "1000000.00",
            "currency": "INR",
        },
    )
    assert c_res.status_code == 201
    contract_id = c_res.json()["data"]["id"]

    # 2. Submit pending change request (+20% = 200,000) -> baseline MUST remain 1,000,000
    ext_date = (datetime.now(timezone.utc) + timedelta(days=90)).isoformat()
    ch1 = client.post(
        f"/api/v1/contracts/{contract_id}/changes",
        json={
            "change_type": "financial_variation",
            "description": "Additional steel reinforcement",
            "cost_delta": "200000.00",
            "new_end_date": ext_date,
            "requested_by": "Site Engineer",
        },
    )
    assert ch1.status_code == 201
    ch1_data = ch1.json()["data"]
    assert ch1_data["approval_status"] == "pending"
    assert ch1_data["proposed_revised_value"] == "1200000.00"
    assert ch1_data["variation_pct"] == "20.00"

    baseline_check = client.get(f"/api/v1/contracts/{contract_id}").json()["data"]
    assert baseline_check["current_value"] == "1000000.00"

    # 3. Submit second change request and reject it -> baseline MUST stay unchanged
    ch2 = client.post(
        f"/api/v1/contracts/{contract_id}/changes",
        json={
            "change_type": "scope_variation",
            "description": "Unjustified extra landscaping",
            "cost_delta": "50000.00",
        },
    )
    ch2_id = ch2.json()["data"]["id"]
    rej = client.post(
        f"/api/v1/contracts/{contract_id}/changes/{ch2_id}/decision",
        json={"decision": "rejected", "reason": "Out of original tender scope.", "decided_by": "Chief Reviewer"},
    )
    assert rej.status_code == 200
    assert rej.json()["data"]["approval_status"] == "rejected"
    assert client.get(f"/api/v1/contracts/{contract_id}").json()["data"]["current_value"] == "1000000.00"

    # 4. Approve ch1 -> baseline updates to 1,200,000.00 and expected_end_date updates
    app_res = client.post(
        f"/api/v1/contracts/{contract_id}/changes/{ch1_data['id']}/decision",
        json={"decision": "approved", "reason": "Structural audit confirmed necessity.", "decided_by": "Finance Director"},
    )
    assert app_res.status_code == 200
    assert app_res.json()["data"]["approval_status"] == "approved"
    assert client.get(f"/api/v1/contracts/{contract_id}").json()["data"]["current_value"] == "1200000.00"

    # 5. Performance report reflects approved/rejected counts, cumulative variation 20.00%, and alerts
    rep = client.get(f"/api/v1/contracts/{contract_id}/performance-report")
    assert rep.status_code == 200
    rep_data = rep.json()["data"]
    assert rep_data["original_value"] == "1000000.00"
    assert rep_data["current_approved_value"] == "1200000.00"
    assert rep_data["cumulative_approved_variation"] == "200000.00"
    assert rep_data["cumulative_variation_pct"] == "20.00"
    assert len(rep_data["approved_changes"]) == 1
    assert len(rep_data["rejected_changes"]) == 1
    assert len(rep_data["oversight_alerts"]) >= 2
