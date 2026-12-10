# Owner: Sushanth | Module: Investigation
from app.modules.investigation.ai.alert_explainer import explain_alert_context
from app.modules.investigation.case_generator import generate_case_number


def test_generate_case_number_format() -> None:
    case_num = generate_case_number()
    assert case_num.startswith("CASE-")
    assert len(case_num.split("-")) == 3


def test_explain_alert_context() -> None:
    summary = explain_alert_context("Bid Ring Review", None, "Shared directors across 3 firms")
    assert "Bid Ring Review" in summary
    assert "Shared directors" in summary
