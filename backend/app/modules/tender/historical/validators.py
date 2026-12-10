# Owner: Chinmay | Module: Tender
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Optional

from app.modules.tender.historical.schemas import (
    DatasetValidationIssue,
    HistoricalAwardRecordSchema,
    HistoricalCompanyRecordSchema,
    HistoricalDocumentTextSchema,
    HistoricalTenderRecordSchema,
)

REQUIRED_DATASET_FILES: dict[str, tuple[str, ...]] = {
    "historical_tenders.csv": (
        "tender_id",
        "title",
        "category",
        "department",
        "currency",
        "estimated_value",
        "published_date",
        "data_source",
    ),
    "historical_awards.csv": (
        "tender_id",
        "winning_company_id",
        "winning_company_name",
        "awarded_value",
        "bids_received",
        "award_date",
        "data_source",
    ),
    "companies.csv": (
        "company_id",
        "company_name",
        "data_source",
    ),
    "tender_document_texts.csv": (
        "tender_id",
        "category",
        "document_text",
        "data_source",
    ),
}


def resolve_project_root() -> Path:
    """Resolve the repository root independently of the current working directory."""
    # backend/app/modules/tender/historical/validators.py -> parents[5] is repo root
    candidate = Path(__file__).resolve().parents[5]
    if (candidate / "backend").is_dir():
        return candidate
    for parent in Path(__file__).resolve().parents:
        if (parent / "data" / "raw").is_dir() or (parent / "backend").is_dir():
            return parent
    return candidate


def resolve_raw_data_dir(raw_dir: Optional[Path] = None) -> Path:
    """Return the resolved path to `data/raw` (or an explicit override path)."""
    if raw_dir is not None:
        return Path(raw_dir).resolve()
    return (resolve_project_root() / "data" / "raw").resolve()


def validate_non_empty(
    value: Optional[str],
    *,
    field_name: str,
    file_name: str,
    row_number: int,
    identifier: Optional[str] = None,
    raw_row: Optional[dict[str, object]] = None,
) -> tuple[Optional[str], Optional[DatasetValidationIssue]]:
    """Validate that a required string field is present and non-empty."""
    cleaned = (value or "").strip()
    if not cleaned:
        return None, DatasetValidationIssue(
            file_name=file_name,
            row_number=row_number,
            issue_type="missing_value",
            identifier=identifier,
            message=f"Missing or empty required field '{field_name}'.",
            raw_row=raw_row,
        )
    return cleaned, None


def parse_positive_decimal(
    value: Optional[str],
    *,
    field_name: str,
    file_name: str,
    row_number: int,
    identifier: Optional[str] = None,
    raw_row: Optional[dict[str, object]] = None,
) -> tuple[Optional[Decimal], Optional[DatasetValidationIssue]]:
    """Safely parse a strictly positive Decimal value."""
    cleaned = (value or "").strip()
    if not cleaned:
        return None, DatasetValidationIssue(
            file_name=file_name,
            row_number=row_number,
            issue_type="missing_value",
            identifier=identifier,
            message=f"Missing numeric value for '{field_name}'.",
            raw_row=raw_row,
        )
    try:
        parsed = Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return None, DatasetValidationIssue(
            file_name=file_name,
            row_number=row_number,
            issue_type="invalid_numeric",
            identifier=identifier,
            message=f"Invalid numeric value '{cleaned}' for '{field_name}'.",
            raw_row=raw_row,
        )
    if parsed <= 0:
        return None, DatasetValidationIssue(
            file_name=file_name,
            row_number=row_number,
            issue_type="invalid_numeric",
            identifier=identifier,
            message=f"Field '{field_name}' must be greater than zero (got {cleaned}).",
            raw_row=raw_row,
        )
    return parsed, None


def parse_positive_int(
    value: Optional[str],
    *,
    field_name: str,
    file_name: str,
    row_number: int,
    identifier: Optional[str] = None,
    raw_row: Optional[dict[str, object]] = None,
) -> tuple[Optional[int], Optional[DatasetValidationIssue]]:
    """Safely parse a strictly positive integer value."""
    cleaned = (value or "").strip()
    if not cleaned:
        return None, DatasetValidationIssue(
            file_name=file_name,
            row_number=row_number,
            issue_type="missing_value",
            identifier=identifier,
            message=f"Missing integer value for '{field_name}'.",
            raw_row=raw_row,
        )
    try:
        parsed = int(cleaned)
    except ValueError:
        return None, DatasetValidationIssue(
            file_name=file_name,
            row_number=row_number,
            issue_type="invalid_numeric",
            identifier=identifier,
            message=f"Invalid integer value '{cleaned}' for '{field_name}'.",
            raw_row=raw_row,
        )
    if parsed <= 0:
        return None, DatasetValidationIssue(
            file_name=file_name,
            row_number=row_number,
            issue_type="invalid_numeric",
            identifier=identifier,
            message=f"Field '{field_name}' must be positive (got {cleaned}).",
            raw_row=raw_row,
        )
    return parsed, None


