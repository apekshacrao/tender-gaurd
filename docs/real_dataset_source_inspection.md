<!-- Owner: Chinmay | Module: Documentation / Data Inspection -->
# Real Dataset Source Inspection (`Vonter/blr-tenders-bids`)

## 1. Source Overview & Provenance

- **Repository**: [https://github.com/Vonter/blr-tenders-bids](https://github.com/Vonter/blr-tenders-bids)
- **Data Dictionary**: [https://github.com/Vonter/blr-tenders-bids/blob/main/DATA.md](https://github.com/Vonter/blr-tenders-bids/blob/main/DATA.md)
- **Inspected File**: `data/tenders.csv.zip` (`tenders.csv`, `25,165,959` bytes compressed), retrieved on `2026-12-10`.
- **Origin Portals**: Karnataka Public Procurement Portal (`kppp`) and Karnataka eProcurement Portal (`eproc`), scoped to Bengaluru civic agencies (`BBMP`, `BWSSB`, `BESCOM`, `BMTC`, `BDA`, `BSCC`, `BWCC`, `BNCC`, `BECC`, `BSWML`, etc.).
- **License**: Open Database License (ODbL 1.0) — [http://opendatacommons.org/licenses/odbl/1.0/](http://opendatacommons.org/licenses/odbl/1.0/).
- **Row Count & Columns**: **`134,218` rows**, **`59` columns** (`eproc`: `104,955` rows; `kppp`: `29,263` rows).

---

## 2. Field Completeness & Missing-Value Analysis

| Column | Non-Empty Count | Present (%) | Missing (%) | Notes |
| :--- | :---: | :---: | :---: | :--- |
| `source` | 134,218 | 100.00% | 0.00% | `eproc` (104,955), `kppp` (29,263) |
| `tender_number` | 134,218 | 100.00% | 0.00% | Unique within `(source, tender_number)` |
| `title` | 134,218 | 100.00% | 0.00% | Non-empty across all rows |
| `department` | 134,218 | 100.00% | 0.00% | Canonical department/agency name |
| `category` | 134,218 | 100.00% | 0.00% | `WORKS` (104,720), `SERVICES` (25,608), `GOODS` (3,890) |
| `published_at` | 134,218 | 100.00% | 0.00% | ISO timestamp (`+0530` Asia/Kolkata) |
| `closes_at` | 134,205 | 99.99% | 0.01% | Submission deadline |
| `description` | 134,157 | 99.95% | 0.05% | Short scope/work description |
| `estimated_value` | 92,276 | 68.75% | 31.25% | Present on 100% of `kppp` (29,263) and 60.0% of `eproc` (62,972 `> 0`) |
| `tender_value` | 72,786 | 54.23% | 45.77% | Search-result value |
| `awarded_bidders` | 50,103 | 37.33% | 62.67% | `eproc`: 44,708; `kppp`: 5,395 |
| `award_amount` | 43,637 | 32.51% | 67.49% | **`eproc` only** (43,634 `> 0`); `kppp` has **0** |
| `awarded_at` | 5,123 | 3.82% | 96.18% | **`kppp` only** (5,123); `eproc` has **0** |
| `bidders` | 45,476 | 33.88% | 66.12% | Non-empty JSON list |
| `bidder_count` | 134,218 | 100.00% | 0.00% | Integer count (0 when unpopulated) |
| `documents` | 129,555 | 96.53% | 3.47% | Metadata descriptors only (`file_name`, `uuid`, `document_type`), **no extracted PDF/DOCX text** |
| `corrigendums` | 4,610 | 3.43% | 96.57% | `kppp` only |
| `addendums` | 6,886 | 5.13% | 94.87% | `kppp` and `eproc` |

---

## 3. Portal Asymmetry & Nested Field Findings

Inspection of 20 representative rows (`10 kppp` + `10 eproc`) and nested JSON structures revealed critical structural limitations:

1. **Zero Complete Award Records (`award_amount` + `awarded_at` + `awarded_bidders`)**:
   - `eproc` (`104,955` rows) provides `award_amount > 0` (`43,634` rows) and `awarded_bidders` (`44,708` rows), **but `awarded_at` is missing on all `104,955` rows (`0`)**.
   - `kppp` (`29,263` rows) provides `awarded_at` (`5,123` rows) and `awarded_bidders` (`5,395` rows), **but `award_amount` is missing on all `29,263` rows (`0`)**.
   - **Result**: `0` rows across the entire `134,218`-row dataset simultaneously contain both a verified `award_amount` and a verified `awarded_at`.
2. **Nested `bidders` Is Not Competing Bid-Level Data**:
   - In `eproc`, `bidders` contains **selected winning supplier line-item rows** (e.g., `group_id: 1, group_name: "DEVI ELECTRICALS", amount: 3304.0`), not all competing bidders' quotes.
   - In `kppp`, `bidders` contains **BOQ item groups** (e.g., `group_id: 1516531, group_name: "Default", amount: null`), not company names or bid prices.
3. **Nested `documents` Contains Descriptors Only**:
   - `documents` stores file metadata (`file_name`, `document_type`, `reference_type`, `uuid`) — **not** extracted RFP document text. Therefore, `tender_document_texts.csv` must use `title` + `description` as a limited tender-scope text fallback and explicitly document that full RFP text was not available.
4. **Tender Eligibility (`500` Target)**:
   - Over `92,000` rows have valid `estimated_value > 0`, `published_at`, `title`, `department`, `category`, and `description`, so selecting **500** high-quality, diverse real tenders across `WORKS`, `SERVICES`, and `GOODS` is well-supported.
