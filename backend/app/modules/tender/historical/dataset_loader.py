# Owner: Chinmay | Module: Tender
import csv
from pathlib import Path
from typing import Any, Optional

from app.modules.tender.historical.schemas import (
    DatasetValidationIssue,
    HistoricalAwardRecordSchema,
    HistoricalCompanyRecordSchema,
    HistoricalDatasetBundle,
    HistoricalDocumentTextSchema,
    HistoricalTenderRecordSchema,
)
from app.modules.tender.historical.validators import (
    REQUIRED_DATASET_FILES,
    parse_iso_date,
    parse_positive_decimal,
    parse_positive_int,
    resolve_raw_data_dir,
    validate_cross_references,
    validate_non_empty,
)
from app.shared.exceptions import BadRequestException
from app.shared.utils import utc_now


class HistoricalDatasetError(BadRequestException):
    """Raised when historical CSV files are missing, malformed, or fail strict validation."""


def _read_csv_rows(
    file_path: Path,
    file_name: str,
    required_columns: tuple[str, ...],
    issues: list[DatasetValidationIssue],
) -> Optional[list[tuple[int, dict[str, str]]]]:
    """Open and validate CSV headers, returning numbered rows or None on structural failure."""
    if not file_path.is_file():
        issues.append(
            DatasetValidationIssue(
                file_name=file_name,
                issue_type="missing_file",
                message=f"Required dataset file not found at '{file_path}'.",
            )
        )
        return None

    try:
        with file_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                issues.append(
                    DatasetValidationIssue(
                        file_name=file_name,
                        issue_type="malformed_file",
                        message=f"CSV file '{file_name}' is empty or missing a header row.",
                    )
                )
                return None

            missing_cols = [col for col in required_columns if col not in reader.fieldnames]
            if missing_cols:
                issues.append(
                    DatasetValidationIssue(
                        file_name=file_name,
                        issue_type="missing_columns",
                        message=f"CSV file '{file_name}' is missing required column(s): {', '.join(missing_cols)}.",
                    )
                )
                return None

            numbered_rows: list[tuple[int, dict[str, str]]] = []
            for row_num, row in enumerate(reader, start=2):
                if None in row or any(v is None for v in row.values()):
                    issues.append(
                        DatasetValidationIssue(
                            file_name=file_name,
                            row_number=row_num,
                            issue_type="malformed_row",
                            message=f"Row {row_num} in '{file_name}' has mismatched column count.",
                            raw_row=dict(row),
                        )
                    )
                    continue
                numbered_rows.append((row_num, {k: str(v) for k, v in row.items()}))
            return numbered_rows
    except (UnicodeDecodeError, csv.Error, OSError) as exc:
        issues.append(
            DatasetValidationIssue(
                file_name=file_name,
                issue_type="malformed_file",
                message=f"Failed to read CSV file '{file_name}': {exc}",
            )
        )
        return None


def _parse_companies(
    rows: list[tuple[int, dict[str, str]]],
    issues: list[DatasetValidationIssue],
) -> list[HistoricalCompanyRecordSchema]:
    file_name = "companies.csv"
    companies: list[HistoricalCompanyRecordSchema] = []
    seen_ids: set[str] = set()

    for row_num, row in rows:
        raw_row: dict[str, Any] = dict(row)
        cid, err_id = validate_non_empty(row.get("company_id"), field_name="company_id", file_name=file_name, row_number=row_num, raw_row=raw_row)
        cname, err_name = validate_non_empty(row.get("company_name"), field_name="company_name", file_name=file_name, row_number=row_num, identifier=cid, raw_row=raw_row)
        source, err_src = validate_non_empty(row.get("data_source"), field_name="data_source", file_name=file_name, row_number=row_num, identifier=cid, raw_row=raw_row)
        row_errors = [e for e in (err_id, err_name, err_src) if e is not None]
        if row_errors:
            issues.extend(row_errors)
            continue
        assert cid and cname and source
        if cid in seen_ids:
            issues.append(
                DatasetValidationIssue(
                    file_name=file_name,
                    row_number=row_num,
                    issue_type="duplicate_id",
                    identifier=cid,
                    message=f"Duplicate company_id '{cid}' in '{file_name}'.",
                    raw_row=raw_row,
                )
            )
            continue
        seen_ids.add(cid)
        companies.append(HistoricalCompanyRecordSchema(company_id=cid, company_name=cname, data_source=source))
    return companies


