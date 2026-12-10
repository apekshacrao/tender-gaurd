<!-- Owner: Shared | Module: Documentation -->
# API Contracts

Base URL: `/api/v1`

## Standard Response Envelope

All endpoints return `APIResponse[T]`:

```json
{
  "success": true,
  "message": "Operation completed",
  "data": {},
  "error": null
}
```

Errors return:

```json
{
  "success": false,
  "message": "Resource not found",
  "data": null,
  "error": {
    "code": "NOT_FOUND",
    "message": "Tender not found",
    "details": null
  }
}
```

## Shared Enums

- `TenderPublicationStatus`: `draft`, `under_review`, `published`, `bidding_closed`, `awarded`, `cancelled`
- `BidStatus`: `submitted`, `under_evaluation`, `qualified`, `rejected`, `withdrawn`, `awarded`
- `AlertStatus`: `new`, `under_review`, `escalated`, `dismissed`, `resolved`
- `InvestigationStatus`: `open`, `assigned`, `investigating`, `pending_information`, `closed`, `dismissed`
- `ContractStatus`: `active`, `completed`, `terminated`, `suspended`
- `VerificationStatus`: `unverified`, `under_review`, `verified`, `rejected`

## Endpoint Catalog

### Auth (`/api/v1/auth`)
- `POST /register` — Register user
- `POST /login` — Obtain JWT access token
- `GET /me` — Current authenticated user profile

### Tender (`/api/v1/tenders` — Chinmay)
- `POST /` — Create tender
- `GET /` — List tenders (paginated)
- `GET /{tender_id}` — Get tender details
- `POST /{tender_id}/documents` — Upload & parse tender document
- `POST /{tender_id}/analyze` — Run AI clause, similarity & price analysis
- `GET /{tender_id}/analysis` — Fetch latest tender analysis

### Bidder (`/api/v1/bidders` — Vishal)
- `POST /companies` — Register company
- `GET /companies` — List companies (paginated)
- `GET /companies/{company_id}` — Get company profile
- `POST /bids` — Submit bid
- `GET /tenders/{tender_id}/bids` — List bids for tender
- `POST /tenders/{tender_id}/analyze` — Run cartel, relationship & price anomaly detection
- `GET /alerts` — List bidder alerts (paginated)
- `GET /alerts/{alert_id}` — Get bidder alert details

### Investigation (`/api/v1/investigations` — Sushanth)
- `POST /cases` — Open investigation case (from alert or manual)
- `GET /cases` — List cases (paginated)
- `GET /cases/{case_id}` — Get case with evidence, assignments & logs
- `POST /cases/{case_id}/assign` — Assign investigator
- `POST /cases/{case_id}/evidence` — Attach evidence record/file
- `POST /cases/{case_id}/logs` — Append investigation log entry
- `PATCH /cases/{case_id}/status` — Transition case status

### Contracts (`/api/v1/contracts` — Apeksha)
- `POST /` — Register awarded contract
- `GET /` — List contracts (paginated)
- `GET /{contract_id}` — Get contract details
- `POST /{contract_id}/changes` — Record contract modification/change order
- `GET /{contract_id}/history` — Get contract modification history
- `POST /{contract_id}/analyze` — Run cost, deadline & modification anomaly detection
- `GET /analytics/health` — Fetch overall procurement health metrics
