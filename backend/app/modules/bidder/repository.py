# Owner: Vishal | Module: Bidder
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session, joinedload

from app.modules.bidder.models import (
    Bid,
    BidderAlert,
    BidderAlertCompany,
    Company,
    CompanyRelationship,
)


class BidderRepository:
    """Data-access layer for companies, bids, relationships, and alerts."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_company_by_id(self, company_id: UUID) -> Optional[Company]:
        return self.db.query(Company).filter(Company.id == company_id).first()

    def get_company_by_reg(self, registration_number: str) -> Optional[Company]:
        return self.db.query(Company).filter(Company.registration_number == registration_number).first()

    def list_companies(self, offset: int = 0, limit: int = 20) -> tuple[list[Company], int]:
        query = self.db.query(Company).order_by(Company.created_at.desc())
        return query.offset(offset).limit(limit).all(), query.count()

    def get_companies_by_ids(self, company_ids: list[UUID]) -> list[Company]:
        if not company_ids:
            return []
        return self.db.query(Company).filter(Company.id.in_(company_ids)).all()

    def create_company(self, company: Company) -> Company:
        self.db.add(company)
        self.db.commit()
        self.db.refresh(company)
        return company

    def create_bid(self, bid: Bid) -> Bid:
        self.db.add(bid)
        self.db.commit()
        self.db.refresh(bid)
        return bid

    def list_bids_for_tender(self, tender_id: UUID) -> list[Bid]:
        return (
            self.db.query(Bid)
            .filter(Bid.tender_id == tender_id)
            .order_by(Bid.submitted_at.asc())
            .all()
        )

    def create_relationship(self, rel: CompanyRelationship) -> CompanyRelationship:
        self.db.add(rel)
        self.db.commit()
        self.db.refresh(rel)
        return rel

    def create_alert(
        self, alert: BidderAlert, company_ids: list[UUID], role: str = "suspect"
    ) -> BidderAlert:
        self.db.add(alert)
        self.db.flush()
        for cid in company_ids:
            self.db.add(
                BidderAlertCompany(
                    alert_id=alert.id,
                    company_id=cid,
                    involvement_role=role,
                )
            )
        self.db.commit()
        self.db.refresh(alert)
        return alert

    def list_alerts(self, offset: int = 0, limit: int = 20) -> tuple[list[BidderAlert], int]:
        query = (
            self.db.query(BidderAlert)
            .options(joinedload(BidderAlert.implicated_companies))
            .order_by(BidderAlert.created_at.desc())
        )
        total = self.db.query(BidderAlert).count()
        items = query.offset(offset).limit(limit).all()
        return items, total

    def get_alert_by_id(self, alert_id: UUID) -> Optional[BidderAlert]:
        return (
            self.db.query(BidderAlert)
            .options(joinedload(BidderAlert.implicated_companies))
            .filter(BidderAlert.id == alert_id)
            .first()
        )
