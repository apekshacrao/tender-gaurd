<!-- Owner: Vishal | Module: Bidder Data Pipeline -->
# TenderGuard Bidder Intelligence — Data Ingestion Pipeline

This package implements **Stage 3.1 (Inspection)** and **Stage 3.2 (Automated Ingestion)** for the Hugging Face `fireboy21/tenders_aoc` procurement dataset without modifying raw records or running model training.

---

## 1. Source Files & Disk-Space Requirements

| Asset | Target Key | Size | Approximate Disk Space Needed (Raw + Extracted Parquet) |
| :--- | :--- | :--- | :--- |
| `registered_companies.csv` | Streamed directly | ~565 MiB (592,921,427 B) | ~300–600 MiB (Parquet only) |
| `aoc_tenders.db` | `--target aoc` | ~6.14 GiB (6,594,818,048 B) | ~12–15 GiB free recommended |
| `tenders_vps.db` | `--target tenders` | ~6.21 GiB (6,672,879,616 B) | ~12–15 GiB free recommended |

Ensure at least **25–30 GiB** free disk space before downloading and extracting both SQLite databases.

---

## 2. Expected Data Directory Structure (Gitignored)

```text
backend/data/
├── raw/
│   └── tenders_aoc/
│       ├── inspection_report.json
│       ├── *_sample.jsonl
│       ├── aoc_tenders.db              # downloaded on demand
│       ├── aoc_tenders.db.download.json
│       ├── tenders_vps.db              # downloaded on demand
│       └── tenders_vps.db.download.json
├── processed/
│   └── tenders_aoc/
│       ├── registered_companies/       # part_*.parquet, _checkpoint.json, _malformed_rows.jsonl
│       ├── aoc_tenders/
│       │   ├── aoc_tenders/            # part_*.parquet, _checkpoint.json, _manifest.json
│       │   ├── aoc_details/
│       │   └── aoc_list_queue/
│       └── tenders_vps/
│           ├── tenders/
│           └── tender_details/
└── features/                           # reserved for Stage 3.3+
```

---

## 3. Commands (Run from `backend/` with `.venv` Activated)

Activate the environment first:

```powershell
cd C:\Users\Vishal S Naik\MyProjects\tender-gaurd\backend
.\.venv\Scripts\Activate.ps1
```

### A. Ingest `registered_companies.csv` (Chunked Streaming → Parquet)

Run a bounded sample first (recommended for smoke testing):

```powershell
python -m app.modules.bidder.pipeline.company_csv_ingestor --chunk-size 1000 --max-rows 5000
```

Ingest the full file in 50,000-row batches (resumes automatically if interrupted):

```powershell
python -m app.modules.bidder.pipeline.company_csv_ingestor --chunk-size 50000
```

To restart from scratch, pass `--no-resume`.

### B. Download SQLite Databases Separately (Resumable)

Download the **AOC database** first (`aoc_tenders.db`):

```powershell
python -m app.modules.bidder.pipeline.sqlite_downloader --target aoc
```

Download the **Tender database** (`tenders_vps.db`) when ready:

```powershell
python -m app.modules.bidder.pipeline.sqlite_downloader --target tenders
```

#### Resuming Interrupted Downloads
If a download is interrupted by network loss or `Ctrl+C`, re-run the **exact same command** (`--target aoc` or `--target tenders`). The downloader inspects `<filename>.part`, verifies `.download.json`, sends an HTTP `Range: bytes=<offset>-` header, and verifies final byte length + SHA-256 checksum before moving `.part` into place. Use `--no-resume` only if you want to discard `.part` and restart from byte 0.

### C. Extract SQLite Tables in Batches → Parquet

Extract all tables from `aoc_tenders.db`:

```powershell
python -m app.modules.bidder.pipeline.sqlite_extractor --db-path data/raw/tenders_aoc/aoc_tenders.db --batch-size 50000
```

Extract all tables from `tenders_vps.db`:

```powershell
python -m app.modules.bidder.pipeline.sqlite_extractor --db-path data/raw/tenders_aoc/tenders_vps.db --batch-size 50000
```

Extract specific tables or a bounded sample:

```powershell
python -m app.modules.bidder.pipeline.sqlite_extractor --db-path data/raw/tenders_aoc/aoc_tenders.db --tables aoc_tenders aoc_details --batch-size 10000 --max-rows 50000
```

---

## 4. Validating Output Files

1. **Company CSV ingestion**: Check `backend/data/processed/tenders_aoc/registered_companies/_checkpoint.json` (`completed`, `rows_written`, `malformed_rows_count`, `duplicate_rows_skipped`).
2. **SQLite downloads**: Re-running `sqlite_downloader --target aoc` on a finished file verifies exact byte size and SHA-256 and returns `status: "already_exists"`.
3. **SQLite extraction**: Check `_extraction_summary.json` (`"all_row_counts_valid": true`) and each table's `_manifest.json` (`source_row_count == extracted_row_count`). Exit code is `0` only if all extracted table row counts match SQLite.
4. **Unit tests (synthetic fixtures only)**:
   ```powershell
   pytest app/modules/bidder/tests -v
   ```
