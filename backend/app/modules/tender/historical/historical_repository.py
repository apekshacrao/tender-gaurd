# Owner: Chinmay | Module: Tender
from decimal import Decimal
from functools import lru_cache
import logging
from pathlib import Path
from statistics import median
from typing import Any, Optional
from uuid import UUID

from app.modules.tender.ai.price_analyzer import (
    MINIMUM_HISTORICAL_BENCHMARK_SAMPLES,
    PriceBenchmarkRecord,
)
from app.modules.tender.ai.similarity import (
    DEFAULT_DOCUMENT_SIMILARITY_THRESHOLD,
    DEFAULT_SECTION_SIMILARITY_THRESHOLD,
    HistoricalTenderRecord,
    evaluate_document_similarity,
)
from app.modules.tender.historical.dataset_loader import (
    HistoricalDatasetError,
    load_historical_dataset,
)
from app.modules.tender.historical.validators import (
    REQUIRED_DATASET_FILES,
    resolve_raw_data_dir,
)
from app.modules.tender.historical.schemas import (
    DatasetValidationIssue,
    HistoricalAwardRecordSchema,
    HistoricalBenchmarkResultSchema,
    HistoricalCompanyRecordSchema,
    HistoricalDatasetBundle,
    HistoricalDocumentTextSchema,
    HistoricalTenderDetailSchema,
    HistoricalTenderRecordSchema,
)

logger = logging.getLogger(__name__)

SIMILARITY_PROVENANCE_DISCLAIMER = (
    "Textual similarity indicates shared phrasing or common procurement boilerplate in synthetic/historical "
    "documents and is not proof of copying, collusion, or wrongdoing."
)

SYNTHETIC_BENCHMARK_NOTICE = (
    "Derived from synthetic demonstration data (data_source='synthetic_demo'); "
    "this small starter sample is not statistically reliable for production government price benchmarks."
)


