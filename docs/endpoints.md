<!-- Owner: Shared | Module: Documentation -->
# Backend Endpoint Catalog & Frontend Page Mapping

Base API prefix: `/api/v1` (except `/health`).
All `/api/v1/*` endpoints return the standard `APIResponse[T]` envelope:
`{ "success": boolean, "message": string, "data": T | null, "error": { "code": string, "message": string, "details": any } | null }`.

---

## 1. Existing Backend Endpoints

### System & Health
| Method | Path | Query / Request Params | Response `data` Shape |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | None | `{ status: string }` |
| `GET` | `/api/v1/data/health` | None | `{ status, version, postgresql_connected, analytical_data_ready, feature_version }` |
| `GET` | `/api/v1/data/availability` | None | `{ overall_ready, postgresql_available, sources: DataSourceStatus[] }` |
| `GET` | `/api/v1/data/statistics` | None | `{ data_version, acquisition_status, last_processed_at, total_source_rows_acquired, datasets: DatasetStat[], entity_resolution_summary, ml_readiness_summary }` |

### Auth (`/api/v1/auth`)
| Method | Path | Query / Request Params | Response `data` Shape |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/auth/register` | Body: `{ email, full_name, password, role? }` | `UserResponse` |
| `POST` | `/api/v1/auth/login` | Body: `{ email, password }` | `{ access_token, token_type, user: UserResponse }` |
| `GET` | `/api/v1/auth/me` | Header: `Authorization: Bearer <token>` | `UserResponse` |

### Tender Intelligence (`/api/v1/tenders`)
| Method | Path | Query / Request Params | Response `data` Shape |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/tenders/` | Body: `TenderCreateRequest` | `TenderResponse` |
| `GET` | `/api/v1/tenders/` | Query: `page`, `page_size` | `PaginatedResponse<TenderResponse>` |
| `GET` | `/api/v1/tenders/{tender_id}` | Path: `tender_id` (UUID) | `TenderResponse` |
| `POST` | `/api/v1/tenders/{tender_id}/documents` | Path: `tender_id`; Multipart `file` | `TenderDocumentResponse` |
| `POST` | `/api/v1/tenders/{tender_id}/analyze` | Path: `tender_id`; Optional body `{ category?, allow_synthetic?, min_benchmark_sample_size? }` | `TenderAnalysisResponse` |
| `GET` | `/api/v1/tenders/{tender_id}/analysis` | Path: `tender_id` (UUID) | `TenderAnalysisResponse` |
| `GET` | `/api/v1/tenders/{tender_id}/awards` | Path: `tender_id`; Query: `page`, `page_size` | `PaginatedResponse<AwardSummary>` |
| `GET` | `/api/v1/tenders/{tender_id}/participants` | Path: `tender_id` | `TenderParticipantsResponse` |

