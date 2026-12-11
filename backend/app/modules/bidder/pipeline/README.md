<!-- Owner: Vishal | Module: Bidder Data Pipeline -->
# TenderGuard Bidder Intelligence — Stage 3 Data & ML Readiness Pipeline

This package implements the end-to-end **Stage 3** data pipeline for the Hugging Face `fireboy21/tenders_aoc` procurement dataset without modifying raw records, altering PostgreSQL/Alembic schemas, or training production models.

---

## 1. Pipeline Architecture

```text
Hugging Face (fireboy21/tenders_aoc)
  ├── registered_companies.csv (592.9 MB) ──► company_csv_ingestor.py ──► data/processed/tenders_aoc/registered_companies/
  ├── aoc_tenders.db (6.14 GiB) ──► sqlite_downloader.py ──► data/raw/tenders_aoc/ ──► sqlite_extractor.py ──► data/processed/tenders_aoc/aoc_tenders/
  └── tenders_vps.db (6.21 GiB) ──► sqlite_downloader.py ──► data/raw/tenders_aoc/ ──► sqlite_extractor.py ──► data/processed/tenders_aoc/tenders_vps/
                                                                                              │
                                                                                              ▼
                                          Stage 3.3 (cleaning.py, normalizers.py, details_parser.py, validators.py)
                                                      ──► data/processed/tenders_aoc_clean/ (+ _quarantine/)
                                                                                              │
                                                                                              ▼
                                          Stage 3.4 (integration.py, entity_resolution.py)
                                                      ──► data/processed/tenders_aoc_integrated/
                                                                                              │
                                                                                              ▼
                                          Stage 3.5 (bidder_features.py, participation/award/relationship/graph_features.py)
                                                      ──► data/features/tenders_aoc/v1/
                                                                                              │
                                                                                              ▼
                                          Stage 3.6 (ml_readiness.py)
                                                      ──► data/processed/stage_3_quality_report.{json,md}
```

---

## 2. Source Files & Disk-Space Requirements

| Asset | Target Key | Size | Approximate Disk Space Needed (Raw + Extracted + Clean/Features) |
| :--- | :--- | :--- | :--- |
| `registered_companies.csv` | Streamed directly | 592,921,427 B (~565 MiB) | ~500 MiB (Parquet only) |
| `aoc_tenders.db` | `--target aoc` | 6,594,818,048 B (~6.14 GiB) | ~12–15 GiB free |
| `tenders_vps.db` | `--target tenders` | 6,672,879,616 B (~6.21 GiB) | ~12–15 GiB free |

Recommended free disk space before full acquisition & preprocessing: **30–35 GiB**.

---

## 3. Commands (Run from `backend/` with `.venv` Activated)

```powershell
cd C:\Users\Vishal S Naik\MyProjects\tender-gaurd\backend
.\.venv\Scripts\Activate.ps1
```

### Stage 3.1 — Stream Dataset Inspection
```powershell
python -m app.modules.bidder.pipeline.inspector --sample-size 200
```

### Stage 3.2 — Acquisition & Batch Extraction
```powershell
# 1. Company CSV (chunked streaming -> Parquet, resumes automatically)
python -m app.modules.bidder.pipeline.company_csv_ingestor --chunk-size 50000

# 2. Download SQLite DBs separately (resumable via HTTP Range + SHA-256 verified)
python -m app.modules.bidder.pipeline.sqlite_downloader --target aoc
python -m app.modules.bidder.pipeline.sqlite_downloader --target tenders

# 3. Extract SQLite tables in batches -> Parquet with row-count validation
python -m app.modules.bidder.pipeline.sqlite_extractor --db-path data/raw/tenders_aoc/aoc_tenders.db --batch-size 50000
python -m app.modules.bidder.pipeline.sqlite_extractor --db-path data/raw/tenders_aoc/tenders_vps.db --batch-size 50000
```

### Stage 3.3 — Data Cleaning, JSON Flattening & Validation
```powershell
python -m app.modules.bidder.pipeline.cleaning
# Or subset:
python -m app.modules.bidder.pipeline.cleaning --datasets registered_companies aoc_tenders aoc_details
```

### Stage 3.4 — Tender/AOC Integration & Staged Entity Resolution
```powershell
python -m app.modules.bidder.pipeline.integration
```

### Stage 3.5 — Bidder Feature Engineering & NetworkX Graph
```powershell
python -m app.modules.bidder.pipeline.bidder_features --version v1
```

### Stage 3.6 — Data Quality & ML Readiness Report
```powershell
python -m app.modules.bidder.pipeline.ml_readiness
```

---

## 4. Expected Directory Structure (Data Outputs Gitignored)

```text
backend/data/
├── raw/tenders_aoc/
│   ├── acquisition_report.json
│   ├── inspection_report.json
│   ├── *_sample.jsonl
│   ├── aoc_tenders.db
│   └── tenders_vps.db
├── processed/
│   ├── stage_3_quality_report.json
│   ├── stage_3_quality_report.md
│   ├── tenders_aoc/                    # raw-equivalent extracted Parquet batches
│   ├── tenders_aoc_clean/              # standardized Parquet + _quarantine/ + _validation_report.json
│   └── tenders_aoc_integrated/         # integrated_tenders, award_records, bidder_participation, unmatched_*
└── features/tenders_aoc/v1/
    ├── bidder_features.parquet
    ├── tender_features.parquet
    ├── relationship_edges.parquet
    ├── graph_features.parquet
    └── feature_dictionary.json
```

---

## 5. Running Unit Tests (Synthetic Fixtures Only)

```powershell
pytest app/modules/bidder/tests -v
```
