# Owner: Sushanth | Module: Investigation

# Investigation Intelligence Backend

The Investigation Intelligence module ingests bidder and contract alerts, opens
and tracks vigilance cases, manages evidence and assignments, records audit
events, and produces AI briefs and dossier reports. Successful API responses
use the standard envelope:

```json
{
  "success": true,
  "message": "Description",
  "data": {},
  "error": null
}
```

## Database tables

The module defines four PostgreSQL tables:

| Table | Purpose |
| --- | --- |
| `investigation_cases` | Case source, tender, title, priority, assignee, status, and timestamps. |
| `evidence` | Evidence descriptions, references, verification status, and added timestamp. |
| `case_assignments` | Officer assignments and assignment timestamps. |
| `investigation_logs` | Officer-attributed case actions and remarks for the audit trail. |

**For Vishal (Database Lead):** `investigation_cases.source_alert_id` is an
application-validated UUID that references either `bidder_alerts.id` or
`contracts.id`, depending on `source_module`. It intentionally has no database
foreign key because the source alert can belong to either module.

## API endpoints

All paths below are relative to `/api/v1/investigations`. Responses are wrapped
in the standard envelope above. `CaseOut` includes nested evidence, assignments,
and logs.

| Method and path | Request | Successful response |
| --- | --- | --- |
| `POST /cases` | `CaseCreateRequest` | `201`; created `CaseOut`. |
| `GET /cases` | Optional `status`, `priority`; `page` (default `1`) and `page_size` (default `10`, maximum `100`). | Paginated `CaseOut` items with `total`, `page`, and `page_size`. |
| `GET /cases/{case_id}` | Case UUID path parameter. | `CaseOut` with nested records. |
| `POST /cases/{case_id}/assign` | `CaseAssignRequest` (`officer_id`, optional `remarks`). | Updated `CaseOut`, including assignment and audit log. |
| `POST /cases/{case_id}/evidence` | `EvidenceCreateRequest`. | `201`; created `EvidenceOut`. |
| `PATCH /cases/{case_id}/evidence/{evidence_id}/verify` | `EvidenceVerifyRequest` (`verification_status`, `officer_id`, optional `remarks`). | Updated `EvidenceOut`; verification is logged. |
| `POST /cases/{case_id}/logs` | `LogCreateRequest` (`officer_id`, `action`, optional `remarks`). | `201`; created `LogOut`. |
| `PATCH /cases/{case_id}/status` | `StatusUpdateRequest` (`case_status`, `officer_id`, optional `remarks`). | Updated `CaseOut`; transition is logged. |
| `POST /ingest/bidder-alert` | `BidderAlertPayload`. Duplicate open alerts return the existing case. | `201`; created or existing `CaseOut`. |
| `POST /ingest/contract-alert` | `ContractAlertPayload`. Duplicate open alerts return the existing case. | `201`; created or existing `CaseOut`. |
| `GET /cases/{case_id}/ai-brief` | Case UUID path parameter. | AI brief with engine, model, summary, and recommended gate action. |
| `GET /cases/{case_id}/dossier-report` | Case UUID path parameter. | Vigilance dossier report with case header, evidence breakdown, audit trail, and recommended action. |

## Router registration

Chinmay can mount the module router in `backend/app/api/router.py`:

```python
from app.modules.investigation.router import router as investigation_router

api_router.include_router(investigation_router)
```

The investigation router already declares the `/investigations` prefix and
`Investigations` tag, so it should be included without another prefix.

## Tests

Run the module test suite from the repository root:

```powershell
python -m pytest backend/app/modules/investigation/tests -q
```
