<!-- Owner: Shared | Module: Phase 1 Workflow Repair -->
# TenderGuard – Phase 1 Workflow Repair Report

**Date**: `2026-12-11`  
**Branch**: `ft/chinmay`

---

## 1. Repaired Workflows & Root Causes

### A. Authentication & Role-Based Access Control (RBAC)
- **Root Cause**: `get_current_user_id` existed in `backend/app/core/dependencies.py`, but no domain router enforced it, `/auth/register` allowed self-registration with arbitrary roles (`admin`, `supervisor`), `AuthService.login` did not reject inactive accounts, and the frontend had no `/login` route.
- **Repairs Applied**:
  - Added `get_current_user` (loads active `User` from DB, rejects missing/inactive accounts with `401`) and `require_roles(*allowed_roles)` (enforces backend RBAC with `403 ForbiddenException`) in [dependencies.py](file:///c:/projects/tender-gaurd/backend/app/core/dependencies.py).
  - Restricted public self-registration in [auth/service.py](file:///c:/projects/tender-gaurd/backend/app/auth/service.py) to `SELF_REGISTRATION_ROLES` (`analyst`, `procurement_officer`) and added `is_active` check on login.
  - Enforced authentication and role guards across:
    - [tender/router.py](file:///c:/projects/tender-gaurd/backend/app/modules/tender/router.py) (`POST /`, `POST /{tender_id}/documents`, `POST /{tender_id}/analyze`, recording `created_by=current_user.id`)
    - [bidder/router.py](file:///c:/projects/tender-gaurd/backend/app/modules/bidder/router.py) (`POST /companies`, `POST /bids`, `POST /tenders/{tender_id}/analyze`)
    - [investigation/router.py](file:///c:/projects/tender-gaurd/backend/app/modules/investigation/router.py) (all `/investigations/*` endpoints protected; `assign_officer`, `verify_evidence`, and `update_status` restricted to `vigilance_officer` / `supervisor` / `admin`)
    - [contracts/router.py](file:///c:/projects/tender-gaurd/backend/app/modules/contracts/router.py) (`POST /`, `POST /{contract_id}/changes`, `POST /{contract_id}/analyze`)
  - Added [LoginPage.tsx](file:///c:/projects/tender-gaurd/frontend/src/modules/auth/pages/LoginPage.tsx), wired `/login` in [routes.tsx](file:///c:/projects/tender-gaurd/frontend/src/app/routes.tsx), and added sign-in/role display in [DashboardLayout.tsx](file:///c:/projects/tender-gaurd/frontend/src/shared/layouts/DashboardLayout.tsx).

### B. Investigation Service Integrity & Error Handling
- **Root Cause**: `InvestigationService.get_case` raised raw `HTTPException(404)` instead of `NotFoundException` (`APIResponse` envelope); `create_case` did not validate `tender_id` existence (causing 500 `IntegrityError`) or prevent duplicate cases for the same `(source_module, source_alert_id)`.
- **Repairs Applied** in [investigation/service.py](file:///c:/projects/tender-gaurd/backend/app/modules/investigation/service.py):
  - `get_case` now raises `NotFoundException("Investigation case not found")`.
  - `create_case` validates `Tender` existence (`404 NotFoundException`) and rejects duplicate `(source_module, source_alert_id)` (`409 ConflictException`).

### C. Contracts Foreign-Key Validation
- **Root Cause**: `ContractsService.create_contract` did not validate `tender_id` or `company_id` before insert, causing unhandled `500 IntegrityError` on missing foreign keys.
- **Repairs Applied** in [contracts/service.py](file:///c:/projects/tender-gaurd/backend/app/modules/contracts/service.py):
  - Validated `Tender` and `Company` existence when backed by a SQLAlchemy session (`404 NotFoundException`), while preserving unit-test mock repository compatibility.

---

## 2. Verification Results

- **Backend Test Suite (`DATABASE_URL="sqlite:///:memory:" pytest -q`)**: **176 passed, 0 failed** (including 4 new Phase 1 regression tests in [test_phase1_repairs.py](file:///c:/projects/tender-gaurd/backend/app/modules/tender/tests/test_phase1_repairs.py) covering `401` unauthenticated rejection, `403` role enforcement & self-registration blocking, `404`/`409` Investigation repairs, and `404` Contract FK validation).
- **Frontend Type-Check & Build (`npm run lint && npm run build`)**: **PASSED (0 errors)**.

---

## 3. Next Milestone
- **Phase 2 — Tender Publication Review & Approval Gate** (extend `TenderPublicationStatus`, finding-level officer review actions, document revision comparison & re-analysis, publication decision gate, and frontend Tender Review Workspace).
