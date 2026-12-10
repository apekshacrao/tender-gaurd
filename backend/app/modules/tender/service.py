# Owner: Chinmay | Module: Tender
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.tender.ai.clause_analyzer import analyze_restrictive_clauses
from app.modules.tender.ai.price_analyzer import analyze_price_baseline
from app.modules.tender.ai.similarity import check_document_similarity
from app.modules.tender.document_parser import extract_text_from_bytes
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
from app.shared.utils import compute_sha256, ensure_storage_subdir, safe_filename


class TenderService:
    """Business logic for tender management, document parsing, and AI risk scoring."""

    def __init__(self, db: Session) -> None:
        self.repo = TenderRepository(db)

    def create_tender(self, payload: TenderCreateRequest) -> TenderResponse:
        """Create a new tender record ensuring unique reference_code."""
        if self.repo.get_by_reference(payload.reference_code):
            raise ConflictException(f"Tender reference '{payload.reference_code}' already exists")
        tender = Tender(**payload.model_dump())
        created = self.repo.create_tender(tender)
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
        """Save uploaded tender document to storage and extract text."""
        tender = self.repo.get_by_id(tender_id)
        if not tender:
            raise NotFoundException(f"Tender {tender_id} not found")

        content = await file.read()
        filename = safe_filename(file.filename or "tender.pdf")
        checksum = compute_sha256(content)
        target_dir = ensure_storage_subdir(settings.STORAGE_PATH, f"tenders/{tender_id}")
        target_path = target_dir / filename
        target_path.write_bytes(content)

        extracted_text = extract_text_from_bytes(content, filename)
        doc = TenderDocument(
            tender_id=tender_id,
            file_name=filename,
            file_path=str(target_path),
            mime_type=file.content_type or "application/octet-stream",
            file_size_bytes=len(content),
            extracted_text=extracted_text,
            checksum_sha256=checksum,
        )
        saved = self.repo.create_document(doc)
        return TenderDocumentResponse.model_validate(saved)

    def analyze_tender(self, tender_id: UUID) -> TenderAnalysisResponse:
        """Run clause, similarity, and price baseline analysis on a tender."""
        tender = self.repo.get_by_id(tender_id)
        if not tender:
            raise NotFoundException(f"Tender {tender_id} not found")

        docs = self.repo.list_documents(tender_id)
        combined_text = "\n".join(doc.extracted_text or "" for doc in docs).strip()
        if not combined_text and tender.description:
            combined_text = tender.description

        clauses = analyze_restrictive_clauses(combined_text)
        similarity_flags = check_document_similarity(combined_text)
        price_deviation = analyze_price_baseline(tender.estimated_budget)
        risk_score = min(100.0, len(clauses) * 25.0 + len(similarity_flags) * 20.0 + abs(price_deviation) * 0.5)

        summary = (
            f"Detected {len(clauses)} restrictive clause(s) and {len(similarity_flags)} similarity flag(s)."
            if clauses or similarity_flags
            else "No restrictive clauses or anomalous baseline deviations detected."
        )

        analysis = TenderAnalysis(
            tender_id=tender_id,
            risk_score=round(risk_score, 2),
            restrictive_clauses=clauses,
            similarity_flags=similarity_flags,
            price_deviation_pct=price_deviation,
            summary=summary,
        )
        saved = self.repo.create_analysis(analysis)
        return TenderAnalysisResponse.model_validate(saved)

    def get_analysis(self, tender_id: UUID) -> TenderAnalysisResponse:
        """Return latest AI analysis for a tender."""
        if not self.repo.get_by_id(tender_id):
            raise NotFoundException(f"Tender {tender_id} not found")
        analysis = self.repo.get_latest_analysis(tender_id)
        if not analysis:
            raise NotFoundException(f"No analysis found for tender {tender_id}")
        return TenderAnalysisResponse.model_validate(analysis)
