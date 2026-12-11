# Owner: Chinmay | Module: Tender
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.modules.tender.models import (
    Tender,
    TenderAnalysis,
    TenderApprovalHistory,
    TenderDocument,
    TenderFindingReview,
    TenderRevisionComparison,
)


class TenderRepository:
    """Data-access operations for tenders, documents, and analyses."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_reference(self, reference_code: str) -> Optional[Tender]:
        """Fetch tender by unique reference code."""
        return self.db.query(Tender).filter(Tender.reference_code == reference_code).first()

    def get_by_id(self, tender_id: UUID) -> Optional[Tender]:
        """Fetch tender by UUID."""
        return self.db.query(Tender).filter(Tender.id == tender_id).first()

    def list_tenders(self, offset: int = 0, limit: int = 20) -> tuple[list[Tender], int]:
        """Return paginated tenders and total count."""
        query = self.db.query(Tender).order_by(Tender.created_at.desc())
        total = query.count()
        items = query.offset(offset).limit(limit).all()
        return items, total

    def create_tender(self, tender: Tender) -> Tender:
        """Persist a new tender."""
        self.db.add(tender)
        self.db.commit()
        self.db.refresh(tender)
        return tender

    def create_document(self, doc: TenderDocument) -> TenderDocument:
        """Persist a tender document metadata record."""
        self.db.add(doc)
        self.db.commit()
        self.db.refresh(doc)
        return doc

    def list_documents(self, tender_id: UUID) -> list[TenderDocument]:
        """Return all documents belonging to a tender ordered by version."""
        return (
            self.db.query(TenderDocument)
            .filter(TenderDocument.tender_id == tender_id)
            .order_by(TenderDocument.version_number.asc(), TenderDocument.uploaded_at.asc())
            .all()
        )

    def create_finding_reviews(self, items: list[TenderFindingReview]) -> list[TenderFindingReview]:
        """Persist finding review records for an analysis."""
        if not items:
            return []
        self.db.add_all(items)
        self.db.commit()
        for item in items:
            self.db.refresh(item)
        return items

    def list_finding_reviews(self, tender_id: UUID) -> list[TenderFindingReview]:
        """List finding review records for a tender."""
        return (
            self.db.query(TenderFindingReview)
            .filter(TenderFindingReview.tender_id == tender_id)
            .order_by(TenderFindingReview.created_at.desc())
            .all()
        )

    def get_finding_review(self, tender_id: UUID, finding_id: UUID) -> Optional[TenderFindingReview]:
        """Fetch a single finding review record."""
        return (
            self.db.query(TenderFindingReview)
            .filter(TenderFindingReview.id == finding_id, TenderFindingReview.tender_id == tender_id)
            .first()
        )

    def save_finding_review(self, review: TenderFindingReview) -> TenderFindingReview:
        """Persist changes to a finding review."""
        self.db.add(review)
        self.db.commit()
        self.db.refresh(review)
        return review

    def add_approval_history(self, entry: TenderApprovalHistory) -> TenderApprovalHistory:
        """Persist a publication approval history entry."""
        self.db.add(entry)
        self.db.commit()
        self.db.refresh(entry)
        return entry

    def list_approval_history(self, tender_id: UUID) -> list[TenderApprovalHistory]:
        """Return approval history entries for a tender."""
        return (
            self.db.query(TenderApprovalHistory)
            .filter(TenderApprovalHistory.tender_id == tender_id)
            .order_by(TenderApprovalHistory.created_at.desc())
            .all()
        )

    def create_revision_comparison(
        self,
        comparison: TenderRevisionComparison,
    ) -> TenderRevisionComparison:
        """Persist a document revision comparison."""
        self.db.add(comparison)
        self.db.commit()
        self.db.refresh(comparison)
        return comparison

    def list_revision_comparisons(self, tender_id: UUID) -> list[TenderRevisionComparison]:
        """Return revision comparisons for a tender."""
        return (
            self.db.query(TenderRevisionComparison)
            .filter(TenderRevisionComparison.tender_id == tender_id)
            .order_by(TenderRevisionComparison.created_at.desc())
            .all()
        )

    def create_analysis(self, analysis: TenderAnalysis) -> TenderAnalysis:
        """Persist a tender AI analysis record."""
        self.db.add(analysis)
        self.db.commit()
        self.db.refresh(analysis)
        return analysis

    def get_latest_analysis(self, tender_id: UUID) -> Optional[TenderAnalysis]:
        """Return the most recent analysis for a tender."""
        return (
            self.db.query(TenderAnalysis)
            .filter(TenderAnalysis.tender_id == tender_id)
            .order_by(TenderAnalysis.analyzed_at.desc())
            .first()
        )

    def list_historical_tender_texts(self, exclude_tender_id: UUID) -> list[dict[str, Any]]:
        """Return combined extracted text for other persisted tenders in the database."""
        tenders = (
            self.db.query(Tender)
            .options(joinedload(Tender.documents))
            .filter(Tender.id != exclude_tender_id)
            .order_by(Tender.created_at.desc())
            .all()
        )
        records: list[dict[str, Any]] = []
        for tender in tenders:
            doc_text = "\n".join(doc.extracted_text or "" for doc in tender.documents).strip()
            combined = doc_text or (tender.description or "").strip()
            if not combined:
                continue
            records.append(
                {
                    "tender_id": str(tender.id),
                    "reference_code": tender.reference_code,
                    "title": tender.title,
                    "text": combined,
                    "is_synthetic": False,
                }
            )
        return records

    def list_department_budgets(
        self,
        department: str,
        currency: str,
        exclude_tender_id: UUID,
    ) -> list[Decimal]:
        """Fetch historical estimated budgets matching department and currency."""
        rows = (
            self.db.query(Tender.estimated_budget)
            .filter(
                Tender.id != exclude_tender_id,
                func.lower(Tender.department) == department.strip().lower(),
                func.upper(Tender.currency) == currency.strip().upper(),
            )
            .all()
        )
        return [row[0] for row in rows if row[0] is not None]
