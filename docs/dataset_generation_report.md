<!-- Owner: Chinmay | Module: Documentation / Dataset Generation -->
# TenderGuard Historical Dataset Generation Report

## 1. Execution Summary

- **Source**: `Vonter/blr-tenders-bids` (`data/tenders.csv.zip`, `134,218` rows, retrieved `2026-12-10`).
- **Pre-Generation Inspection**: Recorded in [docs/real_dataset_source_inspection.md](real_dataset_source_inspection.md).
- **Starter Dataset Backup**: Existing starter CSVs were backed up prior to replacement.

---

## 2. Generated Record Counts

### Real Procurement Dataset (`data/raw/`, `data_source = "real_procurement"`)
| File | Rows | Details |
| :--- | :---: | :--- |
| [data/raw/historical_tenders.csv](../data/raw/historical_tenders.csv) | **500** | `WORKS`: 200, `SERVICES`: 175, `GOODS`: 125 (`kppp`: 488, `eproc`: 12), all `INR` |
| [data/raw/companies.csv](../data/raw/companies.csv) | **265** | Unique normalized suppliers (`CMP-0001`..`CMP-0265`) from `awarded_bidders` |
| [data/raw/tender_document_texts.csv](../data/raw/tender_document_texts.csv) | **500** | 1-to-1 `title` + `description` scope text (no full PDF RFP extraction) |
| [data/raw/historical_awards.csv](../data/raw/historical_awards.csv) | **0** | Header-only (`0` source rows have both `award_amount > 0` and `awarded_at`) |
| [data/raw/historical_bids.csv](../data/raw/historical_bids.csv) | **0** | Header-only (`bidders` lacks complete competing-bidder quotes) |
| [data/raw/historical_contracts.csv](../data/raw/historical_contracts.csv) | **0** | Header-only (no verified complete award baseline in source) |

### Separate Synthetic Demo Fixtures (`data/synthetic/`, `data_source = "synthetic_demo"`)
| File | Rows | Purpose |
| :--- | :---: | :--- |
| [data/synthetic/synthetic_tender_scenarios.csv](../data/synthetic/synthetic_tender_scenarios.csv) | **2** | Fictional tender scenarios |
| [data/synthetic/synthetic_bids.csv](../data/synthetic/synthetic_bids.csv) | **5** | Fictional repeated-bidder & tight-bid demo rows |
| [data/synthetic/synthetic_contract_changes.csv](../data/synthetic/synthetic_contract_changes.csv) | **2** | Fictional post-award cost/deadline variation rows |
| [data/synthetic/synthetic_investigation_cases.csv](../data/synthetic/synthetic_investigation_cases.csv) | **1** | Fictional investigation case stub |

---

## 3. Source Field Mappings

- `(source, tender_number)` → `tender_id` (`<PORTAL>-<SHA256(source:tender_number)[:10]>`)
- `title` → `title` (whitespace-normalized)
- `category` → `category` (`GOODS` / `WORKS` / `SERVICES`)
- `department` → `department` (whitespace-normalized)
- `estimated_value` → `estimated_value` (`Decimal`, 2 decimal places, `> 0`)
- `published_at` → `published_date` (ISO `YYYY-MM-DD`)
- `title` + `description` → `document_text` (limited scope fallback)
- `awarded_bidders` → `companies.csv` (`CMP-0001`..`CMP-0265`)

---

## 4. Validation Results

- **Custom Integrity Validator (`scripts/validate_tenderguard_dataset.py`)**: **PASSED** (`0` header, type, ID, date, category, provenance, or cross-reference errors).
- **Existing Strict Loader (`load_historical_dataset(strict=True)`)**: **PASSED** (`{'tenders': 500, 'awards': 0, 'companies': 265, 'documents': 500, 'issues': 0}`).

---

## 5. Limitations

1. **No Fabricated Awards/Bids/Contracts**: `historical_awards.csv`, `historical_bids.csv`, and `historical_contracts.csv` remain header-only because `Vonter/blr-tenders-bids` lacks simultaneous `award_amount` + `awarded_at` and lacks competing-bidder quotes.
2. **Scope-Text Fallback**: `tender_document_texts.csv` uses `title` + `description` rather than full RFP PDFs.
3. **Existing Starter-Fixture Tests**: Existing unit/integration tests written against the previous 10-row starter CSVs (`TG-001`..`TG-010`, `synthetic_demo`) will need fixture isolation if `data/raw/` now holds the 500 real records.
