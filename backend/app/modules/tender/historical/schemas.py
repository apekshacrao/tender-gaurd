# Owner: Chinmay | Module: Tender
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, Field


class HistoricalTenderRecordSchema(BaseModel):
    """Normalized historical tender metadata record preserving source identifiers and provenance."""

    tender_id: str
    title: str
    category: str
    department: str
    currency: str
    estimated_value: Decimal
    published_date: date
    data_source: str


class HistoricalAwardRecordSchema(BaseModel):
    """Normalized historical award record kept strictly separate from estimated tender values."""

    tender_id: str
    winning_company_id: str
    winning_company_name: str
    awarded_value: Decimal
    bids_received: int
    award_date: date
    data_source: str


class HistoricalCompanyRecordSchema(BaseModel):
    """Normalized historical vendor/company directory record."""

    company_id: str
    company_name: str
    data_source: str


class HistoricalDocumentTextSchema(BaseModel):
    """Normalized historical tender document excerpt for similarity screening."""

    tender_id: str
    category: str
    document_text: str
    data_source: str


class DatasetValidationIssue(BaseModel):
    """Structured data-quality or referential-integrity issue found during CSV loading."""

    file_name: str
    row_number: Optional[int] = None
    issue_type: str
    identifier: Optional[str] = None
    message: str
    raw_row: Optional[dict[str, Any]] = None


class HistoricalDatasetBundle(BaseModel):
    """In-memory container of loaded historical CSV records, counts, and validation issues."""

    tenders: list[HistoricalTenderRecordSchema] = Field(default_factory=list)
    awards: list[HistoricalAwardRecordSchema] = Field(default_factory=list)
    companies: list[HistoricalCompanyRecordSchema] = Field(default_factory=list)
    documents: list[HistoricalDocumentTextSchema] = Field(default_factory=list)
    issues: list[DatasetValidationIssue] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)
    source_dir: str
    loaded_at: datetime


class HistoricalTenderDetailSchema(BaseModel):
    """Combined view of a historical tender with separate award, company, and document records."""

    tender: HistoricalTenderRecordSchema
    award: Optional[HistoricalAwardRecordSchema] = None
    winning_company: Optional[HistoricalCompanyRecordSchema] = None
    document: Optional[HistoricalDocumentTextSchema] = None


class HistoricalBenchmarkResultSchema(BaseModel):
    """Explainable benchmark lookup result over historical estimated tender values."""

    status: str  # "available" | "insufficient_data" | "benchmark_unavailable"
    department: Optional[str] = None
    category: Optional[str] = None
    currency: str
    sample_size: int
    min_sample_size: int
    benchmark_estimated_value: Optional[Decimal] = None
    source_record_ids: list[str] = Field(default_factory=list)
    data_sources: list[str] = Field(default_factory=list)
    is_synthetic: bool = True
    reliability_notice: str
    explanation: str
