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
from app.modules.tender.document_parser import (
    extract_text_from_bytes,
    validate_tender_document,
)
from app.modules.tender.models import Tender, TenderAnalysis, TenderDocument
from app.modules.tender.repository import TenderRepository
from app.modules.tender.schemas import (
    TenderAnalysisResponse,
    TenderCreateRequest,
    TenderDocumentResponse,
    TenderResponse,
)
from app.shared.exceptions import ConflictException, NotFoundException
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


class TenderService:
    """Business logic for tender management, document parsing, and explainable risk scoring."""

    def __init__(
        self,
        db: Session,
        *,
        benchmark_provider: Optional[PriceBenchmarkProvider] = None,
        corpus_provider: Optional[Callable[[UUID], Sequence[HistoricalTenderRecord | dict[str, Any]]]] = None,
        scoring_weights: Optional[ScoringWeights] = None,
    ) -> None:
        self.repo = TenderRepository(db)
        self.benchmark_provider = benchmark_provider or DatabaseBenchmarkProvider(self.repo)
        self.corpus_provider = corpus_provider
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

    def _load_corpus(self, tender_id: UUID) -> Sequence[HistoricalTenderRecord | dict[str, Any]]:
        """Load historical tender documents for similarity screening."""
        if self.corpus_provider is not None:
            return self.corpus_provider(tender_id)
        return self.repo.list_historical_tender_texts(exclude_tender_id=tender_id)

    def _build_analysis_response(
        self,
        saved: TenderAnalysis,
        *,
        aggregated: dict[str, Any],
        price_result: dict[str, Any],
        similarity_result: dict[str, Any],
    ) -> TenderAnalysisResponse:
        """Assemble the full explainable TenderAnalysisResponse from persisted and derived fields."""
        return TenderAnalysisResponse(
            id=saved.id,
            tender_id=saved.tender_id,
            risk_score=saved.risk_score,
            risk_classification=classify_risk_score(saved.risk_score),
            restrictive_clauses=saved.restrictive_clauses,
            similarity_flags=saved.similarity_flags,
            price_deviation_pct=saved.price_deviation_pct,
            summary=saved.summary,
            findings=aggregated["findings"],
            recommendations=aggregated["recommendations"],
            price_analysis={
                "status": price_result["status"],
                "deviation_pct": saved.price_deviation_pct,
                "data_used": price_result["data_used"],
                "explanation": price_result["explanation"],
            },
            similarity_analysis={
                "corpus_status": similarity_result["corpus_status"],
                "corpus_size": similarity_result["corpus_size"],
                "real_records_count": similarity_result["real_records_count"],
                "synthetic_records_count": similarity_result["synthetic_records_count"],
                "explanation": similarity_result["explanation"],
            },
            scoring_weights=aggregated["scoring_weights"],
            disclaimer=RISK_DISCLAIMER,
            analyzed_at=saved.analyzed_at,
        )

    def analyze_tender(self, tender_id: UUID) -> TenderAnalysisResponse:
        """Run clause, similarity, and benchmark price analysis and persist the risk report."""
        tender = self.repo.get_by_id(tender_id)
        if not tender:
            raise NotFoundException(f"Tender {tender_id} not found")

        docs = self.repo.list_documents(tender_id)
        combined_text = "\n".join(doc.extracted_text or "" for doc in docs).strip()
        if not combined_text and tender.description:
            combined_text = tender.description.strip()
        has_document_text = bool(combined_text)

        clauses = analyze_restrictive_clauses(
            combined_text,
            estimated_budget=tender.estimated_budget,
        )
        corpus = self._load_corpus(tender_id)
        similarity_result = evaluate_document_similarity(
            combined_text,
            corpus,
            exclude_tender_id=tender_id,
        )
        benchmark = self.benchmark_provider.get_benchmark(
            department=tender.department,
            currency=tender.currency,
            exclude_tender_id=tender_id,
        )
        price_result = evaluate_price_baseline(
            tender.estimated_budget,
            department=tender.department,
            currency=tender.currency,
            benchmark=benchmark,
        )
        aggregated = aggregate_tender_risk(
            clauses=clauses,
            similarity_result=similarity_result,
            price_result=price_result,
            has_document_text=has_document_text,
            weights=self.scoring_weights,
        )

        analysis = TenderAnalysis(
            tender_id=tender_id,
            risk_score=aggregated["risk_score"],
            restrictive_clauses=clauses,
            similarity_flags=similarity_result["flags"],
            price_deviation_pct=price_result["deviation_pct"],
            summary=aggregated["summary"],
        )
        saved = self.repo.create_analysis(analysis)
        return self._build_analysis_response(
            saved,
            aggregated=aggregated,
            price_result=price_result,
            similarity_result=similarity_result,
        )

    def get_analysis(self, tender_id: UUID) -> TenderAnalysisResponse:
        """Return latest persisted AI analysis enriched with structured explainability metadata."""
        tender = self.repo.get_by_id(tender_id)
        if not tender:
            raise NotFoundException(f"Tender {tender_id} not found")
        analysis = self.repo.get_latest_analysis(tender_id)
        if not analysis:
            raise NotFoundException(f"No analysis found for tender {tender_id}")

        docs = self.repo.list_documents(tender_id)
        has_document_text = bool(
            "\n".join(doc.extracted_text or "" for doc in docs).strip() or (tender.description or "").strip()
        )
        corpus = self._load_corpus(tender_id)
        real_count = sum(
            1
            for item in corpus
            if not (item.is_synthetic if isinstance(item, HistoricalTenderRecord) else bool(item.get("is_synthetic", False)))
        )
        synthetic_count = len(corpus) - real_count
        similarity_result = {
            "corpus_status": (
                "empty"
                if not corpus
                else ("synthetic_only" if synthetic_count > 0 and real_count == 0 else "historical_available")
            ),
            "corpus_size": len(corpus),
            "real_records_count": real_count,
            "synthetic_records_count": synthetic_count,
            "flags": analysis.similarity_flags,
            "explanation": (
                f"Persisted similarity assessment against {len(corpus)} corpus record(s); "
                f"{len(analysis.similarity_flags)} flag(s) recorded."
                if corpus
                else "No historical tender documents are available in the corpus for comparison."
            ),
        }

        benchmark = self.benchmark_provider.get_benchmark(
            department=tender.department,
            currency=tender.currency,
            exclude_tender_id=tender_id,
        )
        price_result = evaluate_price_baseline(
            tender.estimated_budget,
            department=tender.department,
            currency=tender.currency,
            benchmark=benchmark,
        )
        if price_result["status"] == "benchmark_unavailable" and analysis.price_deviation_pct != 0.0:
            price_result["deviation_pct"] = analysis.price_deviation_pct
            price_result["explanation"] = (
                f"Persisted budget deviation of {analysis.price_deviation_pct:+.2f}% recorded at analysis time."
            )
            if abs(analysis.price_deviation_pct) > 20.0:
                direction = "above" if analysis.price_deviation_pct > 0 else "below"
                price_result["status"] = "anomalous_high" if analysis.price_deviation_pct > 0 else "anomalous_low"
                price_result["finding"] = {
                    "code": "estimated_budget_above_benchmark" if analysis.price_deviation_pct > 0 else "estimated_budget_below_benchmark",
                    "category": "price_baseline_deviation",
                    "component": "price_analyzer",
                    "severity": "high" if abs(analysis.price_deviation_pct) > 40.0 else "medium",
                    "finding_status": "potential_concern",
                    "evidence_text": f"Recorded deviation: {analysis.price_deviation_pct:+.2f}%",
                    "reason": f"Estimated budget was {abs(analysis.price_deviation_pct):.1f}% {direction} benchmark",
                    "explanation": price_result["explanation"],
                    "recommendation": "Verify cost estimates against department price benchmarks.",
                }

        aggregated = aggregate_tender_risk(
            clauses=analysis.restrictive_clauses,
            similarity_result=similarity_result,
            price_result=price_result,
            has_document_text=has_document_text,
            weights=self.scoring_weights,
        )
        return self._build_analysis_response(
            analysis,
            aggregated=aggregated,
            price_result=price_result,
            similarity_result=similarity_result,
        )