def parse_iso_date(
    value: Optional[str],
    *,
    field_name: str,
    file_name: str,
    row_number: int,
    identifier: Optional[str] = None,
    raw_row: Optional[dict[str, object]] = None,
) -> tuple[Optional[date], Optional[DatasetValidationIssue]]:
    """Safely parse an ISO-8601 date string (YYYY-MM-DD)."""
    cleaned = (value or "").strip()
    if not cleaned:
        return None, DatasetValidationIssue(
            file_name=file_name,
            row_number=row_number,
            issue_type="missing_value",
            identifier=identifier,
            message=f"Missing date value for '{field_name}'.",
            raw_row=raw_row,
        )
    try:
        return date.fromisoformat(cleaned), None
    except ValueError:
        return None, DatasetValidationIssue(
            file_name=file_name,
            row_number=row_number,
            issue_type="invalid_date",
            identifier=identifier,
            message=f"Invalid ISO date '{cleaned}' for '{field_name}'.",
            raw_row=raw_row,
        )


def validate_cross_references(
    tenders: list[HistoricalTenderRecordSchema],
    awards: list[HistoricalAwardRecordSchema],
    companies: list[HistoricalCompanyRecordSchema],
    documents: list[HistoricalDocumentTextSchema],
) -> list[DatasetValidationIssue]:
    """Check referential integrity across loaded tenders, awards, companies, and documents."""
    issues: list[DatasetValidationIssue] = []
    tender_map = {t.tender_id: t for t in tenders}
    company_map = {c.company_id: c for c in companies}
    doc_ids = {d.tender_id for d in documents}

    for award in awards:
        tender = tender_map.get(award.tender_id)
        if not tender:
            issues.append(
                DatasetValidationIssue(
                    file_name="historical_awards.csv",
                    issue_type="unmatched_tender_id",
                    identifier=award.tender_id,
                    message=f"Award references unknown tender_id '{award.tender_id}'.",
                )
            )
        elif award.award_date < tender.published_date:
            issues.append(
                DatasetValidationIssue(
                    file_name="historical_awards.csv",
                    issue_type="chronology_error",
                    identifier=award.tender_id,
                    message=(
                        f"Award date ({award.award_date}) precedes tender published_date "
                        f"({tender.published_date})."
                    ),
                )
            )

        company = company_map.get(award.winning_company_id)
        if not company:
            issues.append(
                DatasetValidationIssue(
                    file_name="historical_awards.csv",
                    issue_type="unmatched_company_id",
                    identifier=award.winning_company_id,
                    message=f"Award for '{award.tender_id}' references unknown company_id '{award.winning_company_id}'.",
                )
            )
        elif company.company_name.strip().lower() != award.winning_company_name.strip().lower():
            issues.append(
                DatasetValidationIssue(
                    file_name="historical_awards.csv",
                    issue_type="company_name_mismatch",
                    identifier=award.tender_id,
                    message=(
                        f"Award winning_company_name '{award.winning_company_name}' does not match "
                        f"companies.csv name '{company.company_name}' for {award.winning_company_id}."
                    ),
                )
            )

    for doc in documents:
        tender = tender_map.get(doc.tender_id)
        if not tender:
            issues.append(
                DatasetValidationIssue(
                    file_name="tender_document_texts.csv",
                    issue_type="unmatched_tender_id",
                    identifier=doc.tender_id,
                    message=f"Document references unknown tender_id '{doc.tender_id}'.",
                )
            )
        elif tender.category.strip().lower() != doc.category.strip().lower():
            issues.append(
                DatasetValidationIssue(
                    file_name="tender_document_texts.csv",
                    issue_type="category_mismatch",
                    identifier=doc.tender_id,
                    message=(
                        f"Document category '{doc.category}' does not match tender category "
                        f"'{tender.category}'."
                    ),
                )
            )

    for tender in tenders:
        if tender.tender_id not in doc_ids:
            issues.append(
                DatasetValidationIssue(
                    file_name="tender_document_texts.csv",
                    issue_type="missing_document_text",
                    identifier=tender.tender_id,
                    message=f"Tender '{tender.tender_id}' has no document text record.",
                )
            )

    return issues
