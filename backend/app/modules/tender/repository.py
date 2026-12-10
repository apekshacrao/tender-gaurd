# Owner: Chinmay | Module: Tender
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.tender.models import Tender, TenderAnalysis, TenderDocument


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
        """Return all documents belonging to a tender."""
        return self.db.query(TenderDocument).filter(TenderDocument.tender_id == tender_id).all()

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