### Historical Procurement & Awards (`/api/v1/procurement/tenders`, `/api/v1/awards`, `/api/v1/companies`)
| Method | Path | Query / Request Params | Response `data` Shape |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/procurement/tenders` | Query: `q`, `tender_id`, `organisation`, `state`, `status`, `published_from`, `published_to`, `sort_by`, `sort_order`, `page`, `page_size` | `PaginatedResponse<TenderSummary>` |
| `GET` | `/api/v1/procurement/tenders/{tender_id}` | Path: `tender_id` | `TenderDetail` |
| `GET` | `/api/v1/procurement/tenders/{tender_id}/awards` | Path: `tender_id`; Query: `page`, `page_size` | `PaginatedResponse<AwardSummary>` |
| `GET` | `/api/v1/procurement/tenders/{tender_id}/participants` | Path: `tender_id` | `TenderParticipantsResponse` |
| `GET` | `/api/v1/awards` | Query: `q`, `tender_id`, `organisation`, `bidder_id`, `resolution_status`, `date_from`, `date_to`, `sort_by`, `sort_order`, `page`, `page_size` | `PaginatedResponse<AwardSummary>` |
| `GET` | `/api/v1/awards/{award_id}` | Path: `award_id` | `AwardDetail` |
| `GET` | `/api/v1/companies` | Query: `q`, `state`, `status`, `sort_by`, `sort_order`, `page`, `page_size` | `PaginatedResponse<CompanySummary>` |
| `GET` | `/api/v1/companies/{company_id}` | Path: `company_id` (CIN) | `CompanyProfile` |

### Bidders, Cartel Alerts & Stage 6 Intelligence (`/api/v1/bidders`, `/api/v1/intelligence`)
| Method | Path | Query / Request Params | Response `data` Shape |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/bidders/companies` | Body: `CompanyCreateRequest` | `CompanyResponse` |
| `GET` | `/api/v1/bidders/companies` | Query: `page`, `page_size` | `PaginatedResponse<CompanyResponse>` |
| `GET` | `/api/v1/bidders/companies/{company_id}` | Path: `company_id` (UUID) | `CompanyResponse` |
| `POST` | `/api/v1/bidders/bids` | Body: `BidCreateRequest` | `BidResponse` |
| `GET` | `/api/v1/bidders/tenders/{tender_id}/bids` | Path: `tender_id` (UUID) | `BidResponse[]` |
| `POST` | `/api/v1/bidders/tenders/{tender_id}/analyze` | Path: `tender_id` (UUID) | `TenderBidAnalysisResponse` |
| `GET` | `/api/v1/bidders/alerts` | Query: `page`, `page_size` | `PaginatedResponse<BidderAlertResponse>` |
| `GET` | `/api/v1/bidders/alerts/{alert_id}` | Path: `alert_id` (UUID) | `BidderAlertResponse` |
| `GET` | `/api/v1/bidders` | Query: `q`, `resolved_only`, `min_awards`, `sort_by`, `sort_order`, `page`, `page_size` | `PaginatedResponse<BidderSummary>` |
| `GET` | `/api/v1/bidders/{bidder_id}` | Path: `bidder_id` | `BidderProfile` |
| `GET` | `/api/v1/bidders/{bidder_id}/participations` | Path: `bidder_id`; Query: `tender_id`, `date_from`, `date_to`, `sort_by`, `sort_order`, `page`, `page_size` | `PaginatedResponse<BidderParticipation>` |
| `GET` | `/api/v1/bidders/{bidder_id}/awards` | Path: `bidder_id`; Query: `tender_id`, `organisation`, `date_from`, `date_to`, `sort_by`, `sort_order`, `page`, `page_size` | `PaginatedResponse<BidderAward>` |
| `GET` | `/api/v1/bidders/{bidder_id}/history` | Path: `bidder_id`; Query: `limit` | `BidderHistory` |
| `GET` | `/api/v1/bidders/{bidder_id}/relationships` | Path: `bidder_id`; Query: `relationship_type`, `page`, `page_size` | `PaginatedResponse<BidderRelationship>` |
| `GET` | `/api/v1/bidders/{bidder_id}/features` | Path: `bidder_id` | `BidderFeatureDetail` |
| `GET` | `/api/v1/bidders/{bidder_id}/intelligence` | Path: `bidder_id` | `BidderIntelligenceResponse` |
| `GET` | `/api/v1/bidders/{bidder_id}/intelligence/evidence` | Path: `bidder_id`; Query: `category`, `severity`, `page`, `page_size` | `PaginatedResponse<EvidenceItem>` |
| `GET` | `/api/v1/bidders/{bidder_id}/intelligence/behavior` | Path: `bidder_id` | `BehavioralAnalysisResponse` |
| `GET` | `/api/v1/bidders/{bidder_id}/intelligence/relationships` | Path: `bidder_id`; Query: `relationship_type`, `page`, `page_size` | `RelationshipIntelligenceResponse` |
| `GET` | `/api/v1/bidders/{bidder_id}/intelligence/priority` | Path: `bidder_id` | `InvestigationPriorityAssessment` |
| `GET` | `/api/v1/intelligence/overview` | None | `IntelligenceOverviewResponse` |

