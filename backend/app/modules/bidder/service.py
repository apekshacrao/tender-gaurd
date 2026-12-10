# Owner: Vishal | Module: Bidder
from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.bidder.bid_analyzer import run_bid_analysis
from app.modules.bidder.models import Bid, BidderAlert, Company, CompanyRelationship
from app.modules.bidder.repository import BidderRepository
from app.modules.bidder.schemas import (
    BidCreateRequest,
    BidResponse,
    BidderAlertResponse,
    CompanyCreateRequest,
    CompanyResponse,
    TenderBidAnalysisResponse,
)
from app.shared.exceptions import ConflictException, NotFoundException
from app.shared.schemas import PaginatedResponse


class BidderService:
    """Business logic for company registry, bid submission, and cartel detection."""

    def __init__(self, db: Session) -> None:
        self.repo = BidderRepository(db)

    def create_company(self, payload: CompanyCreateRequest) -> CompanyResponse:
        """Register a new vendor company."""
        if self.repo.get_company_by_reg(payload.registration_number):
            raise ConflictException(
                f"Company with registration number '{payload.registration_number}' already exists"
            )
        company = Company(**payload.model_dump())
        return CompanyResponse.model_validate(self.repo.create_company(company))

    def list_companies(self, page: int, page_size: int) -> PaginatedResponse[CompanyResponse]:
        """List registered vendor companies."""
        offset = (page - 1) * page_size
        items, total = self.repo.list_companies(offset=offset, limit=page_size)
        return PaginatedResponse(
            items=[CompanyResponse.model_validate(c) for c in items],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_company(self, company_id: UUID) -> CompanyResponse:
        """Retrieve a company by UUID."""
        company = self.repo.get_company_by_id(company_id)
        if not company:
            raise NotFoundException(f"Company {company_id} not found")
        return CompanyResponse.model_validate(company)

    def submit_bid(self, payload: BidCreateRequest) -> BidResponse:
        """Submit a bid for an existing company."""
        if not self.repo.get_company_by_id(payload.company_id):
            raise NotFoundException(f"Company {payload.company_id} not found")
        bid = Bid(**payload.model_dump())
        return BidResponse.model_validate(self.repo.create_bid(bid))

    def list_tender_bids(self, tender_id: UUID) -> list[BidResponse]:
        """List all bids submitted for a tender."""
        bids = self.repo.list_bids_for_tender(tender_id)
        return [BidResponse.model_validate(b) for b in bids]

    def analyze_tender_bids(self, tender_id: UUID) -> TenderBidAnalysisResponse:
        """Run relationship, cartel, price anomaly, and document collision analysis."""
        bids = self.repo.list_bids_for_tender(tender_id)
        company_ids = list({bid.company_id for bid in bids})
        companies = self.repo.get_companies_by_ids(company_ids)

        results = run_bid_analysis(companies, bids)
        for rel in results["relationships"]:
            self.repo.create_relationship(CompanyRelationship(**rel))

        created_alerts: list[BidderAlertResponse] = []
        for flag in results["cartel_flags"]:
            involved = [UUID(cid) for cid in flag["company_ids"]]
            alert = BidderAlert(
                tender_id=tender_id,
                alert_type="cartel_ring",
                severity="high",
                risk_score=flag["risk_score"],
                summary=f"Detected {flag['cluster_size']} connected bidders submitting on tender {tender_id}.",
                details=flag,
            )
            saved = self.repo.create_alert(alert, involved, role="colluding_cluster")
            created_alerts.append(BidderAlertResponse.model_validate(saved))

        for collision in results["doc_collisions"]:
            involved = [UUID(cid) for cid in collision["company_ids"]]
            alert = BidderAlert(
                tender_id=tender_id,
                alert_type="duplicate_bid_document",
                severity="critical",
                risk_score=90.0,
                summary="Multiple distinct bidders submitted identical document hashes.",
                details=collision,
            )
            saved = self.repo.create_alert(alert, involved, role="shared_document")
            created_alerts.append(BidderAlertResponse.model_validate(saved))

        return TenderBidAnalysisResponse(
            tender_id=tender_id,
            bids_evaluated=len(bids),
            relationships_detected=len(results["relationships"]),
            alerts_generated=created_alerts,
        )

    def list_alerts(self, page: int, page_size: int) -> PaginatedResponse[BidderAlertResponse]:
        """List generated bidder alerts with pagination."""
        offset = (page - 1) * page_size
        items, total = self.repo.list_alerts(offset=offset, limit=page_size)
        return PaginatedResponse(
            items=[BidderAlertResponse.model_validate(a) for a in items],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_alert(self, alert_id: UUID) -> BidderAlertResponse:
        """Retrieve a bidder alert by UUID."""
        alert = self.repo.get_alert_by_id(alert_id)
        if not alert:
            raise NotFoundException(f"Alert {alert_id} not found")
        return BidderAlertResponse.model_validate(alert)
