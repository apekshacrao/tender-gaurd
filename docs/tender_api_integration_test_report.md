<!-- Owner: Chinmay | Module: Tender Intelligence / QA -->
# TenderGuard – Tender Intelligence API Integration Test Report

## 1. Test Environment & Database Type
- **API Server**: Running local FastAPI application (`http://127.0.0.1:8000`)
- **Database**: Supabase PostgreSQL (`PostgreSQL 17.12 on aarch64-unknown-linux-gnu`)
- **Driver / ORM**: `psycopg2-binary 2.9.13` + `SQLAlchemy 2.1.10` (`postgresql+psycopg2`)
- **Server Synthetic-Data Setting**: `TENDER_ALLOW_SYNTHETIC=false`, `TENDER_MIN_BENCHMARK_SAMPLE_SIZE=2`
- **Historical Corpus Loaded**: `data/raw/` (`500` `real_procurement` tenders & scope texts)
- **Authentication**: Tender routes (`/api/v1/tenders/*`) currently have no `Depends(get_current_user)` guard; tested directly via HTTP.
- **Test Records Created**: Clearly labelled demo tenders `QA-DEMO-1796988632` (`63485dad-317b-4ed1-966a-cd3f6e8cc5a1`) and `QA-NODOC-1796988632` (`f7169240-e2b4-4a8f-90f8-5c62cef4ca12`). No existing records were modified or deleted.

---

## 2. Endpoint-by-Endpoint Results & 3. HTTP Status Codes

| # | Test Case | Endpoint | Expected | Actual | Result |
|---:|---|---|---:|---:|---|
| 1 | Liveness probe | `GET /health` | 200 | **200** | PASS |
| 2 | OpenAPI contract discovery | `GET /openapi.json` | 200 | **200** | PASS |
| 3 | Create demo tender | `POST /api/v1/tenders/` | 201 | **201** | PASS |
| 4 | List tenders with pagination | `GET /api/v1/tenders/?page=1&page_size=50` | 200 | **200** | PASS |
| 5 | Retrieve tender by UUID | `GET /api/v1/tenders/{tender_id}` | 200 | **200** | PASS |
| 6 | Upload valid PDF (`qa_demo_rfp.pdf`) | `POST /api/v1/tenders/{tender_id}/documents` | 201 | **201** | PASS |
| 7 | Reject unsupported `.txt` upload | `POST /api/v1/tenders/{tender_id}/documents` | 400 | **400** | PASS |
| 8 | Run Tender Intelligence analysis | `POST /api/v1/tenders/{tender_id}/analyze` | 200 | **200** | PASS |
| 9 | Retrieve persisted analysis snapshot | `GET /api/v1/tenders/{tender_id}/analysis` | 200 | **200** | PASS |
| 10 | Non-existent tender UUID (detail) | `GET /api/v1/tenders/{0000...}` | 404 | **404** | PASS |
| 11 | Malformed tender UUID (detail) | `GET /api/v1/tenders/not-a-uuid` | 422 | **422** | PASS |
| 12 | Non-existent tender UUID (analyze) | `POST /api/v1/tenders/{0000...}/analyze` | 404 | **404** | PASS |
| 13 | Missing multipart file on upload | `POST /api/v1/tenders/{tender_id}/documents` | 422 | **422** | PASS |
| 14 | Repeated analysis request | `POST /api/v1/tenders/{tender_id}/analyze` | 200 | **200** | PASS |
| 15 | Analyze before upload & missing benchmark | `POST /api/v1/tenders/{tid2}/analyze` | 200 | **200** | PASS |
| 16 | Negative `estimated_budget` validation | `POST /api/v1/tenders/` | 422 | **422** | PASS |
| 17 | `min_benchmark_sample_size=0` validation | `POST /api/v1/tenders/{tender_id}/analyze` | 422 | **422** | PASS |

**Totals**: `17` executed, `17` passed, `0` failed, `0` skipped.

---

## 4. Sanitized Response Summaries

### `POST /api/v1/tenders/{tender_id}/documents` (Valid PDF)
- `id`: `0d91aa22-6979-498f-b6b8-c5bf95d2cc59`
- `tender_id`: `63485dad-317b-4ed1-966a-cd3f6e8cc5a1`
- `file_name`: `qa_demo_rfp.pdf`
- `mime_type`: `application/pdf`
- `file_size_bytes`: `1043`
- `checksum_sha256`: `cdb6f25c25554f9bfe54412751eb1f0115637a03cd97381c45f093e286bf6e58` (verified exact match with uploaded bytes)

