# Owner: Sushanth | Module: Investigation
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.modules.investigation.models import InvestigationCase
from app.modules.investigation.schemas import (
    BidderAlertPayload,
    CaseAssignRequest,
    ContractAlertPayload,
    LogCreateRequest,
    SupportingEvidencePayload,
)
from app.modules.investigation.service import InvestigationService


def seed_investigation_data(
    db: Session,
    sample_tender_id: UUID,
    sample_officer_id: UUID,
) -> None:
    if db.query(InvestigationCase.id).first() is not None:
        return

    service = InvestigationService(db)
    now = datetime.now(timezone.utc)

    bidder_alert = BidderAlertPayload(
        alert_id=uuid4(),
        tender_id=sample_tender_id,
        alert_type="repeated_bidder_relationship",
        risk_score=88.5,
        supporting_evidence=[
            SupportingEvidencePayload(
                type="network_and_identity",
                description=(
                    "The same submission IP address, 117.241.31.37, was used by "
                    "three rival bidders."
                ),
            ),
            SupportingEvidencePayload(
                type="document_forensics",
                description=(
                    'Bid PDFs from rival bidders contain identical Author metadata: '
                    '"Ramesh_Office_PC".'
                ),
            ),
            SupportingEvidencePayload(
                type="bidding_and_pricing",
                description=(
                    "Cover-bid prices show repeated spacing of approximately 1.2%."
                ),
            ),
        ],
        created_at=now,
    )
    bidder_case = service.ingest_bidder_alert(bidder_alert)
    service.assign_officer(
        bidder_case.id,
        CaseAssignRequest(
            officer_id=sample_officer_id,
            remarks="Assigned for pre-award cartel vigilance review.",
        ),
    )
    service.add_log(
        bidder_case.id,
        LogCreateRequest(
            officer_id=sample_officer_id,
            action="INITIAL_REVIEW",
            remarks=(
                "Opened initial review of shared submission IP, PDF Author "
                "metadata, and cover-bid price spacing."
            ),
        ),
    )

    contract_id = uuid4()
    contract_alert = ContractAlertPayload(
        contract_id=contract_id,
        tender_id=sample_tender_id,
        company_id=uuid4(),
        alert_type="unusual_cost_increase",
        risk_score=82.0,
        detected_changes={
            "original_value": 4500000,
            "revised_value": 5600000,
            "percentage_increase": 24.44,
        },
        supporting_evidence=[
            SupportingEvidencePayload(
                type="contract_amendment",
                reference_id=contract_id,
                description=(
                    "The contract deadline was extended twice without assessment "
                    "or recovery of Liquidated Damages (LD)."
                ),
            )
        ],
        created_at=now,
    )
    service.ingest_contract_alert(contract_alert)
