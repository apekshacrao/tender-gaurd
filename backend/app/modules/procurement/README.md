# TenderGuard — Stage 4 Backend API Documentation

## Architecture Overview

TenderGuard keeps operational relational records and multi-million-row Stage 3 analytical datasets strictly separated:

| Data Layer | Backing Store | Managed By | Purpose |
| :--- | :--- | :--- | :--- |
| Operational DB | PostgreSQL (`tenderguard_db`) | SQLAlchemy + Alembic | Auth (`users`), active tenders, operational bids, alerts, contracts, investigations |
| Stage 3 Integrated Data | Parquet (`backend/data/processed/tenders_aoc_integrated/`) + `_company_index.sqlite` | PyArrow streaming + optional read-only SQLite | Historical tenders, AOC awards, bidder participations, MCA company profiles |
| Stage 3 Engineered Features | Parquet (`backend/data/features/tenders_aoc/v1/`) | PyArrow streaming | Bidder/tender features, graph features, structural relationship edges, feature dictionary |

### Design Guarantees
- **Bounded memory**: Repositories (`CompanyProfileRepository`, `ProcurementTenderRepository`, `AwardRepository`, `AnalyticalBidderRepository`) use PyArrow column projection, early-stop batch iteration, footer-only `num_rows`, and bounded top-`K` heaps (`O(offset + limit)` RAM). Full Parquets are never loaded into Pandas during HTTP requests.
- **No fabricated data or collusion claims**:
  - `registered_companies.csv` lacks director names (`directors_available = false`), and personal email addresses are excluded from profile payloads.
  - `tenders_aoc` records contain selected/winning bidders only (`historical_award_rate` is `null`, `low_bid_count_share` reflects AOC-reported bid counts `<= 2` across won awards only).
  - Structural relationship edges include provenance and explicit non-accusatory limitation notices.
  - No ML predictions or risk scores are generated in Stage 4.

---

## Configuration

Optional environment variables in `backend/.env` (all default cleanly to `backend/data` and `v1`):

```dotenv
ANALYTICAL_DATA_DIR=data
STAGE3_FEATURE_VERSION=v1
```

---

## Implemented Endpoints (`/api/v1`)

- **Bidders** (`/api/v1/bidders`)
  - `GET /api/v1/bidders` — Paginated analytical bidders (`q`, `resolved_only`, `min_awards`, `sort_by`, `sort_order`)
  - `GET /api/v1/bidders/{bidder_id}` — Bidder profile enriched with MCA registration data when matched
  - `GET /api/v1/bidders/{bidder_id}/participations` — Winning/selected AOC participations (`tender_id`, `date_from`, `date_to`, `sort_by`)
  - `GET /api/v1/bidders/{bidder_id}/awards` — Award records (`tender_id`, `organisation`, `date_from`, `date_to`, `sort_by`)
  - `GET /api/v1/bidders/{bidder_id}/history` — Consolidated profile + recent participations & awards
  - `GET /api/v1/bidders/{bidder_id}/relationships` — Evidence-backed relationship edges
  - `GET /api/v1/bidders/{bidder_id}/features` — Read-only engineered features + dictionary & audit notes
  - *(Existing operational PostgreSQL endpoints preserved at `/api/v1/bidders/companies*`, `/bids`, `/tenders/{tender_id}/bids`, `/alerts*`)*
- **Companies** (`/api/v1/companies`)
  - `GET /api/v1/companies` — Paginated MCA registered companies (`q`, `state`, `status`, `sort_by`, `sort_order`)
  - `GET /api/v1/companies/{company_id}` — Registered company profile by normalized CIN
- **Historical Tenders & Awards**
  - `GET /api/v1/procurement/tenders` — Paginated Stage 3 `integrated_tenders` (`q`, `tender_id`, `organisation`, `state`, `status`, `published_from`, `published_to`, `sort_by`)
  - `GET /api/v1/procurement/tenders/{tender_id}` — Historical tender detail
  - `GET /api/v1/procurement/tenders/{tender_id}/awards` & `GET /api/v1/tenders/{tender_id}/awards`
  - `GET /api/v1/procurement/tenders/{tender_id}/participants` & `GET /api/v1/tenders/{tender_id}/participants`
  - `GET /api/v1/awards` & `GET /api/v1/awards/{award_id}` — AOC award records
  - *(Existing operational PostgreSQL tender CRUD/analysis preserved untouched at `/api/v1/tenders/` and `/api/v1/tenders/{uuid}`)*
- **Data & Health** (`/api/v1/data`)
  - `GET /health` & `GET /api/v1/data/health` — Public API & dependency readiness
  - `GET /api/v1/data/availability` — PostgreSQL + Stage 3 Parquet source readiness
  - `GET /api/v1/data/statistics` — Cached Stage 3 metadata & Parquet footer record counts

---

## Local Running & Verification (Windows PowerShell)

All commands run from `C:\Users\Vishal S Naik\MyProjects\tender-gaurd\backend`:

```powershell
# 1. Start the FastAPI server
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000

# 2. Inspect interactive OpenAPI docs in browser
# http://127.0.0.1:8000/docs
# http://127.0.0.1:8000/openapi.json

# 3. Example API checks
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/data/health"
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/data/availability"
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/data/statistics"
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/bidders?page=1&page_size=5&sort_by=awards_received_count&sort_order=desc"
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/companies?page=1&page_size=5&state=Karnataka"

# 4. Run full backend test suite (uses synthetic Parquet fixtures + isolated SQLite DB)
.\.venv\Scripts\python.exe -m pytest -v
```
