<!-- Owner: Apeksha | Module: Contract Variation & Financial Oversight -->
# TenderGuard – Phase 4 Contract Oversight Report

**Date**: `2026-12-11`  
**Branch**: `ft/chinmay`

---

## 1. Schema & Migration Changes
- Extended `ContractChange` in [contracts/models.py](file:///c:/projects/tender-gaurd/backend/app/modules/contracts/models.py) with `proposed_revised_value`, `variation_pct`, `approval_status`, `requested_by`, `decision_reason`, `decided_at`, `supporting_doc_name`, and `supporting_doc_checksum`.
- Created Alembic migration [e4b2c71a9d30_add_contract_variation_approval_oversight.py](file:///c:/projects/tender-gaurd/backend/alembic/versions/e4b2c71a9d30_add_contract_variation_approval_oversight.py) (`down_revision = 'd91f4e8c7a12'`).

## 2. Implemented Capabilities
- **Pending Change Requests**: `POST /api/v1/contracts/{contract_id}/changes` computes Decimal-safe `proposed_revised_value` and `variation_pct`, sets `approval_status="pending"`, and preserves the approved `contracts.current_value` and `expected_end_date` baseline.
- **Approval Gate**: `POST /api/v1/contracts/{contract_id}/changes/{change_id}/decision` supports `approved`, `rejected`, `clarification_requested`, `returned_for_revision`, and `escalated` with mandatory reasons. Only `approved` updates the contract baseline.
- **Performance & Financial Oversight Report**: `GET /api/v1/contracts/{contract_id}/performance-report` returns `original_value`, `current_approved_value`, `cumulative_approved_variation`, `cumulative_variation_pct`, categorized change lists, `deadline_extensions_count`, and policy threshold `oversight_alerts`.

## 3. Verification
- All **76** Contracts module tests passed (`pytest app/modules/contracts/tests/ -v`), including [test_phase4_oversight.py](file:///c:/projects/tender-gaurd/backend/app/modules/contracts/tests/test_phase4_oversight.py).
