# Owner: Chinmay | Module: Tender
from decimal import Decimal

from app.modules.tender.ai.clause_analyzer import analyze_restrictive_clauses
from app.modules.tender.ai.price_analyzer import analyze_price_baseline


def test_analyze_restrictive_clauses_detects_lock_in() -> None:
    findings = analyze_restrictive_clauses("Bidder must supply sole brand hardware within 48 hours.")
    assert len(findings) == 2
    codes = {item["code"] for item in findings}
    assert "brand_lock_in" in codes
    assert "short_window" in codes


def test_analyze_price_baseline() -> None:
    deviation = analyze_price_baseline(Decimal("125000.00"), Decimal("100000.00"))
    assert deviation == 25.0
