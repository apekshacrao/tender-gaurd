<!-- Owner: Shared | Module: Documentation -->
# End-to-End Integration Flow

## Procurement Integrity Lifecycle

1. **Tender Creation & Screening (`tender` — Chinmay)**
   - Procurement officer creates a tender (`POST /api/v1/tenders/`) and uploads RFP PDFs (`POST /api/v1/tenders/{tender_id}/documents`).
   - `document_parser.py` extracts text with PyMuPDF (`fitz`); AI analyzers check for tailored/restrictive eligibility clauses, duplicate specs from past tenders, and inflated cost estimates.

2. **Bidding & Cartel Detection (`bidder` — Vishal)**
   - Vendor companies are registered (`POST /api/v1/bidders/companies`) and submit bids (`POST /api/v1/bidders/bids`).
   - `POST /api/v1/bidders/tenders/{tender_id}/analyze` builds a `NetworkX` entity graph over shared directors, addresses, tax IDs, and bid document hashes, generating `BidderAlert` entries when collusion or price anomalies exceed thresholds.

3. **Case Escalation & Investigation (`investigation` — Sushanth)**
   - High-severity `BidderAlert` records escalate into `InvestigationCase` items (`POST /api/v1/investigations/cases`).
   - Investigators are assigned (`POST /cases/{case_id}/assign`), attach immutable SHA-256 hashed evidence (`POST /cases/{case_id}/evidence`), log findings (`POST /cases/{case_id}/logs`), and transition case status (`PATCH /cases/{case_id}/status`).

4. **Post-Award Execution & Health Analytics (`contracts` — Apeksha)**
   - Awarded tenders transition into active contracts (`POST /api/v1/contracts/`).
   - Scope expansions, cost overruns, and deadline extensions are tracked (`POST /contracts/{contract_id}/changes`) and scored by `cost_anomaly`, `deadline_analyzer`, and `modification_detector`.
   - Aggregated metrics power the executive health dashboard (`GET /api/v1/contracts/analytics/health`).
