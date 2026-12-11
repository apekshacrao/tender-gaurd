# Owner: Chinmay | Module: Tender Dataset Validation
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.modules.tender.historical.dataset_loader import load_historical_dataset  # noqa: E402
from app.shared.enums import BidStatus, ContractStatus  # noqa: E402

RAW_DIR = REPO_ROOT / "data" / "raw"
SYNTH_DIR = REPO_ROOT / "data" / "synthetic"

EXPECTED_HEADERS: dict[str, list[str]] = {
    "historical_tenders.csv": [
        "tender_id",
        "title",
        "category",
        "department",
        "currency",
        "estimated_value",
        "published_date",
        "data_source",
    ],
    "companies.csv": ["company_id", "company_name", "data_source"],
    "historical_awards.csv": [
        "tender_id",
        "winning_company_id",
        "winning_company_name",
        "awarded_value",
        "bids_received",
        "award_date",
        "data_source",
    ],
    "tender_document_texts.csv": [
        "tender_id",
        "category",
        "document_text",
        "data_source",
    ],
    "historical_bids.csv": [
        "bid_id",
        "tender_id",
        "company_id",
        "bid_amount",
        "currency",
        "bid_status",
        "submitted_at",
        "data_source",
    ],
    "historical_contracts.csv": [
        "contract_number",
        "tender_id",
        "company_id",
        "title",
        "original_value",
        "current_value",
        "currency",
        "start_date",
        "expected_end_date",
        "status",
        "data_source",
    ],
}


def _read_csv(path: Path, expected_header: list[str]) -> list[dict[str, str]]:
    assert path.is_file(), f"Missing CSV file: {path}"
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == expected_header, (
            f"Header mismatch in {path.name}: {reader.fieldnames} != {expected_header}"
        )
        rows = list(reader)
    for idx, row in enumerate(rows, start=2):
        assert None not in row and all(v is not None for v in row.values()), (
            f"Malformed column count in {path.name} row {idx}"
        )
    return rows


def validate_all() -> dict[str, object]:
    tenders = _read_csv(RAW_DIR / "historical_tenders.csv", EXPECTED_HEADERS["historical_tenders.csv"])
    companies = _read_csv(RAW_DIR / "companies.csv", EXPECTED_HEADERS["companies.csv"])
    awards = _read_csv(RAW_DIR / "historical_awards.csv", EXPECTED_HEADERS["historical_awards.csv"])
    docs = _read_csv(RAW_DIR / "tender_document_texts.csv", EXPECTED_HEADERS["tender_document_texts.csv"])
    bids = _read_csv(RAW_DIR / "historical_bids.csv", EXPECTED_HEADERS["historical_bids.csv"])
    contracts = _read_csv(RAW_DIR / "historical_contracts.csv", EXPECTED_HEADERS["historical_contracts.csv"])

    tender_map: dict[str, dict[str, str]] = {}
    for row in tenders:
        tid = row["tender_id"].strip()
        assert tid and tid not in tender_map, f"Invalid or duplicate tender_id: {tid}"
        assert row["title"].strip() and row["department"].strip(), f"Empty title/department on {tid}"
        assert row["category"] in {"GOODS", "WORKS", "SERVICES"}, f"Invalid category on {tid}: {row['category']}"
        assert row["currency"] == "INR", f"Unexpected currency on {tid}: {row['currency']}"
        assert row["data_source"] == "real_procurement", f"Non-real data_source in raw tenders: {row['data_source']}"
        try:
            est = Decimal(row["estimated_value"])
        except InvalidOperation as exc:
            raise AssertionError(f"Invalid estimated_value on {tid}") from exc
        assert est > 0, f"Non-positive estimated_value on {tid}"
        date.fromisoformat(row["published_date"])
        tender_map[tid] = row

    company_map: dict[str, dict[str, str]] = {}
    for row in companies:
        cid = row["company_id"].strip()
        assert cid and cid not in company_map, f"Invalid or duplicate company_id: {cid}"
        assert row["company_name"].strip(), f"Empty company_name on {cid}"
        assert row["data_source"] == "real_procurement", f"Non-real data_source in raw companies: {row['data_source']}"
        company_map[cid] = row

    doc_ids: set[str] = set()
    for row in docs:
        tid = row["tender_id"].strip()
        assert tid in tender_map, f"Orphan tender_id in documents: {tid}"
        assert tid not in doc_ids, f"Duplicate tender_id in documents: {tid}"
        assert row["document_text"].strip(), f"Empty document_text on {tid}"
        assert row["category"] == tender_map[tid]["category"], f"Category mismatch on {tid}"
        assert row["data_source"] == "real_procurement", f"Non-real data_source in raw docs: {row['data_source']}"
        doc_ids.add(tid)
    assert doc_ids == set(tender_map.keys()), "Not every tender has a document text record"

    for row in awards:
        tid = row["tender_id"].strip()
        cid = row["winning_company_id"].strip()
        assert tid in tender_map, f"Orphan tender_id in awards: {tid}"
        assert cid in company_map, f"Orphan company_id in awards: {cid}"
        assert row["winning_company_name"].strip() == company_map[cid]["company_name"], f"Company name mismatch on {tid}"
        assert Decimal(row["awarded_value"]) > 0, f"Non-positive awarded_value on {tid}"
        assert int(row["bids_received"]) > 0, f"Non-positive bids_received on {tid}"
        assert date.fromisoformat(row["award_date"]) >= date.fromisoformat(tender_map[tid]["published_date"])
        assert row["data_source"] == "real_procurement"

    valid_bid_statuses = {e.value for e in BidStatus}
    for row in bids:
        assert row["tender_id"] in tender_map
        assert row["company_id"] in company_map
        assert Decimal(row["bid_amount"]) > 0
        assert row["bid_status"] in valid_bid_statuses
        assert row["data_source"] == "real_procurement"

    valid_contract_statuses = {e.value for e in ContractStatus}
    for row in contracts:
        assert row["tender_id"] in tender_map
        assert row["company_id"] in company_map
        assert Decimal(row["original_value"]) > 0
        assert row["status"] in valid_contract_statuses
        assert row["data_source"] == "real_procurement"

    # Verify synthetic files are strictly tagged synthetic_demo
    synth_counts: dict[str, int] = {}
    if SYNTH_DIR.is_dir():
        for csv_path in sorted(SYNTH_DIR.glob("*.csv")):
            with csv_path.open("r", encoding="utf-8", newline="") as f:
                srows = list(csv.DictReader(f))
            assert all(r.get("data_source") == "synthetic_demo" for r in srows), (
                f"Synthetic file {csv_path.name} has non-synthetic data_source"
            )
            synth_counts[csv_path.name] = len(srows)

    # Run existing strict loader
    bundle = load_historical_dataset(strict=True)
    assert bundle.counts["tenders"] == len(tenders)
    assert bundle.counts["companies"] == len(companies)
    assert bundle.counts["awards"] == len(awards)
    assert bundle.counts["documents"] == len(docs)
    assert bundle.counts["issues"] == 0

    return {
        "raw_counts": {
            "tenders": len(tenders),
            "companies": len(companies),
            "awards": len(awards),
            "documents": len(docs),
            "bids": len(bids),
            "contracts": len(contracts),
        },
        "synthetic_counts": synth_counts,
        "strict_loader_counts": bundle.counts,
    }


if __name__ == "__main__":
    import json

    result = validate_all()
    print(json.dumps(result, indent=2))
