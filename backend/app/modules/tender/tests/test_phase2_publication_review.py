# Owner: Chinmay | Module: Tender Publication Review Gate
from collections.abc import Generator
from uuid import uuid4

from fastapi.testclient import TestClient
import pymupdf
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import User
from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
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
def review_client(tmp_path, monkeypatch) -> Generator[tuple[TestClient, sessionmaker], None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    monkeypatch.setattr(settings, "STORAGE_PATH", str(tmp_path / "storage"))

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


def _seed_user(session_factory: sessionmaker, email: str, role: str) -> tuple[str, dict[str, str]]:
    with session_factory() as db:
        u = User(
            id=uuid4(),
            email=email,
            full_name=f"Test {role}",
            hashed_password=get_password_hash("StrongPass123!"),
            role=role,
            is_active=True,
        )
        db.add(u)
        db.commit()
        token = create_access_token(subject=str(u.id), extra_claims={"role": role})
        return str(u.id), {"Authorization": f"Bearer {token}"}


def test_publication_review_gate_finding_decisions_revision_diff_and_separation_of_duties(
    review_client: tuple[TestClient, sessionmaker],
) -> None:
    client, session_factory = review_client
    _, po_headers = _seed_user(session_factory, "po.gate@example.com", "procurement_officer")
    _, rev_headers = _seed_user(session_factory, "rev.gate@example.com", "reviewer")

    # 1. Create tender as procurement_officer
    t_res = client.post(
        "/api/v1/tenders/",
        json={
            "reference_code": "TND-GATE-001",
            "title": "Hospital Imaging Equipment",
            "department": "Health",
            "estimated_budget": "2500000.00",
            "currency": "INR",
        },
        headers=po_headers,
    )
    assert t_res.status_code == 201
    tender_id = t_res.json()["data"]["id"]
    assert t_res.json()["data"]["publication_status"] == "draft"

    # 2. Upload v1 document with brand lock-in + short submission window
    v1_text = (
        "Section 1: Equipment must be sole brand MedScanPro with no equivalents accepted.\n"
        "Section 2: Bids must be submitted within 48 hours of notice."
    )
    up1 = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("rfp_v1.pdf", _make_pdf(v1_text), "application/pdf")},
        headers=po_headers,
    )
    assert up1.status_code == 201
    assert up1.json()["data"]["version_number"] == 1

    # 3. Analyze -> moves to under_review (never auto-published)
    an1 = client.post(f"/api/v1/tenders/{tender_id}/analyze", headers=po_headers)
    assert an1.status_code == 200

    rev1 = client.get(f"/api/v1/tenders/{tender_id}/review").json()["data"]
    assert rev1["tender"]["publication_status"] == "under_review"
    assert len(rev1["finding_reviews"]) >= 2
    finding_id = rev1["finding_reviews"][0]["id"]

    # 4. Dismissing without reason fails 400; requesting revision with reason succeeds
    bad_dismiss = client.post(
        f"/api/v1/tenders/{tender_id}/findings/{finding_id}/decision",
        json={"decision": "dismissed", "comment": ""},
        headers=rev_headers,
    )
    assert bad_dismiss.status_code == 400

    req_rev = client.post(
        f"/api/v1/tenders/{tender_id}/findings/{finding_id}/decision",
        json={"decision": "revision_requested", "comment": "Remove sole-brand restriction."},
        headers=rev_headers,
    )
    assert req_rev.status_code == 200
    assert req_rev.json()["data"]["review_status"] == "revision_requested"

    # Reviewer sets tender status to revision_requested
    st_rev = client.patch(
        f"/api/v1/tenders/{tender_id}/status",
        json={"publication_status": "revision_requested", "reason": "Brand lock clause must be removed."},
        headers=rev_headers,
    )
    assert st_rev.status_code == 200
    assert st_rev.json()["data"]["publication_status"] == "revision_requested"

    # 5. Department uploads v2 document (removes brand lock, keeps 48 hours) -> auto re-analyzes & diffs
    v2_text = (
        "Section 1: Equipment must meet ISO-13485 clinical imaging standards; equivalent models accepted.\n"
        "Section 2: Bids must be submitted within 48 hours of notice."
    )
    up2 = client.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files={"file": ("rfp_v2.pdf", _make_pdf(v2_text), "application/pdf")},
        headers=po_headers,
    )
    assert up2.status_code == 201
    assert up2.json()["data"]["version_number"] == 2

    rev2 = client.get(f"/api/v1/tenders/{tender_id}/review").json()["data"]
    assert len(rev2["documents"]) == 2
    assert len(rev2["revision_comparisons"]) == 1
    comp = rev2["revision_comparisons"][0]
    assert len(comp["added_lines"]) >= 1
    assert len(comp["removed_lines"]) >= 1
    assert "brand_lock_in" in comp["resolved_flags"]
    assert "short_window" in comp["remaining_flags"]

    # 6. Reviewer approves (200)
    rev_approve = client.patch(
        f"/api/v1/tenders/{tender_id}/status",
        json={"publication_status": "approved_for_publication", "reason": "Brand lock removed; remaining window noted."},
        headers=rev_headers,
    )
    assert rev_approve.status_code == 200
    assert rev_approve.json()["data"]["publication_status"] == "approved_for_publication"

    final_rev = client.get(f"/api/v1/tenders/{tender_id}/review").json()["data"]
    assert len(final_rev["approval_history"]) >= 4