class HistoricalTenderRepository:
    """File-backed retrieval layer over validated historical procurement CSV datasets."""

    def __init__(
        self,
        bundle: Optional[HistoricalDatasetBundle] = None,
        *,
        raw_dir: Optional[Path] = None,
    ) -> None:
        self._bundle = bundle if bundle is not None else load_historical_dataset(raw_dir=raw_dir)
        self._tender_by_id = {t.tender_id: t for t in self._bundle.tenders}
        self._award_by_tender_id = {a.tender_id: a for a in self._bundle.awards}
        self._company_by_id = {c.company_id: c for c in self._bundle.companies}
        self._doc_by_tender_id = {d.tender_id: d for d in self._bundle.documents}

    @property
    def bundle(self) -> HistoricalDatasetBundle:
        """Return the underlying loaded HistoricalDatasetBundle."""
        return self._bundle

    def get_validation_issues(self) -> list[DatasetValidationIssue]:
        """Return any data-quality or referential-integrity issues detected during load."""
        return list(self._bundle.issues)

    def get_all_tenders(
        self,
        *,
        exclude_tender_id: Optional[str] = None,
    ) -> list[HistoricalTenderRecordSchema]:
        """Return all loaded historical tenders, optionally excluding one tender_id."""
        return [
            tender
            for tender in self._bundle.tenders
            if exclude_tender_id is None or tender.tender_id != exclude_tender_id
        ]

    def get_tender_by_id(self, tender_id: str) -> Optional[HistoricalTenderRecordSchema]:
        """Return a historical tender record by source tender_id."""
        return self._tender_by_id.get(tender_id)

    def filter_by_category(
        self,
        category: str,
        *,
        exclude_tender_id: Optional[str] = None,
    ) -> list[HistoricalTenderRecordSchema]:
        """Return historical tenders matching the given procurement category."""
        cat_norm = category.strip().lower()
        return [
            tender
            for tender in self.get_all_tenders(exclude_tender_id=exclude_tender_id)
            if tender.category.strip().lower() == cat_norm
        ]

    def filter_by_department(
        self,
        department: str,
        *,
        exclude_tender_id: Optional[str] = None,
    ) -> list[HistoricalTenderRecordSchema]:
        """Return historical tenders matching the given department."""
        dept_norm = department.strip().lower()
        return [
            tender
            for tender in self.get_all_tenders(exclude_tender_id=exclude_tender_id)
            if tender.department.strip().lower() == dept_norm
        ]

    def get_comparable_estimated_records(
        self,
        *,
        currency: str,
        category: Optional[str] = None,
        department: Optional[str] = None,
        exclude_tender_id: Optional[str] = None,
    ) -> list[HistoricalTenderRecordSchema]:
        """Retrieve comparable historical tender records strictly matching currency and optional filters.

        Only returns tender metadata containing `estimated_value`, never `awarded_value`.
        """
        curr_norm = currency.strip().upper()
        cat_norm = category.strip().lower() if category else None
        dept_norm = department.strip().lower() if department else None

        results: list[HistoricalTenderRecordSchema] = []
        for tender in self.get_all_tenders(exclude_tender_id=exclude_tender_id):
            if tender.currency.strip().upper() != curr_norm:
                continue
            if cat_norm and tender.category.strip().lower() != cat_norm:
                continue
            if dept_norm and tender.department.strip().lower() != dept_norm:
                continue
            results.append(tender)
        return results

    def get_documents(
        self,
        *,
        category: Optional[str] = None,
        exclude_tender_id: Optional[str] = None,
    ) -> list[HistoricalDocumentTextSchema]:
        """Retrieve historical document texts, optionally filtered by category and self-excluded."""
        cat_norm = category.strip().lower() if category else None
        docs: list[HistoricalDocumentTextSchema] = []
        for doc in self._bundle.documents:
            if exclude_tender_id is not None and doc.tender_id == exclude_tender_id:
                continue
            if cat_norm and doc.category.strip().lower() != cat_norm:
                continue
            if not doc.document_text.strip():
                continue
            docs.append(doc)
        return docs

    def get_award_for_tender(self, tender_id: str) -> Optional[HistoricalAwardRecordSchema]:
        """Return historical award record for a given tender_id."""
        return self._award_by_tender_id.get(tender_id)

    def get_company_by_id(self, company_id: str) -> Optional[HistoricalCompanyRecordSchema]:
        """Return historical company record by source company_id."""
        return self._company_by_id.get(company_id)

    def get_all_companies(self) -> list[HistoricalCompanyRecordSchema]:
        """Return all loaded company directory records."""
        return list(self._bundle.companies)

    def get_all_awards(self) -> list[HistoricalAwardRecordSchema]:
        """Return all loaded historical award records."""
        return list(self._bundle.awards)

    def get_tender_detail(self, tender_id: str) -> Optional[HistoricalTenderDetailSchema]:
        """Return tender metadata linked with separate award, company, and document records."""
        tender = self.get_tender_by_id(tender_id)
        if not tender:
            return None
        award = self.get_award_for_tender(tender_id)
        company = self.get_company_by_id(award.winning_company_id) if award else None
        document = self._doc_by_tender_id.get(tender_id)
        return HistoricalTenderDetailSchema(
            tender=tender,
            award=award,
            winning_company=company,
            document=document,
        )

    def to_similarity_records(
        self,
        *,
        category: Optional[str] = None,
        exclude_tender_id: Optional[str] = None,
    ) -> list[HistoricalTenderRecord]:
        """Convert filtered historical document texts into TF-IDF similarity corpus items."""
        docs = self.get_documents(category=category, exclude_tender_id=exclude_tender_id)
        records: list[HistoricalTenderRecord] = []
        for doc in docs:
            tender = self.get_tender_by_id(doc.tender_id)
            title = tender.title if tender else f"Historical Tender {doc.tender_id}"
            is_synthetic = doc.data_source != "real_procurement"
            records.append(
                HistoricalTenderRecord(
                    tender_id=doc.tender_id,
                    reference_code=doc.tender_id,
                    title=title,
                    text=doc.document_text,
                    is_synthetic=is_synthetic,
                    data_source=doc.data_source,
                )
            )
        return records

    def compare_document_similarity(
        self,
        query_text: str,
        *,
        category: Optional[str] = None,
        exclude_tender_id: Optional[str] = None,
        threshold: float = DEFAULT_DOCUMENT_SIMILARITY_THRESHOLD,
        section_threshold: float = DEFAULT_SECTION_SIMILARITY_THRESHOLD,
    ) -> dict[str, Any]:
        """Run existing TF-IDF similarity over historical CSV documents with provenance metadata."""
        corpus = self.to_similarity_records(category=category, exclude_tender_id=exclude_tender_id)
        result = evaluate_document_similarity(
            query_text,
            corpus,
            exclude_tender_id=exclude_tender_id,
            threshold=threshold,
            section_threshold=section_threshold,
        )
        result["category_filter"] = category
        result["matched_tender_ids"] = [flag["reference_tender_id"] for flag in result["flags"]]
        result["data_sources"] = sorted({rec.data_source or "unknown" for rec in corpus})
        result["disclaimer"] = SIMILARITY_PROVENANCE_DISCLAIMER
        return result


