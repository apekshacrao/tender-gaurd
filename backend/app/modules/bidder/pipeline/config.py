# Owner: Vishal | Module: Bidder Data Pipeline
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

BACKEND_DIR = Path(__file__).resolve().parents[4]
DATA_DIR = BACKEND_DIR / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
FEATURES_DATA_DIR = DATA_DIR / "features"

DEFAULT_DATASET_ID = "fireboy21/tenders_aoc"
DEFAULT_CONFIGS: tuple[str, ...] = (
    "tenders",
    "tender_details",
    "aoc_tenders",
    "aoc_details",
)

# Actual preview/streamable CSV files currently hosted in fireboy21/tenders_aoc
# when the declared data/<config>/*.parquet files are absent on Hugging Face Hub.
DEFAULT_HUB_CSV_FALLBACKS: dict[str, str] = {
    "tenders": "top_10_tenders_vps__tenders.csv",
    "tender_details": "top_10_tenders_vps__tender_details.csv",
    "aoc_tenders": "top_10_aoc_tenders__aoc_tenders.csv",
    "aoc_details": "top_10_aoc_tenders__aoc_details.csv",
    "registered_companies": "registered_companies.csv",
}

REGISTERED_COMPANIES_COLUMNS: tuple[str, ...] = (
    "CORPORATE_IDENTIFICATION_NUMBER",
    "COMPANY_NAME",
    "COMPANY_STATUS",
    "COMPANY_CLASS",
    "COMPANY_CATEGORY",
    "COMPANY_SUB_CATEGORY",
    "DATE_OF_REGISTRATION",
    "REGISTERED_STATE",
    "AUTHORIZED_CAP",
    "PAIDUP_CAPITAL",
    "INDUSTRIAL_CLASS",
    "PRINCIPAL_BUSINESS_ACTIVITY_AS_PER_CIN",
    "REGISTERED_OFFICE_ADDRESS",
    "REGISTRAR_OF_COMPANIES",
    "EMAIL_ADDR",
    "LATEST_YEAR_ANNUAL_RETURN",
    "LATEST_YEAR_FINANCIAL_STATEMENT",
)


@dataclass(frozen=True)
class SourceAssetSpec:
    """Verified Hugging Face Hub source file specification."""

    key: str
    filename: str
    expected_size_bytes: int
    expected_sha256: str
    tables: tuple[str, ...] = ()


SOURCE_ASSETS: dict[str, SourceAssetSpec] = {
    "aoc": SourceAssetSpec(
        key="aoc",
        filename="aoc_tenders.db",
        expected_size_bytes=6_594_818_048,
        expected_sha256="ec8ef7711a17b7cae9e0414c2403b119a0a31c4dec49ed7055b38ec0df5f7586",
        tables=("aoc_tenders", "aoc_details", "aoc_list_queue"),
    ),
    "tenders": SourceAssetSpec(
        key="tenders",
        filename="tenders_vps.db",
        expected_size_bytes=6_672_879_616,
        expected_sha256="b1994cfb6dd2d5da9ed1d9ac8d6bbc7083178f155e92a65628e87a38e4c64d01",
        tables=("tenders", "tender_details"),
    ),
    "companies": SourceAssetSpec(
        key="companies",
        filename="registered_companies.csv",
        expected_size_bytes=592_921_427,
        expected_sha256="b23842d80703f2251581eb3b7c342ba92763f4d8ea85e1aeb2e7a1006a2e7006",
    ),
}


@dataclass(frozen=True)
class DatasetInspectionConfig:
    """Configuration for reproducible streaming dataset inspection."""

    dataset_id: str = DEFAULT_DATASET_ID
    configs: tuple[str, ...] = DEFAULT_CONFIGS
    sample_size: int = 200
    raw_output_dir: Path = RAW_DATA_DIR / "tenders_aoc"
    report_output_path: Path = RAW_DATA_DIR / "tenders_aoc" / "inspection_report.json"
    preview_records: int = 2
    hub_csv_fallbacks: dict[str, str] = field(
        default_factory=lambda: dict(DEFAULT_HUB_CSV_FALLBACKS)
    )
    include_registered_companies: bool = True


@dataclass(frozen=True)
class CompanyCsvIngestionConfig:
    """Configuration for chunked, resumable `registered_companies.csv` ingestion."""

    dataset_id: str = DEFAULT_DATASET_ID
    filename: str = "registered_companies.csv"
    local_source_path: Optional[Path] = None
    processed_dir: Path = PROCESSED_DATA_DIR / "tenders_aoc" / "registered_companies"
    chunk_size: int = 10_000
    max_rows: Optional[int] = None
    resume: bool = True
    dedupe_key: Optional[str] = "CORPORATE_IDENTIFICATION_NUMBER"
    expected_columns: tuple[str, ...] = REGISTERED_COMPANIES_COLUMNS


@dataclass(frozen=True)
class SqliteDownloadConfig:
    """Configuration for controlled, resumable Hugging Face SQLite acquisition."""

    dataset_id: str = DEFAULT_DATASET_ID
    target_key: str = "aoc"
    raw_dir: Path = RAW_DATA_DIR / "tenders_aoc"
    chunk_bytes: int = 8 * 1024 * 1024
    timeout_seconds: float = 60.0
    max_retries: int = 5
    backoff_seconds: float = 2.0
    min_free_bytes_buffer: int = 512 * 1024 * 1024
    verify_sha256: bool = True
    resume: bool = True


@dataclass(frozen=True)
class SqliteExtractionConfig:
    """Configuration for batched SQLite-to-Parquet table extraction."""

    db_path: Path = RAW_DATA_DIR / "tenders_aoc" / "aoc_tenders.db"
    output_dir: Path = PROCESSED_DATA_DIR / "tenders_aoc"
    tables: Optional[tuple[str, ...]] = None
    batch_size: int = 25_000
    max_rows_per_table: Optional[int] = None
    resume: bool = True
    overwrite: bool = False
