<!-- Owner: Shared | Module: Architecture & QA Audit -->
# TenderGuard – Phase 0 End-to-End Workflow Audit

**Audit Date**: `2026-12-11`  
**Branch**: `ft/chinmay` (synced with `origin/main` at `92c65ca`)  
**Scope**: Full-system read-only audit of backend modules, database/migrations, authentication/RBAC, cross-module connectivity, and frontend operational workflows.

---

## 1. Baseline Verification Status

| Check | Scope | Result | Notes |
|---|---|---|---|
| **Backend Test Suite** (`DATABASE_URL="sqlite:///:memory:" pytest -q`) | All 4 modules (`tender`, `bidder`, `investigation`, `contracts`) | **172 passed, 0 failed** | Verified in SQLite; PostgreSQL-only behaviors (e.g. `psycopg2`, Supabase constraints) require live DB verification. |
| **Frontend Type-Check & Build** (`npm run lint && npm run build`) | `frontend/` (`tsc --noEmit` + `vite build`) | **PASSED (0 errors)** | `2293` modules bundled. |
| **Tender API + Supabase Integration** (`docs/tender_api_integration_test_report.md`) | Tender CRUD, PDF upload, analysis, `report_snapshot` | **17 passed, 0 failed** | Verified against live Supabase PostgreSQL 17.12. |
| **Alembic Migration Chain** (`d455f6248334 -> 4df1bfe6c729 -> bedee2f2d11e`) | `backend/alembic/versions/` | **Valid linear chain** | Note: `bedee2f2d11e` dropped `evidence.file_path`, `evidence.checksum_sha256`, `evidence.uploaded_by`, and `investigation_cases.case_number`. |

---

## 2. Capability-by-Capability Audit

### A. Authentication, RBAC & Audit Trail
- **Implemented**: `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me` (`backend/app/auth/router.py`), `User` table (`email`, `full_name`, `hashed_password`, `role`, `is_active`), `get_current_user_id` (`backend/app/core/dependencies.py`).
- **Status**: **BROKEN (Enforcement Missing)** / **NOT IMPLEMENTED (RBAC & Central Audit)**
- **Root Causes**:
  1. **Zero domain endpoints enforce authentication**: None of the routes in `tender`, `bidder`, `investigation`, `contracts`, `procurement`, or `company` declare `Depends(get_current_user_id)`. All sensitive mutations are publicly callable.
  2. **No RBAC or department scoping**: `User` has a free-text `role` (`default="analyst"`) with no role enum, no permission guard, no `department` column, and no separation-of-duties checks.
  3. **No Frontend Login Flow**: `AuthContext.tsx` and `client.ts` support `tg_access_token`, but `frontend/src/app/routes.tsx` has no `/login` route or sign-in screen.
  4. **No Centralized Audit Log**: Only per-case `InvestigationLog` exists (`investigation_logs`); tender decisions, contract changes, and auth events have no central audit table.

### B. Module 1 — Tender Intelligence (`backend/app/modules/tender/`)
- **Implemented**:
  - `POST/GET /api/v1/tenders/`, `GET /api/v1/tenders/{id}` (`tenders` table)
  - `POST /api/v1/tenders/{id}/documents` (PDF/DOCX validation, SHA-256 checksum, PyMuPDF/XML extraction, `tender_documents` table)
  - `POST/GET /api/v1/tenders/{id}/analyze` & `/analysis` (clause rules, TF-IDF similarity against `500` real scope texts in `data/raw/`, estimated-only price benchmarking, coverage-aware risk aggregation, point-in-time `report_snapshot` in `tender_analyses` table)
  - Frontend: `TenderListPage.tsx` (upload PDF/DOCX, auto-fill metadata, view findings).