class HistoricalPriceBenchmarkProvider:
    """File-backed PriceBenchmarkProvider comparing estimated budgets against historical estimates."""

    def __init__(
        self,
        repository: HistoricalTenderRepository,
        *,
        min_sample_size: int = MINIMUM_HISTORICAL_BENCHMARK_SAMPLES,
    ) -> None:
        self.repository = repository
        self.min_sample_size = max(1, min_sample_size)

    def evaluate_benchmark(
        self,
        *,
        department: Optional[str] = None,
        category: Optional[str] = None,
        currency: str = "INR",
        exclude_tender_id: Optional[UUID | str] = None,
    ) -> HistoricalBenchmarkResultSchema:
        """Evaluate comparable historical estimated values with explicit sample-size & provenance status."""
        excluded_str = str(exclude_tender_id) if exclude_tender_id is not None else None
        matches = self.repository.get_comparable_estimated_records(
            currency=currency,
            category=category,
            department=department,
            exclude_tender_id=excluded_str,
        )
        source_ids = [item.tender_id for item in matches]
        data_sources = sorted({item.data_source for item in matches})
        is_synthetic = any(item.data_source != "real_procurement" for item in matches) if matches else False
        reliability_notice = (
            SYNTHETIC_BENCHMARK_NOTICE
            if is_synthetic
            else "Historical sample size should be reviewed before drawing statistical conclusions."
        )

        if not matches:
            return HistoricalBenchmarkResultSchema(
                status="benchmark_unavailable",
                department=department,
                category=category,
                currency=currency.strip().upper(),
                sample_size=0,
                min_sample_size=self.min_sample_size,
                benchmark_estimated_value=None,
                source_record_ids=[],
                data_sources=[],
                is_synthetic=False,
                reliability_notice="No comparable historical estimated-value records found.",
                explanation=(
                    f"No historical estimated-value records matched currency={currency.strip().upper()}"
                    f"{f', category={category}' if category else ''}"
                    f"{f', department={department}' if department else ''}."
                ),
            )

        if len(matches) < self.min_sample_size:
            return HistoricalBenchmarkResultSchema(
                status="insufficient_data",
                department=department,
                category=category,
                currency=currency.strip().upper(),
                sample_size=len(matches),
                min_sample_size=self.min_sample_size,
                benchmark_estimated_value=None,
                source_record_ids=source_ids,
                data_sources=data_sources,
                is_synthetic=is_synthetic,
                reliability_notice=reliability_notice,
                explanation=(
                    f"Found only {len(matches)} comparable estimated-value record(s) "
                    f"({', '.join(source_ids)}), below configured minimum sample size ({self.min_sample_size})."
                ),
            )

        est_values = [item.estimated_value for item in matches]
        med_value = Decimal(str(median(est_values))).quantize(Decimal("0.01"))
        return HistoricalBenchmarkResultSchema(
            status="available",
            department=department,
            category=category,
            currency=currency.strip().upper(),
            sample_size=len(matches),
            min_sample_size=self.min_sample_size,
            benchmark_estimated_value=med_value,
            source_record_ids=source_ids,
            data_sources=data_sources,
            is_synthetic=is_synthetic,
            reliability_notice=reliability_notice,
            explanation=(
                f"Computed median estimated value ({currency.strip().upper()} {med_value:,.2f}) across "
                f"{len(matches)} historical record(s) ({', '.join(source_ids)}); awarded values were excluded."
            ),
        )

    def get_benchmark(
        self,
        *,
        department: str,
        currency: str,
        category: Optional[str] = None,
        exclude_tender_id: Optional[UUID | str] = None,
    ) -> Optional[PriceBenchmarkRecord]:
        """Implement PriceBenchmarkProvider protocol for TenderService / evaluate_price_baseline."""
        evaluated = self.evaluate_benchmark(
            department=department,
            category=category,
            currency=currency,
            exclude_tender_id=exclude_tender_id,
        )
        if evaluated.status != "available" or evaluated.benchmark_estimated_value is None:
            return None
        return PriceBenchmarkRecord(
            department=department,
            currency=evaluated.currency,
            benchmark_amount=evaluated.benchmark_estimated_value,
            sample_size=evaluated.sample_size,
            source_label="historical_csv_estimated_median",
            category=category,
            is_synthetic=evaluated.is_synthetic,
            data_source=", ".join(evaluated.data_sources) if evaluated.data_sources else "synthetic_demo",
            source_record_ids=tuple(evaluated.source_record_ids),
        )


def _compute_dataset_mtime_signature(raw_dir: Path) -> tuple[tuple[str, int], ...]:
    """Compute a lightweight mtime signature across raw CSV files to cache safely."""
    signature: list[tuple[str, int]] = []
    for fname in sorted(REQUIRED_DATASET_FILES):
        fpath = raw_dir / fname
        mtime = fpath.stat().st_mtime_ns if fpath.is_file() else -1
        signature.append((fname, mtime))
    return tuple(signature)


@lru_cache(maxsize=4)
def _load_cached_repository(
    resolved_dir: str,
    mtime_signature: tuple[tuple[str, int], ...],
) -> Optional[HistoricalTenderRepository]:
    """Load and cache HistoricalTenderRepository keyed by path and file mtimes."""
    try:
        bundle = load_historical_dataset(raw_dir=Path(resolved_dir))
        return HistoricalTenderRepository(bundle=bundle)
    except HistoricalDatasetError as exc:
        logger.warning("Historical CSV dataset unavailable at %s: %s", resolved_dir, exc.message)
        return None


def get_cached_historical_repository(
    raw_dir: Optional[Path] = None,
) -> Optional[HistoricalTenderRepository]:
    """Return a cached HistoricalTenderRepository without reloading CSVs per request."""
    resolved = resolve_raw_data_dir(raw_dir)
    signature = _compute_dataset_mtime_signature(resolved)
    return _load_cached_repository(str(resolved), signature)


def clear_historical_repository_cache() -> None:
    """Clear the cached historical repository (for tests or manual refresh)."""
    _load_cached_repository.cache_clear()
