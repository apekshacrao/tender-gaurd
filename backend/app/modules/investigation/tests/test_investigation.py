# Owner: Sushanth | Module: Investigation
import json
from datetime import datetime, timezone
from uuid import uuid4

from app.modules.investigation.ai.alert_explainer import explain_alert_context
from app.modules.investigation.case_generator import generate_case_number
from app.modules.investigation.ai.evidence_summarizer import summarize_evidence_bundle
from app.modules.investigation.ai.report_generator import generate_vigilance_dossier


def test_generate_case_number_format() -> None:
    case_num = generate_case_number()
    assert case_num.startswith("CASE-")
    assert len(case_num.split("-")) == 3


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
