<!-- Owner: Sushanth | Module: Investigation Workbench -->
# TenderGuard – Phase 3 Investigation Workbench Report

**Date**: `2026-12-11`  
**Branch**: `ft/chinmay`

---

## 1. Schema & Migration Changes
- Extended `InvestigationStatus` in [enums.py](file:///c:/projects/tender-gaurd/backend/app/shared/enums.py) with `escalated`.
- Extended `InvestigationCase`, `Evidence`, and `CaseAssignment` in [investigation/models.py](file:///c:/projects/tender-gaurd/backend/app/modules/investigation/models.py):
  - `InvestigationCase`: `case_number` (unique), `description`, `due_date`, `disposition_reason`, and `source_module IN ('bidder', 'contracts', 'tender')`.
  - `Evidence`: `linked_finding`, `file_name`, `file_path` (internal only), `mime_type`, `file_size_bytes`, `checksum_sha256`, `uploaded_by`.
  - `CaseAssignment`: `assigned_by`, `reason`, `due_date`.
- Created Alembic migration [d91f4e8c7a12_add_investigation_workbench_and_evidence_files.py](file:///c:/projects/tender-gaurd/backend/alembic/versions/d91f4e8c7a12_add_investigation_workbench_and_evidence_files.py) (`down_revision = 'c2a7e91f4b03'`).

## 2. Implemented Capabilities
- **Tender Alert Intake**: `POST /api/v1/investigations/cases` now supports `source_module="tender"` alongside `"bidder"` and `"contracts"`, auto-generating `case_number`.
- **Secure Evidence File Upload & Download**: `POST /api/v1/investigations/cases/{case_id}/evidence/upload` validates extension/size, computes SHA-256, stores safely under `STORAGE_PATH/investigations/{case_id}`, omits `file_path` from API responses, and serves authorized downloads via `GET .../download`.
- **Mandatory Disposition Reasons & Dossier**: Closing/dismissing a case requires `remarks` (`>= 3` chars) persisted in `disposition_reason`, and `GET .../dossier-report` includes `case_number`, `disposition_reason`, and `evidence_inventory`.

## 3. Verification
- [test_phase3_workbench.py](file:///c:/projects/tender-gaurd/backend/app/modules/investigation/tests/test_phase3_workbench.py): **PASSED** (`1 passed in 8.42s`).
