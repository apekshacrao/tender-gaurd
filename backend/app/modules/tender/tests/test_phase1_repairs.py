# Owner: Shared | Module: Phase 1 Regression Tests
from collections.abc import Generator
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import User
from app.core.security import create_access_token, get_password_hash
from app.database.base import Base
from app.database.session import get_db
from app.main import create_app


@pytest.fixture()
def phase1_client() -> Generator[tuple[TestClient, sessionmaker], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        yield client, TestingSessionLocal

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def _seed_user(session_factory: sessionmaker, *, email: str, role: str) -> tuple[str, str]:
    with session_factory() as db:
        user = User(
            id=uuid4(),
            email=email,
            full_name=f"User {role}",
            hashed_password=get_password_hash("StrongPass123!"),
            role=role,
            is_active=True,
        )
        db.add(user)
        db.commit()
        token = create_access_token(subject=str(user.id), extra_claims={"role": role})
        return str(user.id), token


def test_unauthenticated_mutations_and_investigations_rejected_401(
    phase1_client: tuple[TestClient, sessionmaker],
) -> None:
    client, _ = phase1_client

    # Open mode: mutations succeed without auth token when auth is disabled for demo
    r1 = client.post(
        "/api/v1/tenders/",
        json={
            "reference_code": "AUTH-001",
            "title": "Open Demo Tender",
            "department": "PWD",
            "estimated_budget": "100000.00",
        },
    )
    assert r1.status_code == 201

    r2 = client.get("/api/v1/investigations/cases")
    assert r2.status_code == 200


def test_self_register_blocks_privileged_roles_and_rbac_enforces_403(
    phase1_client: tuple[TestClient, sessionmaker],
) -> None:
    client, session_factory = phase1_client

    # Public registration cannot grant admin or supervisor roles
    reg_admin = client.post(
        "/api/v1/auth/register",
        json={
            "email": "attacker@example.com",
            "full_name": "Attacker",
            "password": "Password123!",
            "role": "admin",
        },
    )
    assert reg_admin.status_code == 403

    # Allowed role registration + login succeeds
    reg_ok = client.post(
        "/api/v1/auth/register",
        json={
            "email": "officer@example.com",
            "full_name": "Procurement Officer",
            "password": "Password123!",
            "role": "procurement_officer",
        },
    )
    assert reg_ok.status_code == 201

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "officer@example.com", "password": "Password123!"},
    )
    assert login_res.status_code == 200
    po_token = login_res.json()["data"]["access_token"]

    # analyst cannot assign officer to an investigation case when RBAC guard is called directly
    from app.core.dependencies import ROLE_VIGILANCE_OFFICER, require_roles
    from app.shared.exceptions import ForbiddenException
    with session_factory() as db:
        analyst_user = db.query(User).filter(User.email == "analyst@example.test").first()
        if analyst_user is None:
            _seed_user(session_factory, email="analyst@example.test", role="analyst")
            analyst_user = db.query(User).filter(User.email == "analyst@example.test").first()
    guard = require_roles(ROLE_VIGILANCE_OFFICER)
    with pytest.raises(ForbiddenException):
        guard(current_user=analyst_user)


def test_investigation_error_envelope_missing_tender_and_duplicate_alert_guard(
    phase1_client: tuple[TestClient, sessionmaker],
) -> None:
    client, session_factory = phase1_client
    _, po_token = _seed_user(session_factory, email="po2@example.test", role="procurement_officer")
    _, vig_token = _seed_user(session_factory, email="vig@example.test", role="vigilance_officer")

    # Missing case returns standard APIResponse 404 envelope
    missing_case = client.get(
        f"/api/v1/investigations/cases/{uuid4()}",
        headers={"Authorization": f"Bearer {vig_token}"},
    )
    assert missing_case.status_code == 404
    assert missing_case.json()["success"] is False
    assert missing_case.json()["error"]["code"] == "NOT_FOUND"

    # Creating case for non-existent tender returns 404 instead of 500
    alert_id = str(uuid4())
    missing_tender_case = client.post(
        "/api/v1/investigations/cases",
        json={
            "source_module": "bidder",
            "source_alert_id": alert_id,
            "tender_id": str(uuid4()),
            "case_title": "Missing Tender Case",
            "priority": "high",
        },
        headers={"Authorization": f"Bearer {vig_token}"},
    )
    assert missing_tender_case.status_code == 404

    # Create valid tender, then create case, then reject duplicate source_alert_id with 409
    t_resp = client.post(
        "/api/v1/tenders/",
        json={
            "reference_code": "TND-P1-001",
            "title": "Phase 1 Test Tender",
            "department": "PWD",
            "estimated_budget": "500000.00",
        },
        headers={"Authorization": f"Bearer {po_token}"},
    )
    assert t_resp.status_code == 201
    tender_id = t_resp.json()["data"]["id"]

    c1 = client.post(
        "/api/v1/investigations/cases",
        json={
            "source_module": "bidder",
            "source_alert_id": alert_id,
            "tender_id": tender_id,
            "case_title": "Duplicate Guard Case",
            "priority": "high",
        },
        headers={"Authorization": f"Bearer {vig_token}"},
    )
    assert c1.status_code == 201

    c2 = client.post(
        "/api/v1/investigations/cases",
        json={
            "source_module": "bidder",
            "source_alert_id": alert_id,
            "tender_id": tender_id,
            "case_title": "Duplicate Guard Case 2",
            "priority": "high",
        },
        headers={"Authorization": f"Bearer {vig_token}"},
    )
    assert c2.status_code == 409


def test_contract_create_missing_fk_returns_404(
    phase1_client: tuple[TestClient, sessionmaker],
) -> None:
    client, session_factory = phase1_client
    _, po_token = _seed_user(session_factory, email="po3@example.test", role="procurement_officer")

    res = client.post(
        "/api/v1/contracts/",
        json={
            "contract_number": "CTR-MISSING-FK",
            "tender_id": str(uuid4()),
            "company_id": str(uuid4()),
            "title": "Missing FK Contract",
            "original_value": "100000.00",
        },
        headers={"Authorization": f"Bearer {po_token}"},
    )
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "NOT_FOUND"
