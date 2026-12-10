<!-- Owner: Shared | Module: Documentation -->
# Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ TENDERS : creates
    USERS ||--o{ CASE_ASSIGNMENTS : assigned_to
    USERS ||--o{ INVESTIGATION_LOGS : authors

    TENDERS ||--o{ TENDER_DOCUMENTS : has
    TENDERS ||--o{ TENDER_ANALYSES : analyzed_by
    TENDERS ||--o{ BIDS : receives
    TENDERS ||--o{ BIDDER_ALERTS : triggers
    TENDERS ||--o{ CONTRACTS : awarded_as

    COMPANIES ||--o{ COMPANY_RELATIONSHIPS : links_from
    COMPANIES ||--o{ COMPANY_RELATIONSHIPS : links_to
    COMPANIES ||--o{ BIDS : submits
    COMPANIES ||--o{ BIDDER_ALERT_COMPANIES : implicated_in
    COMPANIES ||--o{ CONTRACTS : executes

    BIDDER_ALERTS ||--o{ BIDDER_ALERT_COMPANIES : involves
    BIDDER_ALERTS ||--o{ INVESTIGATION_CASES : escalates_to

    INVESTIGATION_CASES ||--o{ EVIDENCE : contains
    INVESTIGATION_CASES ||--o{ CASE_ASSIGNMENTS : staffed_by
    INVESTIGATION_CASES ||--o{ INVESTIGATION_LOGS : tracks

    CONTRACTS ||--o{ CONTRACT_CHANGES : modified_by
```