def _parse_tenders(
    rows: list[tuple[int, dict[str, str]]],
    issues: list[DatasetValidationIssue],
) -> list[HistoricalTenderRecordSchema]:
    file_name = "historical_tenders.csv"
    tenders: list[HistoricalTenderRecordSchema] = []
    seen_ids: set[str] = set()

    for row_num, row in rows:
        raw_row: dict[str, Any] = dict(row)
        tid, err_id = validate_non_empty(row.get("tender_id"), field_name="tender_id", file_name=file_name, row_number=row_num, raw_row=raw_row)
        title, err_title = validate_non_empty(row.get("title"), field_name="title", file_name=file_name, row_number=row_num, identifier=tid, raw_row=raw_row)
        category, err_cat = validate_non_empty(row.get("category"), field_name="category", file_name=file_name, row_number=row_num, identifier=tid, raw_row=raw_row)
        dept, err_dept = validate_non_empty(row.get("department"), field_name="department", file_name=file_name, row_number=row_num, identifier=tid, raw_row=raw_row)
        currency, err_curr = validate_non_empty(row.get("currency"), field_name="currency", file_name=file_name, row_number=row_num, identifier=tid, raw_row=raw_row)
        est, err_est = parse_positive_decimal(row.get("estimated_value"), field_name="estimated_value", file_name=file_name, row_number=row_num, identifier=tid, raw_row=raw_row)
        pub_date, err_date = parse_iso_date(row.get("published_date"), field_name="published_date", file_name=file_name, row_number=row_num, identifier=tid, raw_row=raw_row)
        source, err_src = validate_non_empty(row.get("data_source"), field_name="data_source", file_name=file_name, row_number=row_num, identifier=tid, raw_row=raw_row)

        row_errors = [e for e in (err_id, err_title, err_cat, err_dept, err_curr, err_est, err_date, err_src) if e is not None]
        if row_errors:
            issues.extend(row_errors)
            continue
        assert tid and title and category and dept and currency and est is not None and pub_date is not None and source
        if tid in seen_ids:
            issues.append(
                DatasetValidationIssue(
                    file_name=file_name,
                    row_number=row_num,
                    issue_type="duplicate_id",
                    identifier=tid,
                    message=f"Duplicate tender_id '{tid}' in '{file_name}'.",
                    raw_row=raw_row,
                )
            )
            continue
        seen_ids.add(tid)
        tenders.append(
            HistoricalTenderRecordSchema(
                tender_id=tid,
                title=title,
                category=category,
                department=dept,
                currency=currency.upper(),
                estimated_value=est,
                published_date=pub_date,
                data_source=source,
            )
        )
    return tenders


def _parse_awards(
    rows: list[tuple[int, dict[str, str]]],
    issues: list[DatasetValidationIssue],
) -> list[HistoricalAwardRecordSchema]:
    file_name = "historical_awards.csv"
    awards: list[HistoricalAwardRecordSchema] = []
    seen_ids: set[str] = set()

    for row_num, row in rows:
        raw_row: dict[str, Any] = dict(row)
        tid, err_tid = validate_non_empty(row.get("tender_id"), field_name="tender_id", file_name=file_name, row_number=row_num, raw_row=raw_row)
        cid, err_cid = validate_non_empty(row.get("winning_company_id"), field_name="winning_company_id", file_name=file_name, row_number=row_num, identifier=tid, raw_row=raw_row)
        cname, err_cname = validate_non_empty(row.get("winning_company_name"), field_name="winning_company_name", file_name=file_name, row_number=row_num, identifier=tid, raw_row=raw_row)
        awarded, err_aw = parse_positive_decimal(row.get("awarded_value"), field_name="awarded_value", file_name=file_name, row_number=row_num, identifier=tid, raw_row=raw_row)
        bids, err_bids = parse_positive_int(row.get("bids_received"), field_name="bids_received", file_name=file_name, row_number=row_num, identifier=tid, raw_row=raw_row)
        aw_date, err_date = parse_iso_date(row.get("award_date"), field_name="award_date", file_name=file_name, row_number=row_num, identifier=tid, raw_row=raw_row)
        source, err_src = validate_non_empty(row.get("data_source"), field_name="data_source", file_name=file_name, row_number=row_num, identifier=tid, raw_row=raw_row)

        row_errors = [e for e in (err_tid, err_cid, err_cname, err_aw, err_bids, err_date, err_src) if e is not None]
        if row_errors:
            issues.extend(row_errors)
            continue
        assert tid and cid and cname and awarded is not None and bids is not None and aw_date is not None and source
        if tid in seen_ids:
            issues.append(
                DatasetValidationIssue(
                    file_name=file_name,
                    row_number=row_num,
                    issue_type="duplicate_id",
                    identifier=tid,
                    message=f"Duplicate tender_id '{tid}' in '{file_name}'.",
                    raw_row=raw_row,
                )
            )
            continue
        seen_ids.add(tid)
        awards.append(
            HistoricalAwardRecordSchema(
                tender_id=tid,
                winning_company_id=cid,
                winning_company_name=cname,
                awarded_value=awarded,
                bids_received=bids,
                award_date=aw_date,
                data_source=source,
            )
        )
    return awards


