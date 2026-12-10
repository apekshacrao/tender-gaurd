# Owner: Vishal | Module: Bidder Data Pipeline
from dataclasses import dataclass, field
from pathlib import Path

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
