# Owner: Chinmay | Module: Tender
from typing import Any, Callable, Optional, Sequence
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.tender.ai.clause_analyzer import analyze_restrictive_clauses
from app.modules.tender.ai.price_analyzer import (
    PriceBenchmarkProvider,
    PriceBenchmarkRecord,
    compute_benchmark_from_amounts,
    evaluate_price_baseline,
)
from app.modules.tender.ai.risk_aggregator import (
    RISK_DISCLAIMER,
    ScoringWeights,
    aggregate_tender_risk,
    classify_risk_score,
)
from app.modules.tender.ai.similarity import (
    HistoricalTenderRecord,
    evaluate_document_similarity,
)
from app.modules.tender.config import get_tender_settings
from app.modules.tender.document_parser import (
    extract_text_from_bytes,
    validate_tender_document,
)
from app.modules.tender.historical.historical_repository import (
    SIMILARITY_PROVENANCE_DISCLAIMER,
    HistoricalPriceBenchmarkProvider,
    HistoricalTenderRepository,
    get_cached_historical_repository,
)
from app.modules.tender.models import Tender, TenderAnalysis, TenderDocument
from app.modules.tender.repository import TenderRepository
from app.modules.tender.schemas import (
    TenderAnalysisResponse,
    TenderCreateRequest,
    TenderDocumentResponse,
    TenderResponse,
)
from app.shared.exceptions import BadRequestException, ConflictException, NotFoundException
from app.shared.schemas import PaginatedResponse
from app.shared.utils import (
    compute_sha256,
    ensure_storage_subdir,
    generate_uuid,
    safe_filename,
)


class DatabaseBenchmarkProvider:
    """Resolve department/currency price benchmarks from persisted historical tenders."""

    def __init__(self, repo: TenderRepository) -> None:
        self.repo = repo

    def get_benchmark(
        self,
        *,
        department: str,
        currency: str,
        category: Optional[str] = None,
        exclude_tender_id: Optional[UUID] = None,
    ) -> Optional[PriceBenchmarkRecord]:
        if exclude_tender_id is None:
            return None
        budgets = self.repo.list_department_budgets(
            department=department,
            currency=currency,
            exclude_tender_id=exclude_tender_id,
        )
        return compute_benchmark_from_amounts(
            budgets,
            department=department,
            currency=currency,
            category=category,
            source_label="historical_department_median",
            is_synthetic=False,
        )


_UNSET = object()