def _parse_documents(
    rows: list[tuple[int, dict[str, str]]],
    issues: list[DatasetValidationIssue],
) -> list[HistoricalDocumentTextSchema]:
    file_name = "tender_document_texts.csv"
    documents: list[HistoricalDocumentTextSchema] = []
    seen_ids: set[str] = set()

    for row_num, row in rows:
        raw_row: dict[str, Any] = dict(row)
        tid, err_tid = validate_non_empty(row.get("tender_id"), field_name="tender_id", file_name=file_name, row_number=row_num, raw_row=raw_row)
        category, err_cat = validate_non_empty(row.get("category"), field_name="category", file_name=file_name, row_number=row_num, identifier=tid, raw_row=raw_row)
        doc_text, err_text = validate_non_empty(row.get("document_text"), field_name="document_text", file_name=file_name, row_number=row_num, identifier=tid, raw_row=raw_row)
        source, err_src = validate_non_empty(row.get("data_source"), field_name="data_source", file_name=file_name, row_number=row_num, identifier=tid, raw_row=raw_row)

        row_errors = [e for e in (err_tid, err_cat, err_text, err_src) if e is not None]
        if row_errors:
            issues.extend(row_errors)
            continue
        assert tid and category and doc_text and source
        if tid in seen_ids:
            issues.append(
                DatasetValidationIssue(
                    file_name=file_name,
                    row_number=row_num,
                    issue_type="duplicate_id",
                    identifier=tid,
                    message=f"Duplicate tender_id '{tid}' in '{file_name}'.",
                    raw_row=raw_row,
                )
            )
            continue
        seen_ids.add(tid)
        documents.append(
            HistoricalDocumentTextSchema(
                tender_id=tid,
                category=category,
                document_text=doc_text,
                data_source=source,
            )
        )
    return documents


def load_historical_dataset(
    raw_dir: Optional[Path] = None,
    *,
    strict: bool = False,
    raise_on_file_error: bool = True,
) -> HistoricalDatasetBundle:
    """Load and validate the four historical procurement CSVs from `data/raw/`.

    Invalid rows, missing files, and unmatched cross-references are recorded explicitly
    in `bundle.issues` rather than silently discarded.
    """
    resolved_dir = resolve_raw_data_dir(raw_dir)
    issues: list[DatasetValidationIssue] = []

    raw_rows_by_file: dict[str, Optional[list[tuple[int, dict[str, str]]]]] = {}
    for file_name, required_cols in REQUIRED_DATASET_FILES.items():
        raw_rows_by_file[file_name] = _read_csv_rows(
            resolved_dir / file_name,
            file_name,
            required_cols,
            issues,
        )

    structural_errors = [
        issue for issue in issues if issue.issue_type in {"missing_file", "malformed_file", "missing_columns"}
    ]
    if structural_errors and raise_on_file_error:
        raise HistoricalDatasetError(
            f"Unable to load historical dataset from '{resolved_dir}': {structural_errors[0].message}",
            details=[issue.model_dump() for issue in structural_errors],
        )

    companies = _parse_companies(raw_rows_by_file["companies.csv"] or [], issues)
    tenders = _parse_tenders(raw_rows_by_file["historical_tenders.csv"] or [], issues)
    awards = _parse_awards(raw_rows_by_file["historical_awards.csv"] or [], issues)
    documents = _parse_documents(raw_rows_by_file["tender_document_texts.csv"] or [], issues)

    issues.extend(validate_cross_references(tenders, awards, companies, documents))

    if strict and issues:
        raise HistoricalDatasetError(
            f"Historical dataset validation failed with {len(issues)} issue(s).",
            details=[issue.model_dump() for issue in issues],
        )

    return HistoricalDatasetBundle(
        tenders=tenders,
        awards=awards,
        companies=companies,
        documents=documents,
        issues=issues,
        counts={
            "tenders": len(tenders),
            "awards": len(awards),
            "companies": len(companies),
            "documents": len(documents),
            "issues": len(issues),
        },
        source_dir=str(resolved_dir),
        loaded_at=utc_now(),
    )
