# Owner: Sushanth | Module: Investigation
import json
from pathlib import Path
from typing import Any, Optional
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings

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
from app.modules.tender.models import Tender, TenderAnalysis, TenderDocument
from app.shared.audit import record_audit_event
from app.shared.enums import InvestigationStatus
from app.shared.exceptions import BadRequestException, ConflictException, NotFoundException
from app.shared.utils import (
    compute_sha256,
    ensure_storage_subdir,
    generate_uuid,
    safe_filename,
)

ALLOWED_EVIDENCE_EXTENSIONS = frozenset({".pdf", ".docx", ".txt", ".csv", ".png", ".jpg", ".jpeg"})
MAX_EVIDENCE_SIZE_BYTES = 20 * 1024 * 1024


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

    def _collect_tender_evidence(self, tender_id: UUID) -> list[Evidence]:
        """Auto-fetch uploaded tender dossiers and live/post-bidding vigilance reports for a tender."""
        items: list[Evidence] = []

        docs = (
            self.repo.db.query(TenderDocument)
            .filter(TenderDocument.tender_id == tender_id)
            .order_by(TenderDocument.version_number.asc())
            .all()
        )
        for doc in docs:
            items.append(
                Evidence(
                    evidence_type="tender_dossier",
                    description=f"Auto-fetched uploaded tender & bidder dossier ({doc.file_name}, {doc.file_size_bytes} bytes).",
                    source_reference=f"Tender Document v{doc.version_number}",
                    file_name=doc.file_name,
                    file_path=doc.file_path,
                    mime_type=doc.mime_type,
                    file_size_bytes=doc.file_size_bytes,
                )
            )

        analysis = (
            self.repo.db.query(TenderAnalysis)
            .filter(TenderAnalysis.tender_id == tender_id)
            .order_by(TenderAnalysis.analyzed_at.desc())
            .first()
        )
        if analysis and isinstance(analysis.report_snapshot, dict):
            snap = analysis.report_snapshot
            prebid = snap.get("prebid_workflow") or {}
            live = snap.get("live_bidding") or {}
            final_report = live.get("final_report")

            if live.get("bids") or final_report or prebid.get("shared_ip_clusters"):
                bundle = {
                    "tender_id": str(tender_id),
                    "prebid_workflow": prebid,
                    "live_bidding": live,
                }
                report_bytes = json.dumps(bundle, indent=2, default=str).encode("utf-8")
                storage_dir = ensure_storage_subdir("investigations", str(tender_id))
                report_path = storage_dir / "live_bidding_vigilance_report.json"
                report_path.write_bytes(report_bytes)

                items.append(
                    Evidence(
                        evidence_type="live_bidding_report",
                        description=(
                            f"Auto-fetched Live Bidding & Post-Bidding Vigilance Report "
                            f"({len(live.get('bids', []))} live bids, "
                            f"{len((final_report or {}).get('all_suspicious_companies', []))} suspicious companies)."
                        ),
                        source_reference="GeM Live Bidding Engine",
                        file_name="live_bidding_vigilance_report.json",
                        file_path=str(report_path),
                        mime_type="application/json",
                        file_size_bytes=len(report_bytes),
                    )
                )

            if final_report:
                winner = final_report.get("winner") or {}
                w_status = final_report.get("winner_status", "")
                susp_list = final_report.get("all_suspicious_companies", [])
                if w_status == "flagged_winner" and winner:
                    alt = final_report.get("next_legit_candidate") or {}
                    items.append(
                        Evidence(
                            evidence_type="flagged_winner_proof",
                            description=(
                                f"FLAGGED WINNER: {winner.get('company_name')} (INR {winner.get('latest_bid')}). "
                                f"Proof: {'; '.join((winner.get('past_ml_proof') or []) + (winner.get('live_bidding_proof') or []))[:400]}. "
                                + (f"Next legit alternative: {alt.get('company_name')}." if alt.get("company_name") else "")
                            ),
                            source_reference="Post-Bidding Final Verdict",
                        )
                    )
                elif susp_list:
                    names = ", ".join(s.get("company_name", "") for s in susp_list[:5])
                    items.append(
                        Evidence(
                            evidence_type="live_bidding_anomaly",
                            description=f"Suspicious bidding activity detected for {len(susp_list)} company(s): {names}.",
                            source_reference="Live Bidding Integrity Monitor",
                        )
                    )
            elif prebid.get("shared_ip_clusters"):
                clusters = prebid["shared_ip_clusters"]
                items.append(
                    Evidence(
                        evidence_type="shared_ip_cluster",
                        description=f"Pre-bid shared IP clusters detected ({len(clusters)}): " + "; ".join(c.get("proof", "") for c in clusters[:3]),
                        source_reference="Pre-Bid IP Filtration",
                    )
                )

        return items

    def create_case(self, payload: CaseCreateRequest) -> InvestigationCase:
        if self.repo.db.get(Tender, payload.tender_id) is None:
            raise NotFoundException(f"Tender {payload.tender_id} not found")
        if self.repo.get_by_source_alert(payload.source_module, payload.source_alert_id) is not None:
            raise ConflictException(
                "An investigation case already exists for this source alert",
                details={
                    "source_module": payload.source_module,
                    "source_alert_id": str(payload.source_alert_id),
                },
            )
        case = InvestigationCase(
            source_module=payload.source_module,
            source_alert_id=payload.source_alert_id,
            tender_id=payload.tender_id,
            case_title=payload.case_title,
            description=payload.description,
            priority=payload.priority,
            due_date=payload.due_date,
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
        evidence_list.extend(self._collect_tender_evidence(payload.tender_id))
        saved = self.repo.create_case(case, evidence_list)
        record_audit_event(
            self.repo.db,
            action="INVESTIGATION_CASE_CREATED",
            entity_type="investigation_case",
            entity_id=saved.id,
            previous_state=None,
            new_state=getattr(saved.case_status, "value", str(saved.case_status)),
            reason=f"{saved.case_number}: {saved.case_title} (source={saved.source_module})",
        )
        return saved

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
            raise NotFoundException("Investigation case not found")
        if len(case.evidence_items) == 0:
            auto_items = self._collect_tender_evidence(case.tender_id)
            if auto_items:
                for ev in auto_items:
                    ev.case_id = case.id
                    self.repo.db.add(ev)
                self.repo.db.commit()
                case = self.repo.get_by_id(case_id) or case
        return case

    def assign_officer(
        self, case_id: UUID, payload: CaseAssignRequest
    ) -> InvestigationCase:
        case = self.get_case(case_id)
        case.assigned_to = payload.officer_id
        if payload.priority is not None:
            case.priority = payload.priority
        if payload.due_date is not None:
            case.due_date = payload.due_date
        if case.case_status == InvestigationStatus.OPEN:
            case.case_status = InvestigationStatus.ASSIGNED

        assignment = CaseAssignment(
            case_id=case_id,
            officer_id=payload.officer_id,
            assigned_by=payload.assigned_by,
            reason=payload.remarks or "Officer assigned for vigilance review.",
            due_date=payload.due_date,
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

    async def attach_evidence_file(
        self,
        case_id: UUID,
        *,
        file: UploadFile,
        evidence_type: str,
        description: str,
        source_reference: Optional[str] = None,
        linked_finding: Optional[str] = None,
        uploaded_by: Optional[UUID] = None,
    ) -> Evidence:
        self.get_case(case_id)
        raw_name = file.filename or ""
        suffix = Path(raw_name).suffix.lower()
        if suffix not in ALLOWED_EVIDENCE_EXTENSIONS:
            raise BadRequestException(
                f"Unsupported evidence file type '{suffix}'.",
                details={"allowed_extensions": sorted(ALLOWED_EVIDENCE_EXTENSIONS)},
            )
        content = await file.read()
        if not content:
            raise BadRequestException("Uploaded evidence file is empty.")
        if len(content) > MAX_EVIDENCE_SIZE_BYTES:
            raise BadRequestException("Uploaded evidence file exceeds 20 MB limit.")

        cleaned_name = safe_filename(raw_name)
        checksum = compute_sha256(content)
        ev_id = generate_uuid()
        target_dir = ensure_storage_subdir(settings.STORAGE_PATH, f"investigations/{case_id}")
        target_path = target_dir / f"{ev_id.hex}_{cleaned_name}"
        target_path.write_bytes(content)

        evidence = Evidence(
            id=ev_id,
            case_id=case_id,
            evidence_type=evidence_type.strip() or "document",
            description=description.strip() or f"Uploaded evidence file {cleaned_name}",
            source_reference=source_reference,
            linked_finding=linked_finding,
            file_name=cleaned_name,
            file_path=str(target_path),
            mime_type=file.content_type or "application/octet-stream",
            file_size_bytes=len(content),
            checksum_sha256=checksum,
            uploaded_by=uploaded_by,
        )
        try:
            return self.repo.add_evidence(evidence)
        except Exception:
            target_path.unlink(missing_ok=True)
            raise

    def get_evidence_file(self, case_id: UUID, evidence_id: UUID) -> tuple[Path, str, str]:
        self.get_case(case_id)
        evidence = self.repo.get_evidence_by_id(evidence_id)
        if evidence is None or evidence.case_id != case_id or not evidence.file_path:
            raise NotFoundException("Evidence file not found")
        path = Path(evidence.file_path)
        if not path.is_file():
            raise NotFoundException("Stored evidence file is missing on disk")
        return path, (evidence.file_name or path.name), (evidence.mime_type or "application/octet-stream")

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
        if payload.case_status in (InvestigationStatus.CLOSED, InvestigationStatus.DISMISSED):
            if not payload.remarks or len(payload.remarks.strip()) < 3:
                raise BadRequestException(
                    f"A documented reason is mandatory when setting case status to '{payload.case_status.value}'."
                )
            case.disposition_reason = payload.remarks.strip()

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
        record_audit_event(
            self.repo.db,
            action="INVESTIGATION_STATUS_CHANGED",
            entity_type="investigation_case",
            entity_id=case_id,
            actor_id=payload.officer_id,
            previous_state=str(previous_status),
            new_state=new_status,
            reason=remarks,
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
            "case_number": case.case_number,
            "case_title": case.case_title,
            "description": case.description,
            "tender_id": case.tender_id,
            "source_module": case.source_module,
            "source_alert_id": str(case.source_alert_id),
            "priority": case.priority,
            "due_date": case.due_date,
            "disposition_reason": case.disposition_reason,
            "case_status": case.case_status,
            "evidence_inventory": [
                {
                    "id": str(e.id),
                    "evidence_type": e.evidence_type,
                    "description": e.description,
                    "file_name": e.file_name,
                    "checksum_sha256": e.checksum_sha256,
                    "linked_finding": e.linked_finding,
                    "verification_status": getattr(e.verification_status, "value", str(e.verification_status)),
                }
                for e in case.evidence_items
            ],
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
        dossier = generate_vigilance_dossier(case_dict, ai_brief, evidence_summary)
        dossier["case_number"] = case.case_number
        dossier["disposition_reason"] = case.disposition_reason
        dossier["evidence_inventory"] = case_dict["evidence_inventory"]
        return dossier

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
