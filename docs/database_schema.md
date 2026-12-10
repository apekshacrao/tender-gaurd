<!-- Owner: Shared | Module: Documentation -->
# Database Schema Specification

All tables use **UUID primary keys**, **UTC timestamps** (`created_at`, `updated_at`), and **`Numeric(14, 2)`** for monetary columns.

## Auth
- `users`: `id (UUID PK)`, `email (UNIQUE)`, `full_name`, `hashed_password`, `role`, `is_active`, `created_at`, `updated_at`

## Tender Module (Chinmay)
- `tenders`: `id (UUID PK)`, `reference_code (UNIQUE)`, `title`, `department`, `description`, `estimated_budget (Numeric(14,2))`, `currency`, `publication_status (TenderPublicationStatus)`, `submission_deadline`, `created_by (UUID FK -> users.id)`, `created_at`, `updated_at`
- `tender_documents`: `id (UUID PK)`, `tender_id (UUID FK -> tenders.id)`, `file_name`, `file_path`, `mime_type`, `file_size_bytes`, `extracted_text`, `checksum_sha256`, `uploaded_at`
- `tender_analyses`: `id (UUID PK)`, `tender_id (UUID FK -> tenders.id)`, `risk_score (Float)`, `restrictive_clauses (JSON)`, `similarity_flags (JSON)`, `price_deviation_pct (Float)`, `summary`, `analyzed_at`

## Bidder Module (Vishal)
- `companies`: `id (UUID PK)`, `name`, `registration_number (UNIQUE)`, `tax_id`, `address`, `director_names (JSON)`, `verification_status (VerificationStatus)`, `risk_rating (Float)`, `created_at`, `updated_at`
- `company_relationships`: `id (UUID PK)`, `source_company_id (UUID FK -> companies.id)`, `target_company_id (UUID FK -> companies.id)`, `relationship_type`, `confidence_score (Float)`, `evidence_meta (JSON)`, `detected_at`
- `bids`: `id (UUID PK)`, `tender_id (UUID FK -> tenders.id)`, `company_id (UUID FK -> companies.id)`, `bid_amount (Numeric(14,2))`, `currency`, `status (BidStatus)`, `submitted_at`, `document_hash`, `metadata_json (JSON)`
- `bidder_alerts`: `id (UUID PK)`, `tender_id (UUID FK -> tenders.id)`, `alert_type`, `severity`, `risk_score (Float)`, `status (AlertStatus)`, `summary`, `details (JSON)`, `created_at`, `updated_at`
- `bidder_alert_companies`: `id (UUID PK)`, `alert_id (UUID FK -> bidder_alerts.id)`, `company_id (UUID FK -> companies.id)`, `involvement_role`

## Investigation Module (Sushanth)
- `investigation_cases`: `id (UUID PK)`, `case_number (UNIQUE)`, `alert_id (UUID FK -> bidder_alerts.id nullable)`, `tender_id (UUID FK -> tenders.id nullable)`, `title`, `description`, `priority`, `status (InvestigationStatus)`, `ai_summary`, `opened_at`, `closed_at`, `updated_at`
- `evidence`: `id (UUID PK)`, `case_id (UUID FK -> investigation_cases.id)`, `title`, `evidence_type`, `file_path`, `checksum_sha256`, `uploaded_by (UUID FK -> users.id nullable)`, `notes`, `collected_at`
- `case_assignments`: `id (UUID PK)`, `case_id (UUID FK -> investigation_cases.id)`, `investigator_id (UUID FK -> users.id)`, `assigned_by (UUID FK -> users.id nullable)`, `role`, `assigned_at`
- `investigation_logs`: `id (UUID PK)`, `case_id (UUID FK -> investigation_cases.id)`, `actor_id (UUID FK -> users.id nullable)`, `action`, `notes`, `created_at`

## Contracts Module (Apeksha)
- `contracts`: `id (UUID PK)`, `contract_number (UNIQUE)`, `tender_id (UUID FK -> tenders.id)`, `company_id (UUID FK -> companies.id)`, `title`, `original_value (Numeric(14,2))`, `current_value (Numeric(14,2))`, `currency`, `start_date`, `expected_end_date`, `actual_end_date`, `status (ContractStatus)`, `health_score (Float)`, `created_at`, `updated_at`
- `contract_changes`: `id (UUID PK)`, `contract_id (UUID FK -> contracts.id)`, `change_type`, `description`, `cost_delta (Numeric(14,2))`, `new_end_date`, `approved_by`, `risk_flagged (Boolean)`, `created_at`
- `procurement_metrics`: `id (UUID PK)`, `period_label`, `department`, `total_tenders`, `flagged_tenders`, `total_contracts`, `high_risk_contracts`, `average_health_score (Float)`, `total_spend (Numeric(14,2))`, `computed_at`
