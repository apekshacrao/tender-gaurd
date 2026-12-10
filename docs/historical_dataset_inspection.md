<!-- Owner: Chinmay | Module: Documentation / Tender -->
# Historical Dataset Inspection Report (`data/raw/`)

## 1. Dataset Overview

The raw dataset in [data/raw/](../data/raw) is a small starter collection of **synthetic demonstration data** (`data_source = "synthetic_demo"` across all records). As documented in [data/raw/README.txt](../data/raw/README.txt), these records are created strictly for local development and testing (CSV import, category filtering, price comparison, document similarity, and provenance tracking) and **are not real Indian government procurement records**.

Files inspected:
- [data/raw/historical_tenders.csv](../data/raw/historical_tenders.csv) — Tender metadata, department/category tags, and estimated budgets.
- [data/raw/historical_awards.csv](../data/raw/historical_awards.csv) — Post-bid award outcomes, winning company references, awarded values, and bid counts.
- [data/raw/companies.csv](../data/raw/companies.csv) — Synthetic supplier directory.
- [data/raw/tender_document_texts.csv](../data/raw/tender_document_texts.csv) — Short synthetic tender scope/qualification excerpts.
- [data/raw/README.txt](../data/raw/README.txt) — Provenance notice and usage restrictions.

---

## 2. Record Counts & Schema Summary

| File | Records | Columns | Missing Values | Exact Duplicate Rows | Duplicate Primary IDs | `data_source` Values |
| :--- | :---: | :--- | :---: | :---: | :---: | :--- |
| `historical_tenders.csv` | **10** | `tender_id`, `title`, `category`, `department`, `currency`, `estimated_value`, `published_date`, `data_source` | 0 across all columns | 0 | 0 (`TG-001`..`TG-010`) | `synthetic_demo` (10) |
| `historical_awards.csv` | **10** | `tender_id`, `winning_company_id`, `winning_company_name`, `awarded_value`, `bids_received`, `award_date`, `data_source` | 0 across all columns | 0 | 0 (`TG-001`..`TG-010`) | `synthetic_demo` (10) |
| `companies.csv` | **5** | `company_id`, `company_name`, `data_source` | 0 across all columns | 0 | 0 (`CMP-001`..`CMP-005`) | `synthetic_demo` (5) |
| `tender_document_texts.csv` | **10** | `tender_id`, `category`, `document_text`, `data_source` | 0 across all columns | 0 | 0 (`TG-001`..`TG-010`) | `synthetic_demo` (10) |

### Observed Column Types & Value Ranges
- **Dates**: `published_date` (`2024-02-10` to `2025-04-17`) and `award_date` (`2024-04-02` to `2025-07-30`) all parse cleanly as ISO-8601 `YYYY-MM-DD`, with `award_date >= published_date` on all 10 tenders.
- **Numerics**: `estimated_value` (`650000`–`8900000`), `awarded_value` (`635000`–`8750000`), and `bids_received` (`2`–`5`) are all valid positive integers (`0` non-numeric or non-positive values).
- **Currency**: Uniformly `INR` (`10/10` records).
- **Categories (`4`)**: `Civil Works` (4), `IT Procurement` (2), `Maintenance` (2), `Electrical` (2).
- **Departments (`3`)**: `Public Works Department` (4), `Municipal Engineering` (3), `Department of Education` (3).

---

## 3. Data Quality Issues & Schema Mismatches

Within the CSV files themselves, **no missing values, malformed dates, invalid numbers, or duplicate IDs** were found. However, inspection identified several structural and domain gaps to account for before building an importer:

1. **Synthetic Provenance Flag Required**: All records are `synthetic_demo` and must remain visibly tagged (`is_synthetic=True` / `data_source="synthetic_demo"`) so they are never presented as real government procurement history.
2. **String IDs vs. TenderGuard UUID Primary Keys**: `tender_id` (`TG-001`..`TG-010`) and `company_id` (`CMP-001`..`CMP-005`) are short string codes, whereas TenderGuard's ORM tables use `UUID` primary keys (`tenders.reference_code` is the matching `String(64)` unique field).
3. **Missing `category` and `data_source` Columns on `Tender` Model**: `historical_tenders.csv` provides `category`, and all CSVs provide `data_source`, neither of which exists yet as a column on `Tender` in `backend/app/modules/tender/models.py`.
4. **Incomplete Company Attributes for Vishal's `companies` Table**: `companies.csv` lacks `registration_number` (which is `UNIQUE NOT NULL` in `backend/app/modules/bidder/models.py`), `tax_id`, `address`, and `director_names`.
5. **Denormalized Column in `historical_awards.csv`**: `winning_company_name` is stored alongside `winning_company_id` (currently 100% consistent with `companies.csv`, but `winning_company_id` should be treated as authoritative during import).
6. **Currency Difference**: Dataset currency is `INR`, while TenderGuard schemas default to `"USD"`.