### Investigations (`/api/v1/investigations`)
| Method | Path | Query / Request Params | Response `data` Shape |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/investigations/cases` | Body: `CaseCreateRequest` (`source_module: "bidder" | "contracts"`, `source_alert_id`, `tender_id`, `case_title`, `priority`, `initial_evidence`) | `CaseOut` |
| `GET` | `/api/v1/investigations/cases` | Query: `status`, `priority`, `page`, `page_size` | `PaginatedResponse<CaseOut>` |
| `GET` | `/api/v1/investigations/cases/{case_id}` | Path: `case_id` (UUID) | `CaseOut` |
| `POST` | `/api/v1/investigations/cases/{case_id}/assign` | Path: `case_id`; Body: `{ officer_id, remarks? }` | `CaseOut` |
| `POST` | `/api/v1/investigations/cases/{case_id}/evidence` | Path: `case_id`; Body: `{ evidence_type, description, source_reference?, verification_status? }` | `EvidenceOut` |
| `PATCH` | `/api/v1/investigations/cases/{case_id}/evidence/{evidence_id}/verify` | Path: `case_id`, `evidence_id`; Body: `{ verification_status, officer_id, remarks? }` | `EvidenceOut` |
| `POST` | `/api/v1/investigations/cases/{case_id}/logs` | Path: `case_id`; Body: `{ officer_id, action, remarks? }` | `LogOut` |
| `PATCH` | `/api/v1/investigations/cases/{case_id}/status` | Path: `case_id`; Body: `{ case_status, officer_id, remarks? }` | `CaseOut` |
| `POST` | `/api/v1/investigations/ingest/bidder-alert` | Body: `BidderAlertPayload` | `CaseOut` |
| `POST` | `/api/v1/investigations/ingest/contract-alert` | Body: `ContractAlertPayload` | `CaseOut` |
| `GET` | `/api/v1/investigations/cases/{case_id}/ai-brief` | Path: `case_id` (UUID) | `dict[str, str]` |
| `GET` | `/api/v1/investigations/cases/{case_id}/dossier-report` | Path: `case_id` (UUID) | `dict[str, Any]` |

### Contracts & Health (`/api/v1/contracts`)
| Method | Path | Query / Request Params | Response `data` Shape |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/contracts/` | Body: `ContractCreateRequest` | `ContractResponse` |
| `GET` | `/api/v1/contracts/` | Query: `page`, `page_size` | `PaginatedResponse<ContractResponse>` |
| `GET` | `/api/v1/contracts/analytics/health` | None | `ProcurementHealthResponse` |
| `GET` | `/api/v1/contracts/{contract_id}` | Path: `contract_id` (UUID) | `ContractResponse` |
| `POST` | `/api/v1/contracts/{contract_id}/changes` | Path: `contract_id`; Body: `ContractChangeCreateRequest` | `ContractChangeResponse` |
| `GET` | `/api/v1/contracts/{contract_id}/history` | Path: `contract_id` (UUID) | `ContractChangeResponse[]` |
| `POST` | `/api/v1/contracts/{contract_id}/analyze` | Path: `contract_id` (UUID) | `ContractAnalysisResponse` |

---

## 2. Page-to-Endpoint Mapping

| Page | Endpoints Consumed | Data Missing / Not Available from API |
| :--- | :--- | :--- |
| **Overview** (`/`) | `GET /api/v1/tenders/`, `GET /api/v1/investigations/cases`, `GET /api/v1/bidders/alerts`, `GET /api/v1/contracts/`, `GET /api/v1/intelligence/overview`, `GET /api/v1/data/statistics` | No time-series trend endpoint exists (only grouped `entity_resolution_breakdown` counts); no single unified ranked-findings endpoint exists (the Overview composes operational items from tenders, alerts, cases, and contracts). |
| **Tender review** (`/tenders`) | `GET /api/v1/tenders/`, `POST /api/v1/tenders/`, `GET /api/v1/tenders/{tender_id}`, `POST /api/v1/tenders/{tender_id}/documents`, `POST /api/v1/tenders/{tender_id}/analyze`, `GET /api/v1/tenders/{tender_id}/analysis` | **Missing:** `PATCH /api/v1/tenders/{tender_id}/status` (to mark a tender reviewed/approved) and `"tender"` as an allowed `source_module` in `POST /api/v1/investigations/cases` (currently restricted to `"bidder" | "contracts"`). |
| **Bidder network** (`/bidders`, alias `/network` redirects to `/bidders`) | `GET /api/v1/bidders`, `GET /api/v1/bidders/{bidder_id}/intelligence`, `GET /api/v1/bidders/{bidder_id}/intelligence/relationships`, `GET /api/v1/bidders/{bidder_id}/participations`, `GET /api/v1/bidders/{bidder_id}/awards`, `GET /api/v1/bidders/alerts` | **Missing:** Server-side `min_shared_bids` edge filter on `/intelligence/relationships` (filtered client-side over returned edges; `min_awards` is supported server-side on `/api/v1/bidders`). |
| **Cases** (`/cases`) | `GET /api/v1/investigations/cases`, `GET /api/v1/investigations/cases/{case_id}`, `POST /api/v1/investigations/cases/{case_id}/assign`, `POST /api/v1/investigations/cases/{case_id}/evidence`, `PATCH /api/v1/investigations/cases/{case_id}/evidence/{evidence_id}/verify`, `POST /api/v1/investigations/cases/{case_id}/logs`, `PATCH /api/v1/investigations/cases/{case_id}/status`, `GET /api/v1/investigations/cases/{case_id}/ai-brief`, `GET /api/v1/investigations/cases/{case_id}/dossier-report`, `GET /api/v1/auth/me` | **Missing:** `GET /api/v1/users` (to list officers by name/role for assignment; manual officer UUID input or current user UUID is used instead). |
| **Contracts** (`/contracts`) | `GET /api/v1/contracts/`, `POST /api/v1/contracts/`, `GET /api/v1/contracts/{contract_id}`, `GET /api/v1/contracts/{contract_id}/history`, `POST /api/v1/contracts/{contract_id}/changes`, `POST /api/v1/contracts/{contract_id}/analyze`, `GET /api/v1/contracts/analytics/health` | **Missing:** Server-side `sort_by=pct_change` query parameter on `GET /api/v1/contracts/` (sorting by percentage change is performed client-side on the loaded page). |
| **Reports** (`/reports`) | `GET /api/v1/investigations/cases`, `GET /api/v1/investigations/cases/{case_id}/dossier-report`, `GET /api/v1/contracts/analytics/health`, `GET /api/v1/contracts/`, `GET /api/v1/data/statistics`, `GET /api/v1/intelligence/overview`, `GET /api/v1/awards` | **Missing:** Backend report export endpoint (e.g. `POST /api/v1/reports/export` for CSV/PDF generation) and `date_from`/`date_to` filtering on `/contracts/analytics/health` and `/investigations/cases`. |