- **Status**: **PARTIALLY WORKING**
- **Gaps & What Needs Repair**:
  1. **No Publication Review & Approval Gate**: No `PATCH /api/v1/tenders/{id}/status`, no finding-level review records (accept/revise/clarify/assign/escalate/dismiss), and no officer decision history.
  2. **No Document Revision Comparison**: Re-uploading a document does not diff previous vs. revised text or track resolved vs. remaining vs. newly introduced clause flags.
  3. **Incomplete `TenderPublicationStatus` enum**: Missing `analysis_pending`, `revision_requested`, `resubmitted`, `escalated`, `approved_for_publication`, `rejected` (currently only `draft`, `under_review`, `published`, `bidding_closed`, `awarded`, `cancelled`).
  4. **No Escalation to Investigation**: `POST /api/v1/investigations/cases` rejects `source_module="tender"`.

### C. Module 2 — Bidder Intelligence (`backend/app/modules/bidder/`, `procurement/`, `company/`)
- **Implemented**:
  - `GET /api/v1/intelligence/overview`, `GET /api/v1/bidders`, `GET /api/v1/bidders/{id}/intelligence/*`, `GET /api/v1/bidders/alerts`, `POST /bidders/companies`, `POST /bidders/bids`, `POST /bidders/tenders/{id}/analyze`
  - Parquet-backed historical analytics (`8,80,829` rows, `9,496` `needs_review` profiles) + NetworkX relationship graph in `BidderAnalysisPage.tsx`.
- **Status**: **PARTIALLY WORKING**
- **Gaps & What Needs Repair**:
  1. **Stage 3 Parquet Datasets Unavailable (`503`)**: `/bidders/{id}/participations` and `/bidders/{id}/awards` return `503 Service Unavailable` when `integrated_tenders` / `award_records` Parquet files are absent (frontend now guards via `/data/statistics`).
  2. **Alert-to-Case Disconnection**: `BidderAnalysisPage.tsx` links to `/cases?create=1&source=bidder&title=...` using `crypto.randomUUID()` instead of linking structured `BidderAlert` IDs (`source_alert_id`) and company references into Investigation.
  3. **No Auth Enforcement**: Company/bid creation and cartel analysis endpoints are unauthenticated.

### D. Module 3 — Investigation Intelligence (`backend/app/modules/investigation/`)
- **Implemented**:
  - `POST/GET /api/v1/investigations/cases`, `POST /cases/{id}/assign`, `POST /cases/{id}/evidence`, `PATCH /cases/{id}/evidence/{eid}/verify`, `POST /cases/{id}/logs`, `PATCH /cases/{id}/status`, `POST /ingest/bidder-alert`, `POST /ingest/contract-alert`, `GET /ai-brief`, `GET /dossier-report`
  - Tables: `investigation_cases`, `evidence`, `case_assignments`, `investigation_logs`
  - Frontend: `InvestigationDashboardPage.tsx`.
- **Status**: **PARTIALLY WORKING**
- **Gaps & What Needs Repair**:
  1. **Evidence File Upload Removed in Migration `bedee2f2d11e`**: `Evidence` model currently only stores text (`evidence_type`, `description`, `source_reference`) — `file_path`, `checksum_sha256`, `uploaded_by` were dropped in `bedee2f2d11e`, so officers cannot upload or download secured evidence files.
  2. **Missing Case Fields**: `case_number` was dropped in `bedee2f2d11e`; no `due_date`, no `description`, no `related_company_ids`, and no `escalated` status in `InvestigationStatus`.
  3. **Source Module & Duplicate Guards**: `CaseCreateRequest` restricts `source_module` to `"bidder" | "contracts"` (excluding `"tender"`), and `POST /cases` does not block duplicate cases for the same `(source_module, source_alert_id)` (only `/ingest/*` checks).
  4. **Error Envelope Inconsistency**: `InvestigationService.get_case` raises `HTTPException(404)` instead of `NotFoundException` (`APIResponse` envelope).

### E. Module 4 — Contract Intelligence (`backend/app/modules/contracts/`)
- **Implemented**:
  - `POST/GET /api/v1/contracts/`, `GET /{id}`, `POST /{id}/changes`, `GET /{id}/history`, `POST /{id}/analyze`, `GET /analytics/health`
  - Tables: `contracts`, `contract_changes`, `procurement_metrics`
  - Frontend: `ContractMonitorPage.tsx`.
