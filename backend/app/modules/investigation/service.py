# Owner: Sushanth | Module: Investigation
from typing import Any, Optional
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.modules.investigation.ai.alert_explainer import explain_alert
from app.modules.investigation.ai.evidence_summarizer import summarize_evidence_bundle
from app.modules.investigation.ai.report_generator import generate_vigilance_dossier
from app.modules.investigation.case_generator import (
    build_case_from_bidder_alert,
    build_case_from_contract_alert,
)
from app.modules.investigation.evidence_manager import EvidenceManager
from app.modules.investigation.models import (
    CaseAssignment,
    Evidence,
    InvestigationCase,
    InvestigationLog,
)
from app.modules.investigation.repository import InvestigationRepository
from app.modules.investigation.schemas import (
    BidderAlertPayload,
    CaseAssignRequest,
    CaseCreateRequest,
    ContractAlertPayload,
    EvidenceCreateRequest,
    EvidenceVerifyRequest,
    LogCreateRequest,
    StatusUpdateRequest,
)
from app.shared.enums import InvestigationStatus


# The case model stores priority bands, so use each band's minimum risk threshold.
_PRIORITY_RISK_SCORE = {
    "low": 0.0,
    "medium": 45.0,
    "high": 70.0,
    "critical": 85.0,
}


class InvestigationService:
    """Orchestrate investigation cases, evidence, audit logs, and reports."""

    def __init__(self, db: Session) -> None:
        self.repo = InvestigationRepository(db)
        self.evidence_manager = EvidenceManager(self.repo)

    def create_case(self, payload: CaseCreateRequest) -> InvestigationCase:
        case = InvestigationCase(
            source_module=payload.source_module,
            source_alert_id=payload.source_alert_id,
            tender_id=payload.tender_id,
            case_title=payload.case_title,
            priority=payload.priority,
        )
        evidence_list = [
            Evidence(
                evidence_type=evidence.type,
                description=evidence.description,
                source_reference=(
                    str(evidence.reference_id)
                    if evidence.reference_id is not None
                    else None
                ),
            )
            for evidence in payload.initial_evidence
        ]
        return self.repo.create_case(case, evidence_list)

    def ingest_bidder_alert(self, alert: BidderAlertPayload) -> InvestigationCase:
        existing_case = self.repo.get_by_source_alert("bidder", alert.alert_id)
        if existing_case is not None:
            return existing_case
        return self.create_case(build_case_from_bidder_alert(alert))

    def ingest_contract_alert(
        self, alert: ContractAlertPayload
    ) -> InvestigationCase:
        existing_case = self.repo.get_by_source_alert("contracts", alert.contract_id)
        if existing_case is not None:
            return existing_case
        return self.create_case(build_case_from_contract_alert(alert))

    def list_cases(
        self,
        status: Optional[InvestigationStatus] = None,
        priority: Optional[str] = None,
        page: int = 1,
        page_size: int = 10,
    ) -> dict[str, Any]:
        items, total = self.repo.list_cases(
            status=status,
            priority=priority,
            page=page,
            page_size=page_size,
        )
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def get_case(self, case_id: UUID) -> InvestigationCase:
        case = self.repo.get_by_id(case_id)
        if case is None:
            raise HTTPException(
                status_code=404,
                detail="Investigation case not found",
            )
        return case

    def assign_officer(
        self, case_id: UUID, payload: CaseAssignRequest
    ) -> InvestigationCase:
        case = self.get_case(case_id)
        case.assigned_to = payload.officer_id
        if case.case_status == InvestigationStatus.OPEN:
            case.case_status = InvestigationStatus.ASSIGNED

        assignment = CaseAssignment(
            case_id=case_id,
            officer_id=payload.officer_id,
        )
        log = InvestigationLog(
            case_id=case_id,
            officer_id=payload.officer_id,
            action="OFFICER_ASSIGNED",
            remarks=payload.remarks or "Officer assigned for vigilance review.",
        )
        return self.repo.add_assignment_and_log(case, assignment, log)

    def add_evidence(
        self, case_id: UUID, payload: EvidenceCreateRequest
    ) -> Evidence:
        self.get_case(case_id)
        return self.evidence_manager.attach_evidence(case_id, payload)

    def verify_evidence(
        self,
        case_id: UUID,
        evidence_id: UUID,
        payload: EvidenceVerifyRequest,
    ) -> Evidence:
        return self.evidence_manager.verify_evidence(case_id, evidence_id, payload)

    def add_log(self, case_id: UUID, payload: LogCreateRequest) -> InvestigationLog:
        self.get_case(case_id)
        log = InvestigationLog(
            case_id=case_id,
            officer_id=payload.officer_id,
            action=payload.action,
            remarks=payload.remarks,
        )
        return self.repo.add_log(log)

    def update_status(
        self, case_id: UUID, payload: StatusUpdateRequest
    ) -> InvestigationCase:
        case = self.get_case(case_id)
        previous_status = getattr(case.case_status, "value", case.case_status)
        new_status = payload.case_status.value
        case.case_status = payload.case_status
        remarks = (
            f"Case status changed from {previous_status} to {new_status}."
        )
        if payload.remarks:
            remarks = f"{remarks} {payload.remarks}"

        saved_case = self.repo.save(case)
        self.repo.add_log(
            InvestigationLog(
                case_id=case_id,
                officer_id=payload.officer_id,
                action="STATUS_CHANGED",
                remarks=remarks,
            )
        )
        return saved_case

    def get_ai_brief(self, case_id: UUID) -> dict[str, str]:
        return self._get_ai_brief_for_case(self.get_case(case_id))

    def get_dossier_report(self, case_id: UUID) -> dict[str, Any]:
        case = self.get_case(case_id)
        ai_brief = self._get_ai_brief_for_case(case)
        evidence_items = [
            {
                "evidence_type": evidence.evidence_type,
                "description": evidence.description,
                "verification_status": evidence.verification_status,
            }
            for evidence in case.evidence_items
        ]
        evidence_summary = summarize_evidence_bundle(evidence_items)
        case_dict = {
            "id": case.id,
            "case_title": case.case_title,
            "tender_id": case.tender_id,
            "source_module": case.source_module,
            "priority": case.priority,
            "case_status": case.case_status,
            "logs": [
                {
                    "created_at": log.created_at,
                    "action": log.action,
                    "officer_id": log.officer_id,
                    "remarks": log.remarks,
                }
                for log in case.logs
            ],
        }
        return generate_vigilance_dossier(case_dict, ai_brief, evidence_summary)

    def _get_ai_brief_for_case(self, case: InvestigationCase) -> dict[str, str]:
        risk_score = _PRIORITY_RISK_SCORE.get(case.priority.casefold(), 0.0)
        patterns = [
            evidence.description
            for evidence in case.evidence_items
            if evidence.evidence_type.casefold() == "detected_pattern"
        ]
        evidence_descriptions = [
            evidence.description for evidence in case.evidence_items
        ]
        return explain_alert(
            case.case_title,
            case.source_module,
            risk_score,
            patterns,
            evidence_descriptions,
        )
