# Owner: Chinmay | Module: Tender
from decimal import Decimal
from pathlib import Path
import shutil

import pytest

from app.modules.tender.ai.price_analyzer import evaluate_price_baseline
from app.modules.tender.historical import (
    HistoricalDatasetError,
    HistoricalPriceBenchmarkProvider,
    HistoricalTenderRepository,
    load_historical_dataset,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "historical"


def _copy_fixture_dataset(dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    for fname in (
        "historical_tenders.csv",
        "historical_awards.csv",
        "companies.csv",
        "tender_document_texts.csv",
    ):
        shutil.copy2(FIXTURES_DIR / fname, dest / fname)
    return dest


def test_load_all_four_csv_files_cwd_independent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Run from an unrelated directory to verify project-root path resolution on production data/raw/
    monkeypatch.chdir(tmp_path)
    prod_bundle = load_historical_dataset(strict=True)

    assert prod_bundle.counts == {
        "tenders": 500,
        "awards": 0,
        "companies": 265,
        "documents": 500,
        "issues": 0,
    }
    assert prod_bundle.issues == []
    assert all(t.currency == "INR" for t in prod_bundle.tenders)
    assert all(t.data_source == "real_procurement" for t in prod_bundle.tenders)
    assert all(c.data_source == "real_procurement" for c in prod_bundle.companies)
    assert all(d.data_source == "real_procurement" for d in prod_bundle.documents)

    # Also verify isolated synthetic test fixtures load cleanly under strict mode
    fixture_bundle = load_historical_dataset(raw_dir=FIXTURES_DIR, strict=True)
    assert fixture_bundle.counts == {
        "tenders": 10,
        "awards": 10,
        "companies": 5,
        "documents": 10,
        "issues": 0,
    }
    assert fixture_bundle.issues == []
    assert all(t.currency == "INR" for t in fixture_bundle.tenders)
    assert all(t.data_source == "synthetic_demo" for t in fixture_bundle.tenders)
    assert all(a.data_source == "synthetic_demo" for a in fixture_bundle.awards)
    assert all(c.data_source == "synthetic_demo" for c in fixture_bundle.companies)
    assert all(d.data_source == "synthetic_demo" for d in fixture_bundle.documents)


def test_missing_and_malformed_csv_files(tmp_path: Path) -> None:
    # Missing files raise HistoricalDatasetError
    with pytest.raises(HistoricalDatasetError):
        load_historical_dataset(raw_dir=tmp_path)

    # Missing required columns raises HistoricalDatasetError
    copy_dir = _copy_fixture_dataset(tmp_path / "bad_headers")
    (copy_dir / "companies.csv").write_text("company_id,name\nCMP-001,Test\n", encoding="utf-8")
    with pytest.raises(HistoricalDatasetError):
        load_historical_dataset(raw_dir=copy_dir)


def test_invalid_numbers_dates_and_unmatched_records_reported(tmp_path: Path) -> None:
    copy_dir = _copy_fixture_dataset(tmp_path / "dirty_data")

    # Inject invalid estimated_value and invalid published_date on two rows
    tenders_path = copy_dir / "historical_tenders.csv"
    tenders_text = tenders_path.read_text(encoding="utf-8")
    tenders_text = tenders_text.replace("INR,4800000,2024-02-10", "INR,not_a_number,2024-02-10")
    tenders_text = tenders_text.replace("INR,5100000,2024-06-14", "INR,5100000,14-06-2024")
    tenders_path.write_text(tenders_text, encoding="utf-8")

    # Inject invalid bids_received and unmatched company_id
    awards_path = copy_dir / "historical_awards.csv"
    awards_text = awards_path.read_text(encoding="utf-8")
    awards_text = awards_text.replace("CMP-003,TechBridge Systems,1760000,5", "CMP-999,TechBridge Systems,1760000,5")
    awards_text = awards_text.replace("CMP-004,NextWave IT,2320000,3", "CMP-004,NextWave IT,2320000,-1")
    awards_path.write_text(awards_text, encoding="utf-8")

    bundle = load_historical_dataset(raw_dir=copy_dir, strict=False)
    issue_types = {issue.issue_type for issue in bundle.issues}
    assert "invalid_numeric" in issue_types
    assert "invalid_date" in issue_types
    assert "unmatched_company_id" in issue_types
    assert "unmatched_tender_id" in issue_types  # TG-001/TG-002 rejected from tenders -> awards/docs become unmatched
    assert len(bundle.tenders) == 8

    # Strict mode raises instead of proceeding with validation errors
    with pytest.raises(HistoricalDatasetError):
        load_historical_dataset(raw_dir=copy_dir, strict=True)


def test_repository_filtering_self_exclusion_and_value_separation() -> None:
    repo = HistoricalTenderRepository(raw_dir=FIXTURES_DIR)

    civil = repo.filter_by_category("Civil Works")
    assert [t.tender_id for t in civil] == ["TG-001", "TG-002", "TG-003", "TG-010"]

    civil_excluded = repo.filter_by_category("Civil Works", exclude_tender_id="TG-002")
    assert [t.tender_id for t in civil_excluded] == ["TG-001", "TG-003", "TG-010"]

    edu = repo.filter_by_department("Department of Education")
    assert [t.tender_id for t in edu] == ["TG-004", "TG-005", "TG-006"]

    # Empty filtering results
    assert repo.filter_by_category("Aerospace") == []
    assert repo.filter_by_department("Unknown Ministry") == []

    # Currency mismatch yields empty list
    assert repo.get_comparable_estimated_records(currency="USD", category="Civil Works") == []

    # Estimated and awarded values remain strictly separated
    detail = repo.get_tender_detail("TG-001")
    assert detail is not None
    assert detail.tender.estimated_value == Decimal("4800000")
    assert detail.award is not None
    assert detail.award.awarded_value == Decimal("4650000")
    assert detail.winning_company is not None
    assert detail.winning_company.company_id == "CMP-001"
    assert detail.tender.data_source == "synthetic_demo"
    assert detail.award.data_source == "synthetic_demo"


def test_price_benchmark_provider_estimated_only_currency_and_sample_size() -> None:
    repo = HistoricalTenderRepository(raw_dir=FIXTURES_DIR)
    provider = HistoricalPriceBenchmarkProvider(repo, min_sample_size=2)

    # IT Procurement in Department of Education has TG-004 (1,800,000) and TG-005 (2,400,000) -> median 2,100,000
    # (Whereas awarded values are 1,760,000 and 2,320,000 -> median 2,040,000; must NOT be used!)
    it_bench = provider.evaluate_benchmark(
        department="Department of Education",
        category="IT Procurement",
        currency="INR",
    )
    assert it_bench.status == "available"
    assert it_bench.sample_size == 2
    assert it_bench.benchmark_estimated_value == Decimal("2100000.00")
    assert it_bench.source_record_ids == ["TG-004", "TG-005"]
    assert it_bench.data_sources == ["synthetic_demo"]
    assert it_bench.is_synthetic is True
    assert "not statistically reliable" in it_bench.reliability_notice.lower()

    # Self-exclusion drops sample size from 2 to 1 -> insufficient_data
    it_self_excluded = provider.evaluate_benchmark(
        department="Department of Education",
        category="IT Procurement",
        currency="INR",
        exclude_tender_id="TG-004",
    )
    assert it_self_excluded.status == "insufficient_data"
    assert it_self_excluded.sample_size == 1
    assert it_self_excluded.benchmark_estimated_value is None
    assert provider.get_benchmark(
        department="Department of Education",
        category="IT Procurement",
        currency="INR",
        exclude_tender_id="TG-004",
    ) is None

    # Currency mismatch -> benchmark_unavailable
    usd_bench = provider.evaluate_benchmark(
        department="Department of Education",
        category="IT Procurement",
        currency="USD",
    )
    assert usd_bench.status == "benchmark_unavailable"
    assert usd_bench.sample_size == 0

    # Integration with evaluate_price_baseline preserves provenance
    rec = provider.get_benchmark(
        department="Department of Education",
        category="IT Procurement",
        currency="INR",
    )
    assert rec is not None
    price_res = evaluate_price_baseline(
        Decimal("3150000.00"),
        department="Department of Education",
        category="IT Procurement",
        currency="INR",
        benchmark=rec,
    )
    assert price_res["status"] == "anomalous_high"
    assert price_res["deviation_pct"] == 50.0
    assert price_res["data_used"]["is_synthetic"] is True
    assert price_res["data_used"]["data_source"] == "synthetic_demo"
    assert price_res["data_used"]["source_record_ids"] == ["TG-004", "TG-005"]


def test_similarity_integration_with_historical_documents(tmp_path: Path) -> None:
    repo = HistoricalTenderRepository(raw_dir=FIXTURES_DIR)
    tg004_doc = repo.get_tender_detail("TG-004")
    assert tg004_doc is not None and tg004_doc.document is not None

    # Compare TG-004 against IT Procurement excluding itself -> matches TG-005 with synthetic provenance
    sim_res = repo.compare_document_similarity(
        tg004_doc.document.document_text,
        category="IT Procurement",
        exclude_tender_id="TG-004",
    )
    assert sim_res["status"] == "evaluated"
    assert sim_res["corpus_status"] == "synthetic_only"
    assert sim_res["corpus_size"] == 1
    assert sim_res["matched_tender_ids"] == ["TG-005"]
    assert sim_res["flags"][0]["data_source"] == "synthetic_demo"
    assert sim_res["flags"][0]["is_synthetic"] is True
    assert "not proof of copying, collusion, or wrongdoing" in sim_res["disclaimer"].lower()

    # Empty category handled cleanly
    empty_cat = repo.compare_document_similarity(
        tg004_doc.document.document_text,
        category="NonExistentCategory",
    )
    assert empty_cat["status"] == "unavailable"
    assert empty_cat["corpus_status"] == "empty"
    assert empty_cat["flags"] == []

    # Missing document text in dataset is reported and omitted from similarity corpus
    copy_dir = _copy_fixture_dataset(tmp_path / "missing_doc_text")
    docs_path = copy_dir / "tender_document_texts.csv"
    lines = docs_path.read_text(encoding="utf-8").splitlines()
    # Replace TG-010's text with blank
    lines[-1] = "TG-010,Civil Works,,synthetic_demo"
    docs_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    partial_bundle = load_historical_dataset(raw_dir=copy_dir, strict=False)
    assert any(
        issue.issue_type == "missing_document_text" and issue.identifier == "TG-010"
        for issue in partial_bundle.issues
    )
    partial_repo = HistoricalTenderRepository(bundle=partial_bundle)
    assert all(d.tender_id != "TG-010" for d in partial_repo.get_documents(category="Civil Works"))