- **Status**: **BROKEN (Oversight & Approval Logic)**
- **Root Causes**:
  1. **Unapproved Changes Mutate Baseline Immediately**: `ContractsService.add_change` (`backend/app/modules/contracts/service.py#L73-L99`) immediately adds `cost_delta` to `contract.current_value` and overwrites `contract.expected_end_date` upon submission, with **no** approval state (`pending`, `approved`, `rejected`, `clarification_requested`, `returned`, `escalated`) and no reviewer decision/reason!
  2. **No Supporting Document Upload on Changes**: `ContractChange` has no document/evidence attachment.
  3. **FK Error Handling**: `ContractsService.create_contract` only handles duplicate `contract_number` on `IntegrityError`; invalid `tender_id` or `company_id` raises an unhandled 500 `IntegrityError`.
  4. **Alert Escalation**: `ContractMonitorPage.tsx` escalates to `/cases` via URL query string rather than a structured `ContractAlertPayload`.

### F. Frontend Operational Readiness (`frontend/src/`)
- **Status**: **PARTIALLY WORKING**
- **Gaps**:
  - Home (`OverviewPage.tsx`) is an intelligence summary rather than an **Officer Work Queue** (pending reviews, assigned cases, evidence awaiting verification, pending contract change approvals).
  - No login/session UI (`/login`) to authenticate officers against `/api/v1/auth/login`.
  - No Tender review/revision diff workspace, no Investigation evidence file upload/download, and no Contract change approval workflow.

---

## 3. Top Security & Integrity Risks
1. **Unauthenticated Write Endpoints**: Any unauthenticated caller can create tenders, upload files, create/close investigation cases, or mutate contract values.
2. **Immediate Contract Baseline Mutation**: Any submitted `ContractChange` alters `contracts.current_value` without reviewer approval or separation of duties.
3. **Missing Evidence File Storage & Integrity**: `evidence` lacks secure file storage, SHA-256 checksums, and authorized download endpoints.
4. **No Centralized Audit Trail**: Actions outside `InvestigationLog` (e.g., tender edits, contract changes, auth events) have no immutable/append-only audit record.

---

## 4. Prioritized Repair & Implementation Plan

| Phase | Scope | Key Deliverables |
|---|---|---|
| **Phase 1: Repair Existing Workflows** | Auth/RBAC enforcement (`get_current_user_id` + role/department guards + `/login` UI), `ContractsService` FK/error handling, `InvestigationService` `NotFoundException` & duplicate guard, regression tests | `docs/phase_1_workflow_repair_report.md` |
| **Phase 2: Tender Publication Review Gate** | `TenderPublicationStatus` extension, finding-level review records, officer actions (accept/revise/clarify/assign/escalate/dismiss), document revision diffing & re-analysis, publication decision gate & UI | `docs/phase_2_publication_review_report.md` |
| **Phase 3: Investigation Workbench** | Restore/add secure evidence file upload + SHA-256 + protected download, `case_number` / `due_date` / `tender` source support, duplicate-alert guard, officer assignment history & structured disposition report | `docs/phase_3_investigation_report.md` |
| **Phase 4: Contract Variation Oversight** | `ContractChange` approval lifecycle (`pending` -> `approved`/`rejected`/`clarification`/`returned`/`escalated`), Decimal-safe variation math, baseline update only on approval, supporting docs, threshold alerts & report | `docs/phase_4_contract_oversight_report.md` |
| **Phase 5: End-to-End Cross-Module Integration** | Structured alert/case/contract links, centralized append-only `AuditEvent` trail, cross-module RBAC & integration test suite | `docs/end_to_end_test_report.md` |
| **Phase 6: Frontend Operational Integration** | Officer Work Queue home, Review/Investigation/Contract Oversight workspaces, Audit & Reporting views, full loading/empty/error/permission states | `docs/frontend_workflow_verification.md` |
