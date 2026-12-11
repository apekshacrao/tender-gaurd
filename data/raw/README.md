<!-- Owner: Chinmay | Module: Tender Dataset Provenance -->
# TenderGuard Historical Procurement Dataset (`data/raw/`)

## Source & Attribution

- **Source Repository**: [https://github.com/Vonter/blr-tenders-bids](https://github.com/Vonter/blr-tenders-bids)
- **Source Data Dictionary**: [https://github.com/Vonter/blr-tenders-bids/blob/main/DATA.md](https://github.com/Vonter/blr-tenders-bids/blob/main/DATA.md)
- **Original Portals**:
  - Karnataka Public Procurement Portal (KPPP): [https://kppp.karnataka.gov.in/](https://kppp.karnataka.gov.in/)
  - Karnataka eProcurement Portal (eProc): [https://eproc.karnataka.gov.in/](https://eproc.karnataka.gov.in/)
- **License**: Open Database License (ODbL) 1.0 — [http://opendatacommons.org/licenses/odbl/1.0/](http://opendatacommons.org/licenses/odbl/1.0/) (some individual portal contents may remain under copyright by their source publishers).
- **Retrieval Date**: `2026-12-10` (from published `data/tenders.csv.zip`, `134,218` total source rows).

---

## Generated File Summary

| File | Records | Provenance | Notes |
| :--- | :---: | :--- | :--- |
| `historical_tenders.csv` | **500** | `real_procurement` | `WORKS` (200), `SERVICES` (175), `GOODS` (125); `kppp` (488), `eproc` (12); all `INR` |
| `companies.csv` | **265** | `real_procurement` | Unique suppliers (`CMP-0001`..`CMP-0265`) extracted from `awarded_bidders` |
| `tender_document_texts.csv` | **500** | `real_procurement` | 1-to-1 scope text (`title` + `description` fallback; **not** full extracted RFP PDFs) |
| `historical_awards.csv` | **0** *(header-only)* | `real_procurement` | Source has 0 records with both `award_amount > 0` and `awarded_at` |
| `historical_bids.csv` | **0** *(header-only)* | `real_procurement` | Source `bidders` are eProc award line-items or KPPP BOQ item groups, not competing bids |
| `historical_contracts.csv` | **0** *(header-only)* | `real_procurement` | No verified complete award baseline (`award_amount` + `awarded_at`) in source |

- **Records Excluded During Filtering** (from `134,218` source rows → `92,235` eligible → `500` selected):
  - `41,922` excluded for missing or non-positive `estimated_value`.
  - `61` excluded for missing `title`, `department`, or `description`.

---

## Column Definitions

- **`historical_tenders.csv`**: `tender_id` (deterministic `<PORTAL>-<SHA256(source:tender_number)[:10]>`), `title`, `category` (`GOODS`/`WORKS`/`SERVICES`), `department`, `currency` (`INR`), `estimated_value` (`Decimal > 0`), `published_date` (`YYYY-MM-DD`), `data_source` (`real_procurement`).
- **`companies.csv`**: `company_id` (`CMP-0001`..`CMP-0265`), `company_name` (whitespace-normalized), `data_source` (`real_procurement`).
- **`tender_document_texts.csv`**: `tender_id`, `category`, `document_text` (`title` + `description` scope fallback), `data_source` (`real_procurement`).
- **`historical_awards.csv`**: `tender_id, winning_company_id, winning_company_name, awarded_value, bids_received, award_date, data_source` *(header-only)*.
- **`historical_bids.csv`**: `bid_id, tender_id, company_id, bid_amount, currency, bid_status, submitted_at, data_source` *(header-only)*.
- **`historical_contracts.csv`**: `contract_number, tender_id, company_id, title, original_value, current_value, currency, start_date, expected_end_date, status, data_source` *(header-only)*.

---

## Known Limitations

1. **Document Text Is Title/Description Fallback**: `blr-tenders-bids` stores document descriptors (`file_name`, `uuid`), not extracted RFP text; clause analysis on these rows reflects summary descriptions rather than full tender PDFs.
2. **Header-Only Awards, Bids, and Contracts**: `eproc` omits `awarded_at` (`0` rows), `kppp` omits `award_amount` (`0` rows), and `bidders` does not contain full competing-bidder quotes. No values were fabricated to fill these gaps.
3. **Regional Scope**: Records represent Bengaluru civic bodies only and are not statistically representative of all Indian government procurement.
4. **Synthetic Demo Data**: Simulated fixtures for bidding, contract changes, and investigation workflows are kept strictly separate in [data/synthetic/](../synthetic) with `data_source=synthetic_demo`.
