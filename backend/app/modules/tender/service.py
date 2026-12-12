# Owner: Chinmay | Module: Tender
import difflib
from typing import Any, Callable, Optional, Sequence
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.models import User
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
from app.modules.tender.models import (
    Tender,
    TenderAnalysis,
    TenderApprovalHistory,
    TenderDocument,
    TenderFindingReview,
    TenderRevisionComparison,
)
from app.modules.tender.repository import TenderRepository
from app.modules.tender.schemas import (
    AwarenessNoticeItem,
    ExtractedBidderItem,
    FilteredFakeCompanyItem,
    LiveBiddingStateResponse,
    SharedIPClusterItem,
    TenderAnalysisResponse,
    TenderApprovalHistoryResponse,
    TenderCreateRequest,
    TenderDocumentResponse,
    TenderFindingDecisionRequest,
    TenderFindingReviewResponse,
    TenderPublicationReviewResponse,
    TenderResponse,
    TenderRevisionComparisonResponse,
    TenderStatusUpdateRequest,
    TenderWorkflowIngestResponse,
)
from app.modules.tender.live_bidding import (
    build_initial_live_state,
    finalize_bidding_report,
    simulate_or_record_live_bid,
)
from app.modules.tender.workflow_ingestor import run_single_file_prebid_analysis
from app.shared.audit import record_audit_event
from app.shared.enums import TenderPublicationStatus
from app.shared.exceptions import (
    BadRequestException,
    ConflictException,
    ForbiddenException,
    NotFoundException,
)
from app.shared.schemas import PaginatedResponse
from app.shared.utils import (
    compute_sha256,
    ensure_storage_subdir,
    generate_uuid,
    safe_filename,
    utc_now,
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

    def create_tender(
        self,
        payload: TenderCreateRequest,
        *,
        created_by: Optional[UUID] = None,
    ) -> TenderResponse:
        """Create a new tender record ensuring unique reference_code."""
        if self.repo.get_by_reference(payload.reference_code):
            raise ConflictException(f"Tender reference '{payload.reference_code}' already exists")
        tender_data = payload.model_dump()
        if created_by is not None:
            tender_data["created_by"] = created_by
        tender = Tender(**tender_data)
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

    async def upload_document(
        self,
        tender_id: UUID,
        file: UploadFile,
        *,
        actor_id: Optional[UUID] = None,
    ) -> TenderDocumentResponse:
        """Validate, extract text from, and safely store an uploaded tender document (or revision)."""
        tender = self.repo.get_by_id(tender_id)
        if not tender:
            raise NotFoundException(f"Tender {tender_id} not found")

        latest_analysis = self.repo.get_latest_analysis(tender_id)
        if latest_analysis and isinstance(latest_analysis.report_snapshot, dict):
            prebid = latest_analysis.report_snapshot.get("prebid_workflow") or {}
            start_raw = prebid.get("bidding_start_at")
            if start_raw:
                from datetime import datetime, timezone
                try:
                    start_dt = datetime.fromisoformat(str(start_raw).replace("Z", "+00:00"))
                    if start_dt.tzinfo is None:
                        start_dt = start_dt.replace(tzinfo=timezone.utc)
                    if datetime.now(timezone.utc) >= start_dt:
                        raise ForbiddenException(
                            "Bidding start time has been reached; tender document uploads are frozen."
                        )
                except ValueError:
                    pass

        existing_docs = self.repo.list_documents(tender_id)
        prev_doc = existing_docs[-1] if existing_docs else None
        prev_analysis = self.repo.get_latest_analysis(tender_id) if prev_doc is not None else None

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
            version_number=len(existing_docs) + 1,
        )
        try:
            saved = self.repo.create_document(doc)
        except Exception:
            target_path.unlink(missing_ok=True)
            raise

        # If this is a revised document upload, update status, re-run analysis, and persist diff
        if prev_doc is not None:
            prev_status = getattr(tender.publication_status, "value", str(tender.publication_status))
            if tender.publication_status in (
                TenderPublicationStatus.REVISION_REQUESTED,
                TenderPublicationStatus.UNDER_REVIEW,
                TenderPublicationStatus.RESUBMITTED,
            ):
                tender.publication_status = TenderPublicationStatus.RESUBMITTED
                self.repo.add_approval_history(
                    TenderApprovalHistory(
                        tender_id=tender_id,
                        actor_id=actor_id,
                        from_status=prev_status,
                        to_status=TenderPublicationStatus.RESUBMITTED.value,
                        action="DOCUMENT_RESUBMITTED",
                        reason=f"Revised document v{saved.version_number} ({saved.file_name}) uploaded.",
                    )
                )

            new_analysis = self.analyze_tender(tender_id, actor_id=actor_id)
            self._record_revision_comparison(
                tender_id=tender_id,
                prev_doc=prev_doc,
                new_doc=saved,
                prev_analysis=prev_analysis,
                new_analysis=new_analysis,
            )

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
        actor_id: Optional[UUID] = None,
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
        combined_text = (docs[-1].extracted_text or "").strip() if docs else ""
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

        # Persist finding-level review records for officer workflow
        finding_rows: list[TenderFindingReview] = []
        for idx, item in enumerate(aggregated.get("findings", [])):
            code = str(item.get("code") or item.get("component") or "finding")
            finding_key = f"{item.get('component', 'tender')}:{code}:{idx}"
            finding_rows.append(
                TenderFindingReview(
                    tender_id=tender_id,
                    analysis_id=saved.id,
                    finding_key=finding_key,
                    category=str(item.get("component") or "clause_analyzer"),
                    severity=str(item.get("severity") or "medium"),
                    evidence=str(item.get("evidence") or ""),
                    explanation=str(item.get("explanation") or ""),
                    recommendation=str(item.get("recommendation") or ""),
                    review_status="pending",
                )
            )
        self.repo.create_finding_reviews(finding_rows)

        # Move draft / analysis_pending / resubmitted tenders into under_review (never auto-publish)
        if tender.publication_status in (
            TenderPublicationStatus.DRAFT,
            TenderPublicationStatus.ANALYSIS_PENDING,
            TenderPublicationStatus.RESUBMITTED,
        ):
            prev_status = getattr(tender.publication_status, "value", str(tender.publication_status))
            tender.publication_status = TenderPublicationStatus.UNDER_REVIEW
            self.repo.add_approval_history(
                TenderApprovalHistory(
                    tender_id=tender_id,
                    actor_id=actor_id,
                    from_status=prev_status,
                    to_status=TenderPublicationStatus.UNDER_REVIEW.value,
                    action="ANALYSIS_COMPLETED",
                    reason="Tender Intelligence analysis completed and queued for officer review.",
                )
            )

        return self._response_from_persisted(saved)

    def _record_revision_comparison(
        self,
        *,
        tender_id: UUID,
        prev_doc: TenderDocument,
        new_doc: TenderDocument,
        prev_analysis: Optional[TenderAnalysis],
        new_analysis: TenderAnalysisResponse,
    ) -> TenderRevisionComparison:
        prev_lines = [line.strip() for line in (prev_doc.extracted_text or "").splitlines() if line.strip()]
        new_lines = [line.strip() for line in (new_doc.extracted_text or "").splitlines() if line.strip()]
        added_lines: list[str] = []
        removed_lines: list[str] = []
        for diff_line in difflib.ndiff(prev_lines, new_lines):
            if diff_line.startswith("+ "):
                added_lines.append(diff_line[2:])
            elif diff_line.startswith("- "):
                removed_lines.append(diff_line[2:])

        modified_clauses = [
            f"Removed: '{r}' -> Added: '{a}'" for r, a in zip(removed_lines, added_lines)
        ][:20]

        def _extract_codes(clauses: list[dict[str, Any]]) -> set[str]:
            return {
                str(c.get("code") or c.get("matched_phrase") or c.get("title") or "flag")
                for c in clauses
            }

        prev_codes = _extract_codes(prev_analysis.restrictive_clauses if prev_analysis else [])
        new_codes = _extract_codes(new_analysis.restrictive_clauses)
        # Never mark a finding resolved merely because text changed; only when re-analysis no longer flags it.
        remaining_flags = sorted(prev_codes & new_codes)
        resolved_flags = sorted(prev_codes - new_codes)
        new_flags = sorted(new_codes - prev_codes)

        return self.repo.create_revision_comparison(
            TenderRevisionComparison(
                tender_id=tender_id,
                previous_document_id=prev_doc.id,
                new_document_id=new_doc.id,
                added_lines=added_lines[:50],
                removed_lines=removed_lines[:50],
                modified_clauses=modified_clauses,
                remaining_flags=remaining_flags,
                resolved_flags=resolved_flags,
                new_flags=new_flags,
            )
        )

    def get_publication_review(self, tender_id: UUID) -> TenderPublicationReviewResponse:
        """Return the complete publication-readiness report, findings, diffs, and history."""
        tender = self.repo.get_by_id(tender_id)
        if not tender:
            raise NotFoundException(f"Tender {tender_id} not found")
        latest = self.repo.get_latest_analysis(tender_id)
        return TenderPublicationReviewResponse(
            tender=TenderResponse.model_validate(tender),
            latest_analysis=self._response_from_persisted(latest) if latest else None,
            documents=[TenderDocumentResponse.model_validate(d) for d in self.repo.list_documents(tender_id)],
            finding_reviews=[
                TenderFindingReviewResponse.model_validate(f)
                for f in self.repo.list_finding_reviews(tender_id)
            ],
            revision_comparisons=[
                TenderRevisionComparisonResponse.model_validate(c)
                for c in self.repo.list_revision_comparisons(tender_id)
            ],
            approval_history=[
                TenderApprovalHistoryResponse.model_validate(h)
                for h in self.repo.list_approval_history(tender_id)
            ],
        )

    def record_finding_decision(
        self,
        tender_id: UUID,
        finding_id: UUID,
        payload: TenderFindingDecisionRequest,
        *,
        actor_id: Optional[UUID] = None,
    ) -> TenderFindingReviewResponse:
        """Persist an officer's review decision on an individual finding."""
        tender = self.repo.get_by_id(tender_id)
        if not tender:
            raise NotFoundException(f"Tender {tender_id} not found")
        review = self.repo.get_finding_review(tender_id, finding_id)
        if not review:
            raise NotFoundException(f"Finding {finding_id} not found for tender {tender_id}")

        comment = (payload.comment or "").strip()
        if payload.decision in ("dismissed", "revision_requested") and len(comment) < 3:
            raise BadRequestException(
                f"A documented reason is mandatory when marking a finding '{payload.decision}'."
            )
        if payload.decision == "assigned":
            if payload.assigned_to is None:
                raise BadRequestException("assigned_to user UUID is required when assigning a finding.")
            if self.repo.db.get(User, payload.assigned_to) is None:
                raise NotFoundException(f"Assigned user {payload.assigned_to} not found")
            review.assigned_to = payload.assigned_to

        review.review_status = payload.decision
        if comment:
            review.officer_comment = comment
        review.reviewed_by = actor_id
        review.reviewed_at = utc_now()
        saved = self.repo.save_finding_review(review)

        self.repo.add_approval_history(
            TenderApprovalHistory(
                tender_id=tender_id,
                actor_id=actor_id,
                from_status=getattr(tender.publication_status, "value", str(tender.publication_status)),
                to_status=getattr(tender.publication_status, "value", str(tender.publication_status)),
                action=f"FINDING_{payload.decision.upper()}",
                reason=comment or f"Finding {review.finding_key} marked {payload.decision}.",
            )
        )
        record_audit_event(
            self.repo.db,
            action=f"TENDER_FINDING_{payload.decision.upper()}",
            entity_type="tender_finding",
            entity_id=saved.id,
            actor_id=actor_id,
            department=tender.department,
            previous_state="pending",
            new_state=saved.review_status,
            reason=comment or f"Finding {review.finding_key}",
        )
        return TenderFindingReviewResponse.model_validate(saved)

    def update_publication_status(
        self,
        tender_id: UUID,
        payload: TenderStatusUpdateRequest,
        *,
        actor_id: Optional[UUID] = None,
    ) -> TenderResponse:
        """Record an authorized officer's publication status transition with separation of duties."""
        tender = self.repo.get_by_id(tender_id)
        if not tender:
            raise NotFoundException(f"Tender {tender_id} not found")

        if (
            actor_id is not None
            and payload.publication_status
            in (TenderPublicationStatus.APPROVED_FOR_PUBLICATION, TenderPublicationStatus.PUBLISHED)
            and tender.created_by is not None
            and tender.created_by == actor_id
        ):
            raise ForbiddenException(
                "Separation of duties: the tender creator cannot approve their own tender for publication."
            )

        prev_status = getattr(tender.publication_status, "value", str(tender.publication_status))
        tender.publication_status = payload.publication_status
        self.repo.db.add(tender)
        self.repo.db.commit()
        self.repo.db.refresh(tender)

        self.repo.add_approval_history(
            TenderApprovalHistory(
                tender_id=tender_id,
                actor_id=actor_id,
                from_status=prev_status,
                to_status=payload.publication_status.value,
                action="PUBLICATION_DECISION",
                reason=payload.reason.strip(),
            )
        )
        record_audit_event(
            self.repo.db,
            action="TENDER_PUBLICATION_DECISION",
            entity_type="tender",
            entity_id=tender_id,
            actor_id=actor_id,
            department=tender.department,
            previous_state=prev_status,
            new_state=payload.publication_status.value,
            reason=payload.reason.strip(),
        )
        return TenderResponse.model_validate(tender)

    def get_analysis(self, tender_id: UUID) -> TenderAnalysisResponse:
        """Return latest persisted AI analysis snapshot without re-querying changed DB records."""
        if not self.repo.get_by_id(tender_id):
            raise NotFoundException(f"Tender {tender_id} not found")
        analysis = self.repo.get_latest_analysis(tender_id)
        if not analysis:
            raise NotFoundException(f"No analysis found for tender {tender_id}")
        return self._response_from_persisted(analysis)

    async def ingest_workflow(
        self,
        tender_file: UploadFile,
        *,
        reference_code: Optional[str] = None,
        title: Optional[str] = None,
        department: Optional[str] = None,
        estimated_value: Optional[Any] = None,
        description: Optional[str] = None,
        bidding_start_at: Optional[str] = None,
        bidding_duration_minutes: Optional[int] = None,
    ) -> TenderWorkflowIngestResponse:
        """Ingest 1 PDF/DOCX/CSV with tender + bidder + IP details, run pre-bid filtration & awareness, and schedule live bidding."""
        from datetime import datetime, timezone
        from decimal import Decimal
        from sqlalchemy.orm.attributes import flag_modified

        tender_filename = tender_file.filename or "tender_upload.pdf"
        tender_bytes = await tender_file.read()
        if not tender_bytes:
            raise BadRequestException("Uploaded tender file is empty")

        override_budget = None
        if estimated_value is not None and str(estimated_value).strip():
            try:
                override_budget = Decimal(str(estimated_value).strip())
            except Exception:
                override_budget = None

        import anyio

        extracted = await anyio.to_thread.run_sync(
            lambda: run_single_file_prebid_analysis(
                tender_filename=tender_filename,
                tender_bytes=tender_bytes,
                override_ref=reference_code,
                override_title=title,
                override_dept=department,
                override_budget=override_budget,
                override_desc=description,
                override_start_at=bidding_start_at,
                override_duration_minutes=bidding_duration_minutes,
            )
        )

        existing_ref = self.repo.get_by_reference(extracted.reference_code)
        final_ref = (
            f"{extracted.reference_code}-{str(generate_uuid())[:6].upper()}"
            if existing_ref
            else extracted.reference_code
        )

        tender_resp = self.create_tender(
            TenderCreateRequest(
                reference_code=final_ref,
                title=extracted.title,
                department=extracted.department,
                estimated_budget=extracted.estimated_value,
                description=extracted.description,
            )
        )

        storage_dir = ensure_storage_subdir("tenders", str(tender_resp.id))
        doc_uuid = generate_uuid()
        stored_name = f"{doc_uuid}_{safe_filename(tender_filename)}"
        stored_path = storage_dir / stored_name
        stored_path.write_bytes(tender_bytes)
        self.repo.create_document(
            TenderDocument(
                id=doc_uuid,
                tender_id=tender_resp.id,
                file_name=tender_filename,
                file_path=str(stored_path),
                file_size_bytes=len(tender_bytes),
                mime_type=tender_file.content_type or "application/octet-stream",
                extracted_text=extracted.tender_text or extracted.description,
                checksum_sha256=compute_sha256(tender_bytes),
            )
        )

        analysis_resp = self.analyze_tender(tender_resp.id)

        prebid_payload = {
            "legitimacy_engine": extracted.legitimacy_engine,
            "bidding_start_at": extracted.bidding_start_at.isoformat(),
            "bidding_duration_minutes": extracted.bidding_duration_minutes,
            "extracted_bidders": [b.__dict__ for b in extracted.bidders],
            "eligible_bidders": [b.__dict__ for b in extracted.eligible_bidders],
            "shared_ip_clusters": [c.__dict__ for c in extracted.shared_ip_clusters],
            "filtered_fake_companies": [f.__dict__ for f in extracted.filtered_fake_companies],
            "awareness_notices": [n.__dict__ for n in extracted.awareness_notices],
        }
        live_payload = build_initial_live_state(prebid_payload, float(extracted.estimated_value))

        latest_analysis = self.repo.get_latest_analysis(tender_resp.id)
        if latest_analysis:
            snap = dict(latest_analysis.report_snapshot or {})
            snap["prebid_workflow"] = prebid_payload
            snap["live_bidding"] = live_payload
            latest_analysis.report_snapshot = snap
            flag_modified(latest_analysis, "report_snapshot")
            self.repo.db.add(latest_analysis)
            self.repo.db.commit()

        # Persist eligible companies to PostgreSQL in a single batch (do NOT create BidderAlerts yet)
        try:
            from app.modules.bidder.models import Company

            reg_pairs = [
                (
                    b,
                    (b.registration_number or f"REG-{abs(hash(b.company_name.lower())) % 900000 + 100000}")[:100],
                )
                for b in extracted.eligible_bidders
            ]
            all_regs = [reg for _, reg in reg_pairs]
            existing_regs = {
                row.registration_number
                for row in self.repo.db.query(Company.registration_number)
                .filter(Company.registration_number.in_(all_regs))
                .all()
            } if all_regs else set()

            new_companies = []
            seen_regs = set(existing_regs)
            for b, reg_no in reg_pairs:
                if reg_no in seen_regs:
                    continue
                seen_regs.add(reg_no)
                new_companies.append(
                    Company(
                        name=b.company_name[:255],
                        registration_number=reg_no,
                        director_names=[b.owner_name] if b.owner_name else [],
                    )
                )
            if new_companies:
                self.repo.db.add_all(new_companies)
            self.repo.db.commit()
        except Exception:
            self.repo.db.rollback()

        upload_frozen = datetime.now(timezone.utc) >= extracted.bidding_start_at

        return TenderWorkflowIngestResponse(
            tender=tender_resp,
            analysis=analysis_resp,
            legitimacy_engine=extracted.legitimacy_engine,
            bidding_start_at=extracted.bidding_start_at,
            bidding_duration_minutes=extracted.bidding_duration_minutes,
            upload_frozen=upload_frozen,
            extracted_bidders=[ExtractedBidderItem(**b.__dict__) for b in extracted.bidders],
            eligible_bidders=[ExtractedBidderItem(**b.__dict__) for b in extracted.eligible_bidders],
            shared_ip_clusters=[SharedIPClusterItem(**c.__dict__) for c in extracted.shared_ip_clusters],
            filtered_fake_companies=[FilteredFakeCompanyItem(**f.__dict__) for f in extracted.filtered_fake_companies],
            awareness_notices=[AwarenessNoticeItem(**n.__dict__) for n in extracted.awareness_notices],
        )

    def _resolve_bidding_state(self, tender_id: UUID) -> tuple[Tender, TenderAnalysis, dict[str, Any], dict[str, Any]]:
        tender = self.repo.get_by_id(tender_id)
        if not tender:
            raise NotFoundException(f"Tender {tender_id} not found")
        analysis = self.repo.get_latest_analysis(tender_id)
        if not analysis:
            self.analyze_tender(tender_id)
            analysis = self.repo.get_latest_analysis(tender_id)
        assert analysis is not None
        snap = dict(analysis.report_snapshot or {})
        prebid = snap.get("prebid_workflow") or {
            "legitimacy_engine": "deterministic_fallback",
            "bidding_start_at": utc_now().isoformat(),
            "bidding_duration_minutes": 5,
            "extracted_bidders": [],
            "eligible_bidders": [],
            "shared_ip_clusters": [],
            "filtered_fake_companies": [],
            "awareness_notices": [],
        }
        live = snap.get("live_bidding") or build_initial_live_state(prebid, float(tender.estimated_budget))
        return tender, analysis, prebid, live

    def _compute_timing(self, prebid: dict[str, Any], live: dict[str, Any]) -> tuple[str, bool, int, int, str, int]:
        from datetime import datetime, timedelta, timezone

        start_raw = str(prebid.get("bidding_start_at") or utc_now().isoformat())
        duration_mins = int(prebid.get("bidding_duration_minutes") or 5)
        try:
            start_dt = datetime.fromisoformat(start_raw.replace("Z", "+00:00"))
            if start_dt.tzinfo is None:
                start_dt = start_dt.replace(tzinfo=timezone.utc)
        except ValueError:
            start_dt = datetime.now(timezone.utc)

        end_dt = start_dt + timedelta(minutes=duration_mins)
        now_dt = datetime.now(timezone.utc)

        seconds_until_start = max(0, int((start_dt - now_dt).total_seconds()))
        seconds_remaining = max(0, int((end_dt - now_dt).total_seconds()))
        upload_frozen = now_dt >= start_dt

        if live.get("status") == "ended" or now_dt >= end_dt:
            status_str = "ended"
        elif now_dt >= start_dt or live.get("status") == "live":
            status_str = "live"
        else:
            status_str = "scheduled"
        return status_str, upload_frozen, seconds_until_start, seconds_remaining, start_dt.isoformat(), duration_mins

    def get_live_bidding_state(self, tender_id: UUID) -> LiveBiddingStateResponse:
        """Return pre-bid filtration, time-lock state, live bidding sequence, leader anomaly graph, and final report."""
        tender, _, prebid, live = self._resolve_bidding_state(tender_id)
        status_str, upload_frozen, sec_start, sec_rem, start_iso, dur_mins = self._compute_timing(prebid, live)
        return LiveBiddingStateResponse(
            tender=TenderResponse.model_validate(tender),
            status=status_str,
            upload_frozen=upload_frozen,
            bidding_start_at=start_iso,
            bidding_duration_minutes=dur_mins,
            seconds_until_start=sec_start,
            seconds_remaining=sec_rem,
            prebid=prebid,
            live=live,
        )

    def record_live_bidding_tick(
        self,
        tender_id: UUID,
        *,
        company_name: Optional[str] = None,
        bid_amount: Optional[float] = None,
    ) -> LiveBiddingStateResponse:
        """Advance one GeM-style live bid tick and evaluate leader anomaly graph."""
        from sqlalchemy.orm.attributes import flag_modified

        tender, analysis, prebid, live = self._resolve_bidding_state(tender_id)
        if live.get("status") == "ended":
            raise BadRequestException("Bidding has already ended for this tender.")

        updated_live = simulate_or_record_live_bid(
            prebid,
            live,
            company_name=company_name,
            bid_amount=bid_amount,
        )
        snap = dict(analysis.report_snapshot or {})
        snap["prebid_workflow"] = prebid
        snap["live_bidding"] = updated_live
        analysis.report_snapshot = snap
        flag_modified(analysis, "report_snapshot")
        self.repo.db.add(analysis)
        self.repo.db.commit()

        _, upload_frozen, sec_start, sec_rem, start_iso, dur_mins = self._compute_timing(prebid, updated_live)
        return LiveBiddingStateResponse(
            tender=TenderResponse.model_validate(tender),
            status="live",
            upload_frozen=upload_frozen,
            bidding_start_at=start_iso,
            bidding_duration_minutes=dur_mins,
            seconds_until_start=sec_start,
            seconds_remaining=sec_rem,
            prebid=prebid,
            live=updated_live,
        )

    def finalize_live_bidding(self, tender_id: UUID) -> LiveBiddingStateResponse:
        """Finalize bidding, generate post-bidding report with proofs, and persist BidderAlerts for flagged companies."""
        from decimal import Decimal
        from sqlalchemy.orm.attributes import flag_modified

        tender, analysis, prebid, live = self._resolve_bidding_state(tender_id)
        report = finalize_bidding_report(prebid, live)

        snap = dict(analysis.report_snapshot or {})
        snap["prebid_workflow"] = prebid
        snap["live_bidding"] = live
        analysis.report_snapshot = snap
        flag_modified(analysis, "report_snapshot")
        self.repo.db.add(analysis)
        self.repo.db.commit()

        # Persist final BidderAlerts & Bids in batch for suspicious companies observed during bidding
        try:
            from app.modules.bidder.models import Bid, BidderAlert, BidderAlertCompany, Company

            all_names = list({
                *(item["company_name"] for item in live.get("leaderboard", [])),
                *(susp["company_name"] for susp in report.get("all_suspicious_companies", [])),
            })
            comp_by_name = {
                c.name: c
                for c in (
                    self.repo.db.query(Company).filter(Company.name.in_(all_names)).all()
                    if all_names
                    else []
                )
            }

            new_bids = []
            for item in live.get("leaderboard", []):
                comp = comp_by_name.get(item["company_name"])
                if comp:
                    new_bids.append(
                        Bid(
                            tender_id=tender.id,
                            company_id=comp.id,
                            bid_amount=Decimal(str(round(item["latest_bid"], 2))),
                            currency="INR",
                        )
                    )
            if new_bids:
                self.repo.db.add_all(new_bids)

            for susp in report.get("all_suspicious_companies", []):
                cname = susp["company_name"]
                comp = comp_by_name.get(cname)
                proofs = list(susp.get("past_ml_proof", [])) + list(susp.get("live_bidding_proof", []))
                alert_row = BidderAlert(
                    tender_id=tender.id,
                    alert_type="live_bidding_anomaly",
                    severity="high",
                    risk_score=85.0,
                    summary=f"{cname}: " + ("; ".join(proofs[:2]) or "Suspicious bidding activity"),
                    details=susp,
                )
                self.repo.db.add(alert_row)
                self.repo.db.flush()
                if comp:
                    self.repo.db.add(
                        BidderAlertCompany(
                            alert_id=alert_row.id,
                            company_id=comp.id,
                            involvement_role="suspect",
                        )
                    )
            self.repo.db.commit()
        except Exception:
            self.repo.db.rollback()

        _, upload_frozen, sec_start, sec_rem, start_iso, dur_mins = self._compute_timing(prebid, live)
        return LiveBiddingStateResponse(
            tender=TenderResponse.model_validate(tender),
            status="ended",
            upload_frozen=True,
            bidding_start_at=start_iso,
            bidding_duration_minutes=dur_mins,
            seconds_until_start=0,
            seconds_remaining=0,
            prebid=prebid,
            live=live,
        )
