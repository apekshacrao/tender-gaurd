# Owner: Sushanth | Module: Investigation
import json
from datetime import datetime, timezone
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.modules.investigation.ai.alert_explainer import explain_alert_context
from app.modules.investigation.case_generator import (
    build_case_from_bidder_alert,
    build_case_from_contract_alert,
    generate_case_number,
    score_to_priority,
)
from app.modules.investigation.ai.evidence_summarizer import summarize_evidence_bundle
from app.modules.investigation.ai.report_generator import generate_vigilance_dossier
from app.modules.investigation.evidence_manager import EvidenceManager
from app.modules.investigation.models import Evidence, InvestigationCase
from app.modules.investigation.schemas import (
    BidderAlertPayload,
    CaseCreateRequest,
    ContractAlertPayload,
    EvidenceCreateRequest,
    EvidenceVerifyRequest,
    StatusUpdateRequest,
    SupportingEvidencePayload,
)
from app.modules.investigation.service import InvestigationService
from app.shared.enums import InvestigationStatus, VerificationStatus


def test_generate_case_number_format() -> None:
    case_num = generate_case_number()
    assert case_num.startswith("CASE-")
    assert len(case_num.split("-")) == 3


def test_service_returns_existing_case_for_duplicate_bidder_alert(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = Mock()
    existing_case = Mock()
    repo.get_by_source_alert.return_value = existing_case
    monkeypatch.setattr(
        "app.modules.investigation.service.InvestigationRepository",
        lambda db: repo,
    )
    service = InvestigationService(Mock())
    alert = BidderAlertPayload(
        alert_id=uuid4(),
        tender_id=uuid4(),
        alert_type="bid coordination",
        risk_score=90,
        created_at=datetime.now(timezone.utc),
    )

    assert service.ingest_bidder_alert(alert) is existing_case
    repo.get_by_source_alert.assert_called_once_with("bidder", alert.alert_id)
    repo.create_case.assert_not_called()


def test_service_creates_case_with_initial_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = Mock()
    repo.create_case.side_effect = lambda case, evidence_list: case
    monkeypatch.setattr(
        "app.modules.investigation.service.InvestigationRepository",
        lambda db: repo,
    )
    service = InvestigationService(Mock())
    payload = CaseCreateRequest(
        source_module="contracts",
        source_alert_id=uuid4(),
        tender_id=uuid4(),
        case_title="Contract amendment review",
        initial_evidence=[
            SupportingEvidencePayload(
                type="contract_amendment",
                reference_id=uuid4(),
                description="Deadline extended",
            )
        ],
    )

    created = service.create_case(payload)

    case, evidence_list = repo.create_case.call_args.args
    assert created is case
    assert case.source_module == "contracts"
    assert case.case_title == "Contract amendment review"
    assert evidence_list[0].evidence_type == "contract_amendment"
    assert evidence_list[0].source_reference == str(
        payload.initial_evidence[0].reference_id
    )


def test_service_status_update_records_audit_log(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = Mock()
    case_id = uuid4()
    case = InvestigationCase(
        id=case_id,
        source_module="bidder",
        source_alert_id=uuid4(),
        tender_id=uuid4(),
        case_title="Review",
        priority="high",
        case_status=InvestigationStatus.OPEN,
    )
    repo.get_by_id.return_value = case
    repo.save.side_effect = lambda saved_case: saved_case
    monkeypatch.setattr(
        "app.modules.investigation.service.InvestigationRepository",
        lambda db: repo,
    )
    service = InvestigationService(Mock())

    updated = service.update_status(
        case_id,
        StatusUpdateRequest(
            case_status=InvestigationStatus.INVESTIGATING,
            officer_id=uuid4(),
            remarks="Evidence review started",
        ),
    )

    assert updated.case_status == InvestigationStatus.INVESTIGATING
    log_entry = repo.add_log.call_args.args[0]
    assert log_entry.action == "STATUS_CHANGED"
    assert "open to investigating" in log_entry.remarks
    assert "Evidence review started" in log_entry.remarks


def test_service_get_case_raises_404_when_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = Mock()
    repo.get_by_id.return_value = None
    monkeypatch.setattr(
        "app.modules.investigation.service.InvestigationRepository",
        lambda db: repo,
    )
    service = InvestigationService(Mock())

    with pytest.raises(HTTPException) as error:
        service.get_case(uuid4())

    assert error.value.status_code == 404
    assert error.value.detail == "Investigation case not found"


def test_score_to_priority_boundaries() -> None:
    assert score_to_priority(44.99) == "low"
    assert score_to_priority(45) == "medium"
    assert score_to_priority(70) == "high"
    assert score_to_priority(85) == "critical"


def test_build_case_from_bidder_alert_synthesizes_pattern_evidence() -> None:
    alert = BidderAlertPayload(
        alert_id=uuid4(),
        tender_id=uuid4(),
        alert_type="bid coordination",
        risk_score=85,
        detected_patterns=["shared directors"],
        created_at=datetime.now(timezone.utc),
    )

    case = build_case_from_bidder_alert(alert)

    assert case.source_module == "bidder"
    assert case.source_alert_id == alert.alert_id
    assert case.case_title == "Pre-Award Cartel Hold: bid coordination"
    assert case.priority == "critical"
    assert case.initial_evidence == [
        SupportingEvidencePayload(
            type="detected_pattern",
            description="shared directors",
        )
    ]


def test_build_case_from_contract_alert_preserves_and_adds_evidence() -> None:
    supporting_evidence = SupportingEvidencePayload(
        type="document",
        description="Signed contract copy",
    )
    alert = ContractAlertPayload(
        contract_id=uuid4(),
        tender_id=uuid4(),
        company_id=uuid4(),
        alert_type="unapproved extension",
        risk_score=70,
        detected_changes={"original_deadline": "2026-01-01", "revised_deadline": "2026-03-01"},
        supporting_evidence=[supporting_evidence],
        created_at=datetime.now(timezone.utc),
    )

    case = build_case_from_contract_alert(alert)

    assert case.source_module == "contracts"
    assert case.source_alert_id == alert.contract_id
    assert case.case_title == "Post-Award Overrun Lock: unapproved extension"
    assert case.priority == "high"
    assert case.initial_evidence[0] == supporting_evidence
    assert case.initial_evidence[1].type == "contract_amendment"
    assert case.initial_evidence[1].reference_id == alert.contract_id
    assert "original_deadline" in case.initial_evidence[1].description
    assert "revised_deadline" in case.initial_evidence[1].description


def test_evidence_manager_attaches_and_logs_verification() -> None:
    case_id = uuid4()
    evidence_id = uuid4()
    officer_id = uuid4()
    repo = Mock()
    repo.add_evidence.side_effect = lambda evidence: evidence
    repo.get_evidence_by_id.return_value = Evidence(
        id=evidence_id,
        case_id=case_id,
        evidence_type="document",
        description="Signed contract",
        verification_status=VerificationStatus.UNVERIFIED,
    )
    repo.save.side_effect = lambda evidence: evidence
    manager = EvidenceManager(repo)

    attached = manager.attach_evidence(
        case_id,
        EvidenceCreateRequest(
            evidence_type="document",
            description="Signed contract",
        ),
    )
    verified = manager.verify_evidence(
        case_id,
        evidence_id,
        EvidenceVerifyRequest(
            verification_status=VerificationStatus.VERIFIED,
            officer_id=officer_id,
            remarks="Original signature confirmed",
        ),
    )

    assert attached.case_id == case_id
    assert verified.verification_status == VerificationStatus.VERIFIED
    log_entry = repo.add_log.call_args.args[0]
    assert log_entry.case_id == case_id
    assert log_entry.officer_id == officer_id
    assert log_entry.action == "evidence_verification_changed"
    assert "unverified to verified" in log_entry.remarks
    assert "Original signature confirmed" in log_entry.remarks


def test_evidence_manager_rejects_evidence_from_another_case() -> None:
    evidence_id = uuid4()
    repo = Mock()
    repo.get_evidence_by_id.return_value = Evidence(
        id=evidence_id,
        case_id=uuid4(),
        evidence_type="document",
        description="Signed contract",
    )
    manager = EvidenceManager(repo)

    with pytest.raises(HTTPException) as error:
        manager.verify_evidence(
            uuid4(),
            evidence_id,
            EvidenceVerifyRequest(
                verification_status=VerificationStatus.VERIFIED,
                officer_id=uuid4(),
            ),
        )

    assert error.value.status_code == 404
    repo.save.assert_not_called()
    repo.add_log.assert_not_called()


def test_explain_alert_context() -> None:
    summary = explain_alert_context("Bid Ring Review", None, "Shared directors across 3 firms")
    assert "Bid Ring Review" in summary
    assert "Shared directors" in summary


def test_summarize_evidence_bundle_groups_and_counts_evidence() -> None:
    evidence_items = [
        {
            "evidence_type": "director_network",
            "description": "Shared director",
            "verification_status": "verified",
        },
        {
            "evidence_type": "file_metadata",
            "description": "Altered document timestamp",
            "verification_status": "unverified",
        },
        {
            "evidence_type": "bid_pricing",
            "description": "Matching bid prices",
            "verification_status": "rejected",
        },
        {
            "evidence_type": "contract_amendment",
            "description": "Scope change",
            "verification_status": "under_review",
        },
    ]

    result = summarize_evidence_bundle(evidence_items)

    assert result["counts"] == {
        "total": 4,
        "verified": 1,
        "unverified": 1,
        "rejected": 1,
    }
    assert all(len(items) == 1 for items in result["grouped_evidence"].values())
    assert result["corroboration_summary"].startswith(
        "4 independent anomaly categories corroborated across"
    )


def test_summarize_empty_evidence_bundle() -> None:
    result = summarize_evidence_bundle([])

    assert result["counts"] == {
        "total": 0,
        "verified": 0,
        "unverified": 0,
        "rejected": 0,
    }
    assert all(not items for items in result["grouped_evidence"].values())
    assert "No evidence was available" in result["corroboration_summary"]


def test_generate_vigilance_dossier_formats_audit_trail_and_action() -> None:
    earlier = datetime(2026, 1, 1, tzinfo=timezone.utc)
    later = datetime(2026, 1, 2, tzinfo=timezone.utc)
    case = {
        "id": uuid4(),
        "case_title": "Bid collusion review",
        "tender_id": uuid4(),
        "source_module": "bidder",
        "priority": "critical",
        "case_status": "investigating",
        "logs": [
            {
                "created_at": later,
                "action": "Escalated",
                "officer_id": uuid4(),
                "remarks": "Referred for review",
            },
            {
                "created_at": earlier,
                "action": "Opened",
                "officer_id": uuid4(),
                "remarks": None,
            },
        ],
    }

    dossier = generate_vigilance_dossier(
        case,
        {"summary": "Potential coordinated bidding."},
        {"counts": {"total": 2}},
    )

    assert dossier["report_header"]["case_id"] == str(case["id"])
    assert dossier["executive_summary"] == "Potential coordinated bidding."
    assert dossier["chronological_audit_trail"][0]["action"] == "Opened"
    assert dossier["chronological_audit_trail"][1]["action"] == "Escalated"
    assert dossier["recommended_vigilance_action"] == (
        "Scrap tender under CVC vigilance guidelines, forfeit EMD, and initiate "
        "GFR Rule 151 debarment proceedings"
    )
    generated_at = datetime.fromisoformat(dossier["report_header"]["generated_at"])
    assert generated_at.utcoffset() == timezone.utc.utcoffset(generated_at)
    json.dumps(dossier)