---

## 4. Relationship Validation

- **Tender ↔ Awards (`tender_id`)**: **Valid (10/10)** — `0` orphan `tender_id`s in `historical_awards.csv`.
- **Tender ↔ Document Texts (`tender_id`)**: **Valid (10/10)** — `0` orphan `tender_id`s in `tender_document_texts.csv`.
- **Tender ↔ Document Texts (`category`)**: **Consistent (10/10)** — `0` category mismatches across matched `tender_id`s.
- **Awards ↔ Companies (`winning_company_id` & `winning_company_name`)**: **Valid (10/10)** — `0` orphan `company_id`s and `0` company name mismatches against `companies.csv`.
- **Estimated vs. Awarded Separation**: Properly separated across `historical_tenders.csv` (`estimated_value`) and `historical_awards.csv` (`awarded_value`). Across all 10 records, `awarded_value` ranges from `-3.33%` to `-1.69%` below `estimated_value`.

---

## 5. Suitability for Document Similarity

- **What works**: Every tender (`TG-001`..`TG-010`) has non-empty text in `tender_document_texts.csv`, and running the existing TF-IDF pipeline (`evaluate_document_similarity`) produces meaningful differentiation:
  - `TG-004` vs `TG-005` (`IT Procurement` desktop vs. laptop specs): **`0.87`** cosine similarity (exceeds the `0.65` default threshold).
  - `TG-001` vs `TG-002` (`Civil Works` road resurfacing): **`0.454`** cosine similarity.
  - `TG-002` vs `TG-003` (`Civil Works`): **`0.401`** cosine similarity.
  - Unrelated categories score below `0.35`.
- **Limitations**: Excerpts are very short (`13` to `25` words each, single-paragraph strings), so multi-section matching cannot be realistically exercised with these snippets alone. None of the 10 texts contain restrictive clauses (several explicitly include `"Equivalent ... acceptable"` and standard `2%–3%` bid security), making them useful as clean baseline controls.

---

## 6. Suitability for Price Benchmarking

- **What works**: `estimated_value` is cleanly separated from `awarded_value`, all amounts are positive `INR` values, and grouping by `department` yields `n >= 2` for all 3 departments (`Public Works Department`: 4, `Municipal Engineering`: 3, `Department of Education`: 3).
- **Limitations (Why Not Statistically Reliable)**:
  - Total sample size is only `10` records across `4` categories and `3` departments.
  - Grouping by `(department, category)` leaves **4 of 7 pairs with only 1 record (`n=1`)** and the remaining 3 pairs with only `n=2`:
    - `(Public Works Department, Civil Works)`: `2` (`4,800,000`, `5,100,000`)
    - `(Municipal Engineering, Civil Works)`: `2` (`7,200,000`, `8,900,000`)
    - `(Department of Education, IT Procurement)`: `2` (`1,800,000`, `2,400,000`)
    - `(Department of Education, Maintenance)`: `1` (`650,000`)
    - `(Municipal Engineering, Electrical)`: `1` (`3,200,000`)
    - `(Public Works Department, Electrical)`: `1` (`950,000`)
    - `(Public Works Department, Maintenance)`: `1` (`1,250,000`)
  - Aggregating by `department` alone mixes heterogeneous categories (e.g., `Department of Education` combines `IT Procurement` at `1.8M–2.4M INR` with `Maintenance` at `650k INR`). Therefore, these records are suitable **only** for testing category-filtered benchmark workflows and provenance labeling (`is_synthetic=True`), **not** for production government price baselines.

---

## 7. Limitations & Recommendations

1. **Keep Raw Files Immutable**: Treat `data/raw/*` as read-only source fixtures; perform any normalization or mapping in a dedicated importer module (`Phase 4B`) without editing raw CSVs.
2. **Preserve Provenance (`data_source="synthetic_demo"`)**: Any similarity match or price benchmark derived from this dataset must propagate `is_synthetic=True` and `source_type="synthetic_fixture"` into `TenderAnalysisResponse` and `report_snapshot`.
3. **Coordinate Category & Provenance Schema Fields with Vishal**: Before importing these records into PostgreSQL tables, align with Vishal on adding `category` and `data_source` (or using a dedicated synthetic corpus/benchmark provider for Phase 4B) and on how `companies.csv` maps to `companies.registration_number`.
4. **Filter Benchmarks by Category + Currency**: Ensure benchmark selection considers `category` alongside `department` and `currency` (and enforces minimum sample size) so unrelated procurement scopes in the same department do not skew medians.