### `POST /api/v1/tenders/{tender_id}/analyze` (`category="WORKS"`, `allow_synthetic=true` requested)
- `id`: `37c6a7f7-f897-4b45-a8f6-497b89e1b270`
- `risk_score`: `50.0` (`risk_classification`: `"elevated"`)
- `analysis_status`: `"partial"`
- `analysis_coverage`: `0.8`
- `evaluated_components`: `["clause_analyzer", "similarity_analyzer"]`
- `unavailable_components`: `["price_analyzer"]`
- `unavailable_reasons`: `{"price_analyzer": "benchmark_unavailable"}`
- `price_deviation_pct`: `null` (unavailable data is NOT treated as `0.0`)
- `allow_synthetic`: `false`, `synthetic_data_used`: `false`
- `provenance`: `requested_allow_synthetic=true`, `server_allow_synthetic=false`, `synthetic_override_blocked=true`, `similarity_data_sources=["real_procurement"]`, `price_data_sources=[]`
- `restrictive_clauses`: `2` findings detected (`sole brand LuminaX`, `48 hours` submission window) with evidence, explanations, and recommendations
- `disclaimer`: Non-accusatory review disclaimer present ("do not constitute proof of corruption, fraud, or illegal activity...")

### `GET /api/v1/tenders/{tender_id}/analysis`
- Returned the **exact** persisted snapshot (`get_an_data == an_data` evaluated `True`), confirming no silent recomputation on `GET`.

---

## 5. Analysis Component Availability
- **`clause_analyzer`**: Available and executed on extracted PDF text (`2` findings).
- **`similarity_analyzer`**: Available and executed against the `real_procurement` corpus in `data/raw/` (`WORKS` category, `0` high-similarity flags on the demo text).
- **`price_analyzer`**: Reported `"benchmark_unavailable"` (`price_deviation_pct: null`) because the demo department `"QA Demo Urban Infrastructure Department"` has no matching historical records in `data/raw/`. Missing data was cleanly excluded from the score (`analysis_coverage: 0.8`) rather than treated as zero risk.

---

## 6. Database Persistence Verification (Read-Only)
Read-only SQL queries against Supabase confirmed:
- **`tenders`**: Both `QA-DEMO-1796988632` and `QA-NODOC-1796988632` persisted with expected UUIDs, departments, currencies, and budgets.
- **`tender_documents`**: `qa_demo_rfp.pdf` persisted with `file_size_bytes=1043`, `length(extracted_text)=222`, and matching SHA-256 checksum.
- **`tender_analyses`**:
  - `37c6a7f7-f897-4b45-a8f6-497b89e1b270`: `risk_score=50.0`, `price_deviation_pct=None`, `report_snapshot` stored as JSON object (`snap_status='partial'`, `snap_coverage='0.8'`).
  - `fdaa1d75-8d50-48fa-aa1b-67ea58fb1801` (repeated analyze): `risk_score=50.0`, `price_deviation_pct=None`, `report_snapshot` stored as JSON object.
  - `0d959439-8b9d-451c-b279-ec92eabbf5f7` (`QA-NODOC-1796988632`): `risk_score=None`, `price_deviation_pct=None`, `report_snapshot` stored as JSON object (`snap_status='insufficient_data'`, `snap_coverage='0.0'`), confirming nullable risk columns work properly in PostgreSQL.

---

## 7. Edge-Case Results
All 8 edge-case tests passed:
- Non-existent UUID on `GET /tenders/{id}` and `POST /analyze` -> `404 NOT_FOUND`.
- Malformed UUID -> `422 VALIDATION_ERROR`.
- Missing file on upload -> `422 VALIDATION_ERROR`.
- Unsupported `.txt` file -> `400 BAD_REQUEST`.
- Repeated `POST /analyze` -> `200 OK`, new analysis snapshot persisted.
- Analyze before document upload & missing benchmark -> `200 OK`, `risk_score=null`, `price_deviation_pct=null`, `analysis_status="insufficient_data"`.
- Negative budget & `min_benchmark_sample_size=0` -> `422 VALIDATION_ERROR`.

---

## 8. Failed Tests & Exact Reasons
- None (`0` failures).

---

## 9. Bugs, Configuration Notes, or Integration Issues Discovered
- **Application/API Bugs**: None observed in the Tender Intelligence endpoints during this run.
- **Missing Historical Data**: `price_analyzer` returned `benchmark_unavailable` for the synthetic demo department (`"QA Demo Urban Infrastructure Department"`), which is expected given no matching department records exist in `data/raw/`.
- **Configuration / Auth Observations**:
  - `TENDER_ALLOW_SYNTHETIC=false` is enforced server-side and blocked `allow_synthetic=true` in the API request (`synthetic_override_blocked=true`).
  - Tender Intelligence endpoints currently do not require JWT authentication (coordinate with Apeksha/team before enabling auth enforcement).

---

## 10. Overall Verdict
**PASS** — All 17 end-to-end API integration checks and read-only Supabase PostgreSQL persistence checks passed without errors.