class TenderService:
    """Business logic for tender management, document parsing, and explainable risk scoring."""

    def __init__(
        self,
        db: Session,
        *,
        benchmark_provider: Optional[PriceBenchmarkProvider] = None,
        corpus_provider: Optional[Callable[[UUID], Sequence[HistoricalTenderRecord | dict[str, Any]]]] = None,
        historical_repo: Any = _UNSET,
        allow_synthetic: Optional[bool] = None,
        min_benchmark_sample_size: Optional[int] = None,
        scoring_weights: Optional[ScoringWeights] = None,
    ) -> None:
        tender_cfg = get_tender_settings()
        if min_benchmark_sample_size is not None and min_benchmark_sample_size < 1:
            raise BadRequestException("min_benchmark_sample_size must be at least 1")

        self.repo = TenderRepository(db)
        self.benchmark_provider = benchmark_provider or DatabaseBenchmarkProvider(self.repo)
        self.corpus_provider = corpus_provider
        self._historical_repo: Optional[HistoricalTenderRepository] = (
            get_cached_historical_repository() if historical_repo is _UNSET else historical_repo
        )
        self.server_allow_synthetic: bool = tender_cfg.allow_synthetic
        self.allow_synthetic: bool = bool(
            self.server_allow_synthetic and (True if allow_synthetic is None else allow_synthetic)
        )
        self.server_min_benchmark_sample_size: int = tender_cfg.min_benchmark_sample_size
        self.min_benchmark_sample_size: int = (
            max(self.server_min_benchmark_sample_size, min_benchmark_sample_size)
            if min_benchmark_sample_size is not None
            else self.server_min_benchmark_sample_size
        )
        self.scoring_weights = scoring_weights or ScoringWeights()

    def create_tender(self, payload: TenderCreateRequest) -> TenderResponse:
        """Create a new tender record ensuring unique reference_code."""
        if self.repo.get_by_reference(payload.reference_code):
            raise ConflictException(f"Tender reference '{payload.reference_code}' already exists")
        tender = Tender(**payload.model_dump())
        try:
            created = self.repo.create_tender(tender)
        except IntegrityError as exc:
            self.repo.db.rollback()
            raise ConflictException(f"Tender reference '{payload.reference_code}' already exists") from exc
        return TenderResponse.model_validate(created)

    def list_tenders(self, page: int, page_size: int) -> PaginatedResponse[TenderResponse]:
        """List tenders with pagination."""
        offset = (page - 1) * page_size
        items, total = self.repo.list_tenders(offset=offset, limit=page_size)
        return PaginatedResponse(
            items=[TenderResponse.model_validate(item) for item in items],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_tender(self, tender_id: UUID) -> TenderResponse:
        """Fetch a single tender by UUID."""
        tender = self.repo.get_by_id(tender_id)
        if not tender:
            raise NotFoundException(f"Tender {tender_id} not found")
        return TenderResponse.model_validate(tender)

    async def upload_document(self, tender_id: UUID, file: UploadFile) -> TenderDocumentResponse:
        """Validate, extract text from, and safely store an uploaded tender document."""
        tender = self.repo.get_by_id(tender_id)
        if not tender:
            raise NotFoundException(f"Tender {tender_id} not found")

        raw_filename = file.filename or ""
        content = await file.read()
        _, canonical_mime = validate_tender_document(raw_filename, content, file.content_type)
        extracted_text = extract_text_from_bytes(content, raw_filename)

        filename = safe_filename(raw_filename)
        checksum = compute_sha256(content)
        doc_id = generate_uuid()
        stored_filename = f"{doc_id.hex}_{filename}"
        target_dir = ensure_storage_subdir(settings.STORAGE_PATH, f"tenders/{tender_id}")
        target_path = target_dir / stored_filename
        target_path.write_bytes(content)

        doc = TenderDocument(
            id=doc_id,
            tender_id=tender_id,
            file_name=filename,
            file_path=str(target_path),
            mime_type=canonical_mime,
            file_size_bytes=len(content),
            extracted_text=extracted_text,
            checksum_sha256=checksum,
        )
        try:
            saved = self.repo.create_document(doc)
        except Exception:
            target_path.unlink(missing_ok=True)
            raise
        return TenderDocumentResponse.model_validate(saved)

    def _evaluate_similarity_with_provenance(
        self,
        *,
        tender: Tender,
        combined_text: str,
        category: Optional[str],
        use_synthetic: bool,
    ) -> dict[str, Any]:
        """Collect eligible historical records with synthetic-data safety and run TF-IDF similarity."""
        if self.corpus_provider is not None:
            raw_corpus = list(self.corpus_provider(tender.id))
        else:
            raw_corpus = list(self.repo.list_historical_tender_texts(exclude_tender_id=tender.id))
            if self._historical_repo is not None:
                raw_corpus.extend(
                    self._historical_repo.to_similarity_records(
                        category=category,
                        exclude_tender_id=tender.reference_code,
                    )
                )

        eligible: list[HistoricalTenderRecord | dict[str, Any]] = []
        synthetic_excluded_count = 0
        for item in raw_corpus:
            is_synth = (
                item.is_synthetic
                if isinstance(item, HistoricalTenderRecord)
                else bool(item.get("is_synthetic", False))
            )
            if is_synth and not use_synthetic:
                synthetic_excluded_count += 1
                continue
            eligible.append(item)

        similarity_result = evaluate_document_similarity(
            combined_text,
            eligible,
            exclude_tender_ids=[tender.id, tender.reference_code],
        )
        similarity_result["synthetic_excluded_count"] = synthetic_excluded_count
        similarity_result["category_filter"] = category
        similarity_result["matched_tender_ids"] = [
            flag["reference_tender_id"] for flag in similarity_result["flags"]
        ]
        similarity_result["data_sources"] = sorted(
            {
                (
                    rec.data_source or ("synthetic_demo" if rec.is_synthetic else "database_historical")
                    if isinstance(rec, HistoricalTenderRecord)
                    else str(rec.get("data_source") or ("synthetic_demo" if rec.get("is_synthetic") else "database_historical"))
                )
                for rec in eligible
            }
        )
        similarity_result["disclaimer"] = SIMILARITY_PROVENANCE_DISCLAIMER

        if similarity_result["corpus_size"] == 0 and synthetic_excluded_count > 0 and not use_synthetic:
            similarity_result["explanation"] = (
                f"Real historical reference data is unavailable for similarity comparison "
                f"({synthetic_excluded_count} synthetic demo record(s) excluded because allow_synthetic=False). "
                "Unavailable historical evidence must not be interpreted as low risk."
            )
        return similarity_result

    def _evaluate_price_with_provenance(
        self,
        *,
        tender: Tender,
        category: Optional[str],
        use_synthetic: bool,
        min_samples: int,
    ) -> dict[str, Any]:
        """Resolve real DB or eligible historical CSV price benchmarks without mixing currencies."""
        db_benchmark = self.benchmark_provider.get_benchmark(
            department=tender.department,
            currency=tender.currency,
            category=category,
            exclude_tender_id=tender.id,
        )
        if db_benchmark is not None:
            result = evaluate_price_baseline(
                tender.estimated_budget,
                department=tender.department,
                currency=tender.currency,
                benchmark=db_benchmark,
                category=category,
            )
            result["synthetic_excluded_count"] = 0
            return result

        if self._historical_repo is None:
            result = evaluate_price_baseline(
                tender.estimated_budget,
                department=tender.department,
                currency=tender.currency,
                benchmark=None,
                category=category,
            )
            result["synthetic_excluded_count"] = 0
            return result

        csv_provider = HistoricalPriceBenchmarkProvider(
            self._historical_repo,
            min_sample_size=min_samples,
        )
        evaluated = csv_provider.evaluate_benchmark(
            department=tender.department,
            category=category,
            currency=tender.currency,
            exclude_tender_id=tender.reference_code,
        )

        if evaluated.is_synthetic and not use_synthetic:
            result = evaluate_price_baseline(
                tender.estimated_budget,
                department=tender.department,
                currency=tender.currency,
                benchmark=None,
                category=category,
            )
            result["synthetic_excluded_count"] = evaluated.sample_size
            result["explanation"] = (
                f"Real historical price benchmark is unavailable for department '{tender.department}'"
                f"{f' (category: {category})' if category else ''} in {tender.currency} "
                f"({evaluated.sample_size} synthetic demo record(s) excluded because allow_synthetic=False). "
                "Unavailable price evidence must not be interpreted as zero risk."
            )
            return result

        if evaluated.status == "insufficient_data":
            return {
                "status": "insufficient_data",
                "deviation_pct": None,
                "risk_points": None,
                "finding": None,
                "synthetic_excluded_count": 0,
                "data_used": {
                    "department": tender.department,
                    "category": category,
                    "currency": evaluated.currency,
                    "sample_size": evaluated.sample_size,
                    "min_sample_size": evaluated.min_sample_size,
                    "benchmark_amount": None,
                    "source_type": "synthetic_fixture" if evaluated.is_synthetic else "historical_csv",
                    "data_source": ", ".join(evaluated.data_sources),
                    "source_record_ids": evaluated.source_record_ids,
                    "is_synthetic": evaluated.is_synthetic,
                    "reliability_notice": evaluated.reliability_notice,
                },
                "explanation": evaluated.explanation,
            }

        if evaluated.status == "available" and evaluated.benchmark_estimated_value is not None:
            bench_record = PriceBenchmarkRecord(
                department=tender.department,
                currency=evaluated.currency,
                benchmark_amount=evaluated.benchmark_estimated_value,
                sample_size=evaluated.sample_size,
                source_label="historical_csv_estimated_median",
                category=category,
                is_synthetic=evaluated.is_synthetic,
                data_source=", ".join(evaluated.data_sources) if evaluated.data_sources else "synthetic_demo",
                source_record_ids=tuple(evaluated.source_record_ids),
            )
            result = evaluate_price_baseline(
                tender.estimated_budget,
                department=tender.department,
                currency=tender.currency,
                benchmark=bench_record,
                category=category,
            )
            result["synthetic_excluded_count"] = 0
            result["data_used"]["min_sample_size"] = evaluated.min_sample_size
            result["data_used"]["reliability_notice"] = evaluated.reliability_notice
            return result

        result = evaluate_price_baseline(
            tender.estimated_budget,
            department=tender.department,
            currency=tender.currency,
            benchmark=None,
            category=category,
        )
        result["synthetic_excluded_count"] = 0
        return result

    def _build_report_snapshot(
        self,
        *,
        tender: Tender,
        category: Optional[str],
        use_synthetic: bool,
        requested_allow_synthetic: Optional[bool],
        min_samples: int,
        requested_min_samples: Optional[int],
        aggregated: dict[str, Any],
        price_result: dict[str, Any],
        similarity_result: dict[str, Any],
    ) -> dict[str, Any]:
        """Build the immutable point-in-time snapshot stored with TenderAnalysis."""
        price_data_used = price_result.get("data_used", {})
        price_sources = (
            [str(price_data_used["data_source"])]
            if price_data_used.get("data_source")
            else ([] if price_result["status"] in {"benchmark_unavailable", "insufficient_data"} else ["database_historical"])
        )
        return {
            "risk_classification": aggregated["risk_classification"],
            "analysis_status": aggregated["analysis_status"],
            "evaluated_components": aggregated["evaluated_components"],
            "unavailable_components": aggregated["unavailable_components"],
            "unavailable_reasons": aggregated["unavailable_reasons"],
            "analysis_coverage": aggregated["analysis_coverage"],
            "allow_synthetic": use_synthetic,
            "synthetic_data_used": aggregated["synthetic_data_used"],
            "tender_context": {
                "reference_code": tender.reference_code,
                "department": tender.department,
                "category": category,
                "currency": tender.currency,
                "estimated_budget": str(tender.estimated_budget),
            },
            "provenance": {
                "allow_synthetic": use_synthetic,
                "requested_allow_synthetic": requested_allow_synthetic,
                "server_allow_synthetic": self.server_allow_synthetic,
                "synthetic_override_blocked": bool(
                    not self.server_allow_synthetic and requested_allow_synthetic is True
                ),
                "min_benchmark_sample_size": min_samples,
                "requested_min_benchmark_sample_size": requested_min_samples,
                "server_min_benchmark_sample_size": self.server_min_benchmark_sample_size,
                "sample_size_override_clamped": bool(
                    requested_min_samples is not None and requested_min_samples < self.min_benchmark_sample_size
                ),
                "synthetic_data_used": aggregated["synthetic_data_used"],
                "similarity_data_sources": similarity_result.get("data_sources", []),
                "price_data_sources": price_sources,
                "synthetic_similarity_excluded_count": similarity_result.get("synthetic_excluded_count", 0),
                "synthetic_price_excluded_count": price_result.get("synthetic_excluded_count", 0),
            },
            "findings": aggregated["findings"],
            "recommendations": aggregated["recommendations"],
            "price_analysis": {
                "status": price_result["status"],
                "deviation_pct": price_result["deviation_pct"],
                "data_used": price_data_used,
                "explanation": price_result["explanation"],
            },
            "similarity_analysis": {
                "status": similarity_result["status"],
                "corpus_status": similarity_result["corpus_status"],
                "corpus_size": similarity_result["corpus_size"],
                "real_records_count": similarity_result["real_records_count"],
                "synthetic_records_count": similarity_result["synthetic_records_count"],
                "synthetic_excluded_count": similarity_result.get("synthetic_excluded_count", 0),
                "category_filter": similarity_result.get("category_filter"),
                "matched_tender_ids": similarity_result.get("matched_tender_ids", []),
                "data_sources": similarity_result.get("data_sources", []),
                "max_similarity_score": similarity_result["max_similarity_score"],
                "explanation": similarity_result["explanation"],
                "disclaimer": similarity_result.get("disclaimer", SIMILARITY_PROVENANCE_DISCLAIMER),
            },
            "scoring_weights": aggregated["scoring_weights"],
            "disclaimer": aggregated["disclaimer"],
        }

    def _response_from_persisted(self, saved: TenderAnalysis) -> TenderAnalysisResponse:
        """Construct TenderAnalysisResponse exclusively from persisted TenderAnalysis fields."""
        snap = saved.report_snapshot or {}
        return TenderAnalysisResponse(
            id=saved.id,
            tender_id=saved.tender_id,
            risk_score=saved.risk_score,
            risk_classification=snap.get("risk_classification", classify_risk_score(saved.risk_score)),
            analysis_status=snap.get("analysis_status", "partial"),
            evaluated_components=snap.get("evaluated_components", []),
            unavailable_components=snap.get("unavailable_components", []),
            unavailable_reasons=snap.get("unavailable_reasons", {}),
            analysis_coverage=snap.get("analysis_coverage", 0.0),
            allow_synthetic=bool(snap.get("allow_synthetic", False)),
            synthetic_data_used=bool(snap.get("synthetic_data_used", False)),
            tender_context=snap.get("tender_context", {}),
            provenance=snap.get("provenance", {}),
            restrictive_clauses=saved.restrictive_clauses,
            similarity_flags=saved.similarity_flags,
            price_deviation_pct=saved.price_deviation_pct,
            summary=saved.summary,
            findings=snap.get("findings", []),
            recommendations=snap.get("recommendations", []),
            price_analysis=snap.get("price_analysis", {}),
            similarity_analysis=snap.get("similarity_analysis", {}),
            scoring_weights=snap.get("scoring_weights", {}),
            disclaimer=snap.get("disclaimer", RISK_DISCLAIMER),
            analyzed_at=saved.analyzed_at,
        )

    def analyze_tender(
        self,
        tender_id: UUID,
        *,
        category: Optional[str] = None,
        allow_synthetic: Optional[bool] = None,
        min_benchmark_sample_size: Optional[int] = None,
    ) -> TenderAnalysisResponse:
        """Run clause, similarity, and benchmark price analysis and persist an immutable snapshot."""
        tender = self.repo.get_by_id(tender_id)
        if not tender:
            raise NotFoundException(f"Tender {tender_id} not found")

        if min_benchmark_sample_size is not None and min_benchmark_sample_size < 1:
            raise BadRequestException("min_benchmark_sample_size must be at least 1")

        # Server-side TENDER_ALLOW_SYNTHETIC is the master permission; requests cannot elevate False -> True.
        use_synthetic = bool(
            self.allow_synthetic and (True if allow_synthetic is None else allow_synthetic)
        )
        # Requests may enforce a stricter sample-size minimum, never lower the server minimum.
        min_samples = (
            max(self.min_benchmark_sample_size, min_benchmark_sample_size)
            if min_benchmark_sample_size is not None
            else self.min_benchmark_sample_size
        )

        docs = self.repo.list_documents(tender_id)
        combined_text = "\n".join(doc.extracted_text or "" for doc in docs).strip()
        if not combined_text and tender.description:
            combined_text = tender.description.strip()
        has_document_text = bool(combined_text)

        clauses = analyze_restrictive_clauses(
            combined_text,
            estimated_budget=tender.estimated_budget,
        )
        similarity_result = self._evaluate_similarity_with_provenance(
            tender=tender,
            combined_text=combined_text,
            category=category,
            use_synthetic=use_synthetic,
        )
        price_result = self._evaluate_price_with_provenance(
            tender=tender,
            category=category,
            use_synthetic=use_synthetic,
            min_samples=min_samples,
        )
        aggregated = aggregate_tender_risk(
            clauses=clauses,
            similarity_result=similarity_result,
            price_result=price_result,
            has_document_text=has_document_text,
            weights=self.scoring_weights,
        )
        snapshot = self._build_report_snapshot(
            tender=tender,
            category=category,
            use_synthetic=use_synthetic,
            requested_allow_synthetic=allow_synthetic,
            min_samples=min_samples,
            requested_min_samples=min_benchmark_sample_size,
            aggregated=aggregated,
            price_result=price_result,
            similarity_result=similarity_result,
        )

        analysis = TenderAnalysis(
            tender_id=tender_id,
            risk_score=aggregated["risk_score"],
            restrictive_clauses=clauses,
            similarity_flags=similarity_result["flags"],
            price_deviation_pct=price_result["deviation_pct"],
            summary=aggregated["summary"],
            report_snapshot=snapshot,
        )
        saved = self.repo.create_analysis(analysis)
        return self._response_from_persisted(saved)

    def get_analysis(self, tender_id: UUID) -> TenderAnalysisResponse:
        """Return latest persisted AI analysis snapshot without re-querying changed DB records."""
        if not self.repo.get_by_id(tender_id):
            raise NotFoundException(f"Tender {tender_id} not found")
        analysis = self.repo.get_latest_analysis(tender_id)
        if not analysis:
            raise NotFoundException(f"No analysis found for tender {tender_id}")
        return self._response_from_persisted(analysis)
