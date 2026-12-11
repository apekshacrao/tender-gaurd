<!-- Owner: Chinmay | Module: Documentation / Data Contracts -->
# TenderGuard – Complete Data Contract & Dataset Requirements Audit

> **Audit Scope**: Inspection-only audit of all SQLAlchemy models, Pydantic/CSV contracts, module data needs, entity relationships, and compatibility with the Karnataka procurement dataset ([github.com/Vonter/blr-tenders-bids](https://github.com/Vonter/blr-tenders-bids)) prior to generating a ~500-record demo dataset.

---

## 1. Existing Database Schema

All ORM models inherit `UUIDPrimaryKeyMixin` (`id: UUID`, PK, `default=uuid4`) and (where noted) `TimestampMixin` (`created_at`, `updated_at` in UTC `DateTime(timezone=True)`) from [backend/app/database/base.py](file:///c:/projects/tender-gaurd/backend/app/database/base.py).

### 1.1 Shared Enums ([backend/app/shared/enums.py](file:///c:/projects/tender-gaurd/backend/app/shared/enums.py))
- `TenderPublicationStatus`: `draft`, `under_review`, `published`, `bidding_closed`, `awarded`, `cancelled`
- `BidStatus`: `submitted`, `under_evaluation`, `qualified`, `rejected`, `withdrawn`, `awarded`
- `AlertStatus`: `new`, `under_review`, `escalated`, `dismissed`, `resolved`
- `InvestigationStatus`: `open`, `assigned`, `investigating`, `pending_information`, `closed`, `dismissed`
- `ContractStatus`: `active`, `completed`, `terminated`, `suspended`
- `VerificationStatus`: `unverified`, `under_review`, `verified`, `rejected`

### 1.2 Auth Module ([backend/app/auth/models.py](file:///c:/projects/tender-gaurd/backend/app/auth/models.py))
- **`users`**: `id` (`UUID` PK), `email` (`String(255)` `UNIQUE` `INDEX` `NOT NULL`), `full_name` (`String(255)` `NOT NULL`), `hashed_password` (`String(255)` `NOT NULL`), `role` (`String(50)` `NOT NULL` default `"analyst"`), `is_active` (`Boolean` `NOT NULL` default `True`), `created_at`, `updated_at`.

### 1.3 Tender Intelligence ([backend/app/modules/tender/models.py](file:///c:/projects/tender-gaurd/backend/app/modules/tender/models.py))
- **`tenders`**:
  - `id` (`UUID` PK), `reference_code` (`String(64)` `UNIQUE` `INDEX` `NOT NULL`), `title` (`String(255)` `NOT NULL`), `department` (`String(150)` `NOT NULL`), `description` (`Text` `NULL`), `estimated_budget` (`Numeric(14,2)` `NOT NULL`), `currency` (`String(10)` `NOT NULL` default `"USD"`), `publication_status` (`SAEnum(TenderPublicationStatus, name="tender_publication_status")` `NOT NULL` default `DRAFT`), `submission_deadline` (`DateTime(timezone=True)` `NULL`), `created_by` (`UUID` `FK -> users.id` `NULL`), `created_at`, `updated_at`.
- **`tender_documents`**:
  - `id` (`UUID` PK), `tender_id` (`UUID` `FK -> tenders.id ON DELETE CASCADE` `INDEX` `NOT NULL`), `file_name` (`String(255)` `NOT NULL`), `file_path` (`String(512)` `NOT NULL`), `mime_type` (`String(120)` `NOT NULL` default `"application/pdf"`), `file_size_bytes` (`Integer` `NOT NULL` default `0`), `extracted_text` (`Text` `NULL`), `checksum_sha256` (`String(64)` `NOT NULL`), `uploaded_at` (`DateTime(timezone=True)` `NOT NULL` default `utc_now`).
- **`tender_analyses`**:
  - `id` (`UUID` PK), `tender_id` (`UUID` `FK -> tenders.id ON DELETE CASCADE` `INDEX` `NOT NULL`), `risk_score` (`Float` `NULL` default `None`), `restrictive_clauses` (`JSON` `NOT NULL` default `list`), `similarity_flags` (`JSON` `NOT NULL` default `list`), `price_deviation_pct` (`Float` `NULL` default `None`), `summary` (`Text` `NOT NULL` default `""`), `report_snapshot` (`JSON` `NOT NULL` default `dict`), `analyzed_at` (`DateTime(timezone=True)` `NOT NULL` default `utc_now`).
  - **JSON structures**:
    - `restrictive_clauses`: list of `{code, category, component, severity, finding_status, matched_phrase, evidence_text, reason, explanation, recommendation}`.
    - `similarity_flags`: list of `{reference_index, reference_tender_id, reference_code, reference_title, source_type, data_source, is_synthetic, similarity_score, matched_sections, evidence_text, severity, finding_status, component, explanation, recommendation}`.
    - `report_snapshot`: `{risk_classification, analysis_status, evaluated_components, unavailable_components, unavailable_reasons, analysis_coverage, allow_synthetic, synthetic_data_used, tender_context, provenance, findings, recommendations, price_analysis, similarity_analysis, scoring_weights, disclaimer}`.
  - *Schema Sync Note*: In the live Supabase PostgreSQL DB (Alembic `d455f6248334`), `tender_analyses.risk_score` and `price_deviation_pct` are still `NOT NULL` and `report_snapshot` does not exist yet until Vishal applies the migration.

### 1.4 Bidder Intelligence ([backend/app/modules/bidder/models.py](file:///c:/projects/tender-gaurd/backend/app/modules/bidder/models.py))
- **`companies`**: `id` (`UUID` PK), `name` (`String(255)` `INDEX` `NOT NULL`), `registration_number` (`String(100)` `UNIQUE` `INDEX` `NOT NULL`), `tax_id` (`String(100)` `NULL`), `address` (`String(512)` `NULL`), `director_names` (`JSON` `NOT NULL` default `list` — `list[str]`), `verification_status` (`SAEnum(VerificationStatus, name="verification_status")` `NOT NULL` default `UNVERIFIED`), `risk_rating` (`Float` `NOT NULL` default `0.0`), `created_at`, `updated_at`.
- **`company_relationships`**: `id` (`UUID` PK), `source_company_id` (`UUID` `FK -> companies.id ON DELETE CASCADE` `INDEX` `NOT NULL`), `target_company_id` (`UUID` `FK -> companies.id ON DELETE CASCADE` `INDEX` `NOT NULL`), `relationship_type` (`String(100)` `NOT NULL`), `confidence_score` (`Float` `NOT NULL` default `0.0`), `evidence_meta` (`JSON` `NOT NULL` default `dict` — e.g. `{"directors": [...]}` or `{"address": "..."}`), `detected_at` (`DateTime(timezone=True)` `NOT NULL` default `utc_now`).
- **`bids`**: `id` (`UUID` PK), `tender_id` (`UUID` `FK -> tenders.id ON DELETE CASCADE` `INDEX` `NOT NULL`), `company_id` (`UUID` `FK -> companies.id ON DELETE CASCADE` `INDEX` `NOT NULL`), `bid_amount` (`Numeric(14,2)` `NOT NULL`), `currency` (`String(10)` `NOT NULL` default `"USD"`), `status` (`SAEnum(BidStatus, name="bid_status")` `NOT NULL` default `SUBMITTED`), `submitted_at` (`DateTime(timezone=True)` `NOT NULL` default `utc_now`), `document_hash` (`String(64)` `NULL`), `metadata_json` (`JSON` `NOT NULL` default `dict`).
- **`bidder_alerts`**: `id` (`UUID` PK), `tender_id` (`UUID` `FK -> tenders.id ON DELETE CASCADE` `INDEX` `NOT NULL`), `alert_type` (`String(100)` `NOT NULL`), `severity` (`String(32)` `NOT NULL` default `"medium"`), `risk_score` (`Float` `NOT NULL` default `0.0`), `status` (`SAEnum(AlertStatus, name="alert_status")` `NOT NULL` default `NEW`), `summary` (`Text` `NOT NULL`), `details` (`JSON` `NOT NULL` default `dict`), `created_at`, `updated_at`.
- **`bidder_alert_companies`**: `id` (`UUID` PK), `alert_id` (`UUID` `FK -> bidder_alerts.id ON DELETE CASCADE` `INDEX` `NOT NULL`), `company_id` (`UUID` `FK -> companies.id ON DELETE CASCADE` `INDEX` `NOT NULL`), `involvement_role` (`String(64)` `NOT NULL` default `"suspect"`).

### 1.5 Investigation Intelligence ([backend/app/modules/investigation/models.py](file:///c:/projects/tender-gaurd/backend/app/modules/investigation/models.py))
- **`investigation_cases`**: `id` (`UUID` PK), `case_number` (`String(64)` `UNIQUE` `INDEX` `NOT NULL`), `alert_id` (`UUID` `FK -> bidder_alerts.id ON DELETE SET NULL` `INDEX` `NULL`), `tender_id` (`UUID` `FK -> tenders.id ON DELETE SET NULL` `INDEX` `NULL`), `title` (`String(255)` `NOT NULL`), `description` (`Text` `NULL`), `priority` (`String(32)` `NOT NULL` default `"medium"`), `status` (`SAEnum(InvestigationStatus, name="investigation_status")` `NOT NULL` default `OPEN`), `ai_summary` (`Text` `NULL`), `opened_at` (`DateTime(timezone=True)` `NOT NULL` default `utc_now`), `closed_at` (`DateTime(timezone=True)` `NULL`), `updated_at` (`DateTime(timezone=True)` `NOT NULL` default `utc_now`).
- **`evidence`**: `id` (`UUID` PK), `case_id` (`UUID` `FK -> investigation_cases.id ON DELETE CASCADE` `INDEX` `NOT NULL`), `title` (`String(255)` `NOT NULL`), `evidence_type` (`String(64)` `NOT NULL` default `"document"`), `file_path` (`String(512)` `NULL`), `checksum_sha256` (`String(64)` `NULL`), `uploaded_by` (`UUID` `FK -> users.id ON DELETE SET NULL` `NULL`), `notes` (`Text` `NULL`), `collected_at` (`DateTime(timezone=True)` `NOT NULL` default `utc_now`).
- **`case_assignments`**: `id` (`UUID` PK), `case_id` (`UUID` `FK -> investigation_cases.id ON DELETE CASCADE` `INDEX` `NOT NULL`), `investigator_id` (`UUID` `FK -> users.id ON DELETE CASCADE` `INDEX` `NOT NULL`), `assigned_by` (`UUID` `FK -> users.id ON DELETE SET NULL` `NULL`), `role` (`String(64)` `NOT NULL` default `"lead_investigator"`), `assigned_at` (`DateTime(timezone=True)` `NOT NULL` default `utc_now`).
- **`investigation_logs`**: `id` (`UUID` PK), `case_id` (`UUID` `FK -> investigation_cases.id ON DELETE CASCADE` `INDEX` `NOT NULL`), `actor_id` (`UUID` `FK -> users.id ON DELETE SET NULL` `NULL`), `action` (`String(120)` `NOT NULL`), `notes` (`Text` `NOT NULL`), `created_at` (`DateTime(timezone=True)` `NOT NULL` default `utc_now`).

### 1.6 Contract Intelligence ([backend/app/modules/contracts/models.py](file:///c:/projects/tender-gaurd/backend/app/modules/contracts/models.py))
- **`contracts`**: `id` (`UUID` PK), `contract_number` (`String(64)` `UNIQUE` `INDEX` `NOT NULL`), `tender_id` (`UUID` `FK -> tenders.id ON DELETE CASCADE` `INDEX` `NOT NULL`), `company_id` (`UUID` `FK -> companies.id ON DELETE CASCADE` `INDEX` `NOT NULL`), `title` (`String(255)` `NOT NULL`), `original_value` (`Numeric(14,2)` `NOT NULL`), `current_value` (`Numeric(14,2)` `NOT NULL`), `currency` (`String(10)` `NOT NULL` default `"USD"`), `start_date` (`DateTime(timezone=True)` `NOT NULL` default `utc_now`), `expected_end_date` (`DateTime(timezone=True)` `NULL`), `actual_end_date` (`DateTime(timezone=True)` `NULL`), `status` (`SAEnum(ContractStatus, name="contract_status")` `NOT NULL` default `ACTIVE`), `health_score` (`Float` `NOT NULL` default `100.0`), `created_at`, `updated_at`.
- **`contract_changes`**: `id` (`UUID` PK), `contract_id` (`UUID` `FK -> contracts.id ON DELETE CASCADE` `INDEX` `NOT NULL`), `change_type` (`String(64)` `NOT NULL`), `description` (`Text` `NOT NULL`), `cost_delta` (`Numeric(14,2)` `NOT NULL` default `0.00`), `new_end_date` (`DateTime(timezone=True)` `NULL`), `approved_by` (`String(150)` `NULL`), `risk_flagged` (`Boolean` `NOT NULL` default `False`), `created_at` (`DateTime(timezone=True)` `NOT NULL` default `utc_now`).
- **`procurement_metrics`**: `id` (`UUID` PK), `period_label` (`String(64)` `NOT NULL`), `department` (`String(150)` `NOT NULL` default `"ALL"`), `total_tenders` (`Integer` `NOT NULL` default `0`), `flagged_tenders` (`Integer` `NOT NULL` default `0`), `total_contracts` (`Integer` `NOT NULL` default `0`), `high_risk_contracts` (`Integer` `NOT NULL` default `0`), `average_health_score` (`Float` `NOT NULL` default `100.0`), `total_spend` (`Numeric(14,2)` `NOT NULL` default `0.00`), `computed_at` (`DateTime(timezone=True)` `NOT NULL` default `utc_now`).

---

## 2. Existing CSV & Historical Data Contracts

Inspected [backend/app/modules/tender/historical/](file:///c:/projects/tender-gaurd/backend/app/modules/tender/historical) (`dataset_loader.py`, `historical_repository.py`, `schemas.py`, `validators.py`), [config.py](file:///c:/projects/tender-gaurd/backend/app/modules/tender/config.py), [service.py](file:///c:/projects/tender-gaurd/backend/app/modules/tender/service.py), [router.py](file:///c:/projects/tender-gaurd/backend/app/modules/tender/router.py), and [data/raw/](file:///c:/projects/tender-gaurd/data/raw):

- **Required CSV Filenames (`REQUIRED_DATASET_FILES` in `validators.py`)**:
  1. `historical_tenders.csv`: `tender_id`, `title`, `category`, `department`, `currency`, `estimated_value`, `published_date`, `data_source`
  2. `historical_awards.csv`: `tender_id`, `winning_company_id`, `winning_company_name`, `awarded_value`, `bids_received`, `award_date`, `data_source`
  3. `companies.csv`: `company_id`, `company_name`, `data_source`
  4. `tender_document_texts.csv`: `tender_id`, `category`, `document_text`, `data_source`
- **All Columns Required Non-Empty**: `dataset_loader.py` rejects rows with any blank/missing required column, mismatched column counts, duplicate IDs (`tender_id`, `company_id`), non-positive numerics (`estimated_value`, `awarded_value`, `bids_received`), or invalid ISO-8601 dates (`YYYY-MM-DD`).
- **Cross-File Validation Rules (`validate_cross_references`)**:
  - `awards.tender_id` and `documents.tender_id` must exist in `historical_tenders.csv`.
  - `awards.winning_company_id` must exist in `companies.csv`, and `winning_company_name` must match `companies.company_name` (case-insensitive).
  - `documents.category` must match `tenders.category` (case-insensitive).
  - `awards.award_date >= tenders.published_date`.
  - Every tender in `historical_tenders.csv` is expected to have a matching row in `tender_document_texts.csv` (otherwise a `missing_document_text` issue is recorded).
- **Provenance & Synthetic-Data Rules**:
  - `historical_repository.py` checks `data_source != "real_procurement"` to set `is_synthetic=True`.
  - `TENDER_ALLOW_SYNTHETIC` (`False` by default) acts as the server-side master switch; when `False`, all `is_synthetic=True` records are excluded from similarity and price benchmarks.
  - `TENDER_MIN_BENCHMARK_SAMPLE_SIZE` (`2` by default, `ge=1`) cannot be lowered by API requests.
  - `HistoricalPriceBenchmarkProvider` compares **only** `estimated_value` against historical `estimated_value` (never `awarded_value`), filtered strictly by `currency` + `category` + `department`.
  - `get_cached_historical_repository()` caches loaded CSVs by `(resolved_dir, file mtimes)`.

---

## 3. Four-Module Data Requirements

| Module | Required Historical / Demo Data | Existing Pipeline / Model Needs |
| :--- | :--- | :--- |
| **Tender Intelligence (Chinmay)** | Tender ID/ref, title, category, department, currency, `estimated_value`, `published_date`, `document_text` (or PDF/DOCX), `data_source` | `TenderService` + `HistoricalTenderRepository` + `HistoricalPriceBenchmarkProvider` + `evaluate_document_similarity`. Needs `>= 2` tenders per `(department, category, currency)` for price benchmarks and non-empty `document_text` for TF-IDF similarity. |
| **Bidder Intelligence (Vishal)** | Companies (`company_id`, `name`, `registration_number`, optional `tax_id`, `address`, `director_names`), `bids` (`tender_id`, `company_id`, `bid_amount`, `currency`, `status`, `submitted_at`, `document_hash`), `winning_company_id` | `bid_analyzer.py` needs `>= 2` bids on a tender to detect shared directors/addresses (`CompanyRelationship`), duplicate `document_hash`, or `>= 3` bids for price CV anomalies (`price_anomaly.py`). |
| **Investigation Intelligence (Sushanth)** | Cases (`case_number`, `alert_id`, `tender_id`, `title`, `priority`, `status`), evidence, assignments, logs | **Should NOT fabricate fake evidence or real-looking fraud findings.** Real historical dataset should leave investigation tables empty (or keep any synthetic UI demo cases strictly isolated in a separate synthetic seed). |
| **Contract Intelligence (Apeksha)** | Awarded tenders (`tender_id`, `winning_company_id`, `awarded_value`, `award_date`), contract `start_date`, `expected_end_date`, `actual_end_date`, `status`, `contract_changes` (`cost_delta`, `new_end_date`, `change_type`) | `contract_monitor.py` evaluates `cost_overrun > 15%` (`current_value` vs `original_value`), `>= 2` deadline extensions or `actual_end_date > expected_end_date`, and `>= 3` change orders. |

---

## 4. Entity Relationships

```text
USERS ──(created_by)──▶ TENDERS ──(tender_id FK)──▶ TENDER_DOCUMENTS
                           │                        TENDER_ANALYSES
                           ├──(tender_id FK)──▶ BIDS ◀──(company_id FK)── COMPANIES
                           │                                                 │
                           ├──(tender_id FK)──▶ BIDDER_ALERTS ◀──(alert_id)── BIDDER_ALERT_COMPANIES
                           │                         │
                           ├──(tender_id FK)─────────┼──(alert_id FK, nullable)──▶ INVESTIGATION_CASES ──▶ EVIDENCE / ASSIGNMENTS / LOGS
                           │                                                              ▲
                           └──(tender_id FK)──▶ CONTRACTS ◀──(company_id FK)──────────────┘ (NO direct contract_id FK; indirect/text only)
                                                   │
                                                   └──(contract_id FK)──▶ CONTRACT_CHANGES
```

- **Direct Foreign Keys**:
  - `tenders` → `tender_documents`, `tender_analyses`, `bids`, `bidder_alerts`, `investigation_cases` (nullable), `contracts`.
  - `companies` → `company_relationships` (self-referential `source_company_id`, `target_company_id`), `bids`, `bidder_alert_companies`, `contracts`.
  - `bidder_alerts` → `bidder_alert_companies`, `investigation_cases` (`alert_id`, nullable).
  - `contracts` → `contract_changes`.
- **Indirect / Missing Foreign Keys**:
  - **Tender/Award → Contract**: `Contract` references `tenders.id` + `companies.id` directly, **not** `bids.id` (no direct FK to the winning `Bid`).
  - **Contract → InvestigationCase**: `investigation_cases` has `alert_id` (`bidder_alerts.id`) and `tender_id` (`tenders.id`), **no `contract_id` FK**. Linking a contract anomaly to an investigation case is indirect via `tender_id` or text notes.
  - **Historical CSVs → DB**: `TG-001`..`TG-xxx` map to `tenders.reference_code` (not `UUID` PKs), and `companies.csv` lacks `registration_number` (`UNIQUE NOT NULL` in `companies` table).

---

## 5. Exact Recommended CSV Filenames & Schemas (~500 Real Tenders Target)

Keep **real** (`data/raw/` with `data_source="real_procurement"`, or `"karnataka_kppp"` if `historical_repository.py` is updated later — see Section 10) and **synthetic** (`data/synthetic/`, `data_source="synthetic_demo"`) strictly separated.

### 5.1 Core Files (Compatible with Existing `dataset_loader.py`)
1. **`data/raw/historical_tenders.csv`** (~500 rows, Real)
   - Purpose: Tender metadata & estimated budgets for Tender Intelligence.
   - Columns: `tender_id` (`str`, PK), `title` (`str`), `category` (`str`), `department` (`str`), `currency` (`str`, `"INR"`), `estimated_value` (`Decimal > 0`), `published_date` (`YYYY-MM-DD`), `data_source` (`str`).
   - Required: All 8 columns non-empty.
2. **`data/raw/companies.csv`** (~150–400 rows, Real — unique suppliers appearing in real bids/awards)
   - Purpose: Supplier directory.
   - Columns: `company_id` (`str`, PK), `company_name` (`str`), `data_source` (`str`).
   - Required: All 3 columns non-empty.
3. **`data/raw/historical_awards.csv`** (~200–450 rows, Real — only tenders with confirmed award records)
   - Purpose: Award outcomes (`awarded_value` kept strictly separate from `estimated_value`).
   - Columns: `tender_id` (`str`, PK/FK → `historical_tenders`), `winning_company_id` (`str`, FK → `companies`), `winning_company_name` (`str`), `awarded_value` (`Decimal > 0`), `bids_received` (`int > 0`), `award_date` (`YYYY-MM-DD >= published_date`), `data_source` (`str`).
4. **`data/raw/tender_document_texts.csv`** (~500 rows, Real — extracted text or tender title/scope description; only non-empty texts)
   - Purpose: Similarity corpus for `evaluate_document_similarity`.
   - Columns: `tender_id` (`str`, PK/FK → `historical_tenders`), `category` (`str`, must match `historical_tenders.category`), `document_text` (`str`), `data_source` (`str`).

### 5.2 Extended Module CSVs (For Bidder & Contract Intelligence — Separate from `dataset_loader.py` Core 4)
5. **`data/raw/historical_bids.csv`** (~500–1,500 rows, Real — only where actual bidder-level quotes exist in source)
   - Purpose: Multi-bidder evaluation & price clustering for Bidder Intelligence.
   - Columns: `bid_id` (`str`, PK), `tender_id` (`str`, FK), `company_id` (`str`, FK), `bid_amount` (`Decimal > 0`), `currency` (`str`, `"INR"`), `bid_status` (`BidStatus` enum), `submitted_at` (`YYYY-MM-DD` or ISO-8601), `data_source` (`str`).
6. **`data/raw/historical_contracts.csv`** (~200–450 rows, Real — derived 1-to-1 from `historical_awards.csv` where award value/date exist)
   - Purpose: Baseline post-award contracts for Contract Intelligence.
   - Columns: `contract_number` (`str`, PK), `tender_id` (`str`, FK), `company_id` (`str`, FK), `title` (`str`), `original_value` (`Decimal > 0`, = `awarded_value`), `current_value` (`Decimal > 0`, = `awarded_value` if no real variations exist), `currency` (`str`, `"INR"`), `start_date` (`YYYY-MM-DD`, = `award_date`), `expected_end_date` (`YYYY-MM-DD` nullable), `status` (`ContractStatus` enum), `data_source` (`str`).
7. **`data/synthetic/synthetic_contract_changes.csv`** (Optional synthetic demo only — **0 real rows** unless real variation data exists)
   - Purpose: Demo cost/deadline overrun testing without contaminating real KPPP records.
   - Columns: `change_id` (`str`, PK), `contract_number` (`str`, FK), `change_type` (`str`), `description` (`str`), `cost_delta` (`Decimal`), `new_end_date` (`YYYY-MM-DD` nullable), `data_source` (`"synthetic_demo"`).

---

## 6. Real-Data Compatibility (`Vonter/blr-tenders-bids`)

**Verified via web inspection**: `github.com/Vonter/blr-tenders-bids` is a public repository maintained by Vivek Vonter containing tidy Bengaluru civic procurement tender and bid records sourced from Karnataka's **KPPP** (Karnataka Public Procurement Portal) and **eProcurement** portal (departments such as BWSSB, BESCOM, BMTC, BDA, GBA, BSMILE), backing `Vonter/tender-sir`.  
**Unverified from search summary alone**: Exact internal CSV filenames and column header spellings inside `Vonter/blr-tenders-bids` could not be directly read via web search and must be confirmed directly against the downloaded/cloned repository before running the ETL generator.

| TenderGuard Field | Expected Karnataka KPPP / eProcurement Source | Mapping Type | Notes & Limitations |
| :--- | :--- | :--- | :--- |
| `tender_id` / `reference_code` | Portal tender ID / reference number | **Direct** | Must be unique; strip whitespace. |
| `title` | Tender title / work description | **Direct** | Useful fallback for `document_text` if PDFs are absent. |
| `department` | Procuring department / agency (e.g., BBMP, BWSSB, BESCOM) | **Direct / Normalize** | Standardize abbreviations consistently. |
| `category` | Procurement category (Works / Goods / Services) | **Transform / Map** | Map portal category labels cleanly; must match across `historical_tenders.csv` and `tender_document_texts.csv`. |
| `currency` | Implicit INR on Karnataka portals | **Constant (`INR`)** | Never mix with `USD`. |
| `estimated_value` | Tender estimated cost / put-to-tender value | **Direct (`Decimal > 0`)** | Drop or log rows with `<= 0` or missing estimates. |
| `published_date` | Publish / NIT date | **Transform (`YYYY-MM-DD`)** | Convert portal datetime/DD-MM-YYYY to strict ISO `YYYY-MM-DD`. |
| `winning_company_id` / `company_name` | Selected bidder / contractor name (if awarded) | **Transform** | Generate deterministic `CMP-xxxx` IDs from normalized company names; `registration_number` / `directors` / `address` are **missing** in KPPP tender summaries. |
| `awarded_value`, `bids_received`, `award_date` | Financial bid opening / award summary | **Conditional / Missing** | Present only for awarded tenders; **never invent** for open/cancelled tenders. |
| `document_text` | Full RFP PDF text | **Missing / Partial** | Unless PDFs are downloaded & parsed via PyMuPDF, only short title/scope descriptions exist; cannot reliably detect full RFP restrictive clauses from titles alone. |
| `contract_changes`, `investigation_cases` | Post-award variations / vigilance cases | **Unavailable** | Not part of KPPP tender/bid feeds; **must not be fabricated** as real data. |

---

## 7. Missing-Data & Provenance Rules

1. **No Fabrication**: Missing `estimated_value`, `awarded_value`, `bid_amount`, `bids_received`, `award_date`, or `contract_changes` must never be guessed or backfilled with averages.
2. **Strict `data_source` Tagging**:
   - Real Karnataka records: set `data_source = "real_procurement"` (Note: `historical_repository.py` currently sets `is_synthetic = (data_source != "real_procurement")`; see Section 9).
   - Synthetic demo fixtures (e.g., investigation cases, contract change orders, synthetic RFP clause tests): store in `data/synthetic/` with `data_source = "synthetic_demo"`.
3. **Date & Numeric Integrity**: Only positive `Decimal` values (`> 0`) and ISO `YYYY-MM-DD` dates with `award_date >= published_date` are accepted by `dataset_loader.py`.

---

## 8. Recommended Row Counts (for ~500 Real Tenders Target)

- `historical_tenders.csv`: **~500** real tenders (only records with valid non-zero `estimated_value` and `published_date`).
- `tender_document_texts.csv`: **~500** (1-to-1 with `historical_tenders.csv`, using extracted PDF text or real scope/title text; exclude tenders with blank text).
- `companies.csv`: **~150–400** unique normalized real suppliers (derived from actual bidders/winners).
- `historical_awards.csv`: **~200–450** (strictly the subset of the 500 tenders that have confirmed real awards).
- `historical_bids.csv`: **~500–1,500** (strictly the subset with real multi-bidder quotes).
- `historical_contracts.csv`: **~200–450** (1-to-1 with real `historical_awards.csv`).
- `contract_changes` / `investigation_cases`: **0 real rows** (only optional separate synthetic fixtures in `data/synthetic/`).

---

## 9. Potential Compatibility Issues

1. **`data_source` String Check in `historical_repository.py`**: Currently `historical_repository.py` evaluates `is_synthetic = doc.data_source != "real_procurement"` (lines 207 & 261). Therefore, real Karnataka CSV rows **must** use `data_source="real_procurement"` (not `"karnataka_kppp"`) unless that check is updated later to a whitelist of real sources.
2. **Missing `registration_number` & `director_names` for `companies` DB Table**: Importing real companies into PostgreSQL `companies` requires a unique `registration_number` (e.g., deterministic `KPPP-<company_id>`), and `relationship_detector.py` cannot detect shared directors/addresses if those fields are absent in KPPP.
3. **1-to-1 Requirement in `validate_cross_references()`**: `validators.py` flags any tender without a row in `tender_document_texts.csv` as `missing_document_text` (causing `load_historical_dataset(strict=True)` to fail). Every row in `historical_tenders.csv` must have a non-empty `document_text` in `tender_document_texts.csv`.
4. **`tender_analyses` Schema Drift on Supabase**: Before running Phase 3/4 `TenderAnalysis` persistence against Supabase, Vishal must apply the Alembic migration for `risk_score` / `price_deviation_pct` nullability and `report_snapshot JSON`.

---

## 10. Things That Must Not Be Changed

Any external dataset-generation process **must strictly respect** these existing contracts and validation rules:
1. **Exact filenames in `data/raw/`**: `historical_tenders.csv`, `historical_awards.csv`, `companies.csv`, `tender_document_texts.csv`.
2. **Exact column headers** defined in `REQUIRED_DATASET_FILES` ([validators.py](file:///c:/projects/tender-gaurd/backend/app/modules/tender/historical/validators.py#L14-L48)) — no renamed, missing, or blank required columns.
3. **`data_source` provenance contract**: `"real_procurement"` for verified real records (so `is_synthetic=False`), `"synthetic_demo"` for any synthetic fixtures — never label synthetic records as real.
4. **Value separation**: Never copy `awarded_value` into `estimated_value` or vice versa.
5. **Strict validation rules**: Positive `Decimal` amounts (`> 0`), positive integer `bids_received` (`> 0`), ISO `YYYY-MM-DD` dates, `award_date >= published_date`, exact `tender_id` & `company_id` referential integrity, exact `winning_company_name` match with `companies.csv`, and exact `category` match between `historical_tenders.csv` and `tender_document_texts.csv`.
6. **Enum values**: Only valid enum strings from [backend/app/shared/enums.py](file:///c:/projects/tender-gaurd/backend/app/shared/enums.py).
7. **Server-side safety defaults**: Do not bypass `TENDER_ALLOW_SYNTHETIC=false` or `TENDER_MIN_BENCHMARK_SAMPLE_SIZE >= 2`.

---

## 11. Final Dataset Generation Plan

1. **Fetch & Inspect Source Repo**: Clone/download `Vonter/blr-tenders-bids` and inspect its exact CSV/Parquet headers and sample rows.
2. **Filter & Clean Real Tenders (~500)**: Select ~500 tenders with valid positive `estimated_value`, valid `published_date`, non-empty title/scope, `department`, and normalized `category`; assign `currency="INR"`, `data_source="real_procurement"`.
3. **Extract Companies & Awards (Subset Only)**: Deduplicate real winning/bidding suppliers into `companies.csv` (`CMP-xxxx`); emit `historical_awards.csv` only where real award amount, date (`>= published_date`), and bid count exist.
4. **Build Document Texts**: Populate `tender_document_texts.csv` 1-to-1 with `historical_tenders.csv` using real extracted RFP text or real work descriptions.
5. **Generate Extended Bidder/Contract CSVs (Real Subset Only)**: Emit `historical_bids.csv` and `historical_contracts.csv` strictly from verified real fields; keep any synthetic demo cases/contract-changes isolated in `data/synthetic/`.
6. **Validate**: Run `load_historical_dataset(strict=True)` against `data/raw/` to confirm `0` validation issues before use.