---

## 3. Endpoints Still Needed by Frontend

1. `PATCH /api/v1/tenders/{tender_id}/status` — Update `publication_status` (e.g. mark tender as reviewed/published/flagged).
2. `POST /api/v1/investigations/cases` — Expand `source_module` `Literal` to include `"tender"` so tender clause findings can escalate directly into cases.
3. `GET /api/v1/users` — List vigilance officers (`id`, `full_name`, `role`) for case assignment pickers.
4. `GET /api/v1/overview/findings` (optional) — Unified server-ranked findings + time-series counts for Overview KPIs and trend charts.
5. `POST /api/v1/reports/export` — Server-side CSV/PDF export with `report_type`, `date_from`, and `date_to`.
6. `POST /api/v1/portal-events/ingest` (or equivalent) — Authenticated portal webhook ingestion/replay endpoint with an idempotency key, event payload schema, and an accepted/processed result; no matching route is registered in `backend/app/api/router.py` today. The global workflow strip therefore presents this action as unavailable and does not simulate ingestion.
7. `PATCH /api/v1/auth/me/role` (or equivalent permission-management route) — Role switching/decision authorization is not exposed by the backend. The workflow strip displays the role returned by `GET /api/v1/auth/me` when signed in, and disables switching rather than claiming a local role change.

### Frontend route coverage notes

- Implemented pages are `/`, `/tenders`, `/bidders` (with `/network` redirect), `/cases`, `/contracts`, and `/reports`.
- Tender, case, and contract detail data are currently opened in in-page sheets from their list rows. Dedicated bookmarkable routes (`/tenders/{id}`, `/cases/{id}`, `/contracts/{id}`) are not implemented yet; these are frontend route gaps, not missing API detail endpoints (the corresponding `GET` detail endpoints exist).
- The current lifecycle context strip links to the four available stage pages. It cannot carry one selected tender across every page because the backend does not expose a unified lifecycle/tender workflow resource.

### Backend route verification notes

- Routes above were cross-checked against the routers included in `backend/app/api/router.py`; `/health` is registered separately in `backend/app/main.py`.
- API responses use the `APIResponse[T]` envelope documented at the top of this page. Paginated list endpoints return `PaginatedResponse[T]` (`items`, `total`, `page`, `page_size`). For detailed endpoint response fields, the corresponding Pydantic schema is the source of truth (for example `TenderResponse`, `TenderAnalysisResponse`, `CaseOut`, `ContractResponse`).
- There is no global portal event ingestion/replay, authorization role-switch, unified lifecycle findings, or report export route. Do not infer successful actions from client state.
