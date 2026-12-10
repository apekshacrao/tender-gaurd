# Owner: Sushanth | Module: Investigation
from typing import Optional
from uuid import UUID

from fastapi import HTTPException, UploadFile

from app.core.config import settings
from app.modules.investigation.models import Evidence, InvestigationLog
from app.modules.investigation.repository import InvestigationRepository
from app.modules.investigation.schemas import EvidenceCreateRequest, EvidenceVerifyRequest
from app.shared.utils import compute_sha256, ensure_storage_subdir, safe_filename


class EvidenceManager:
    def __init__(self, repo: InvestigationRepository) -> None:
        self.repo = repo

    def attach_evidence(
        self, case_id: UUID, payload: EvidenceCreateRequest
    ) -> Evidence:
        evidence = Evidence(
            case_id=case_id,
            evidence_type=payload.evidence_type,
            description=payload.description,
            source_reference=payload.source_reference,
            verification_status=payload.verification_status,
        )
        return self.repo.add_evidence(evidence)

    def verify_evidence(
        self,
        case_id: UUID,
        evidence_id: UUID,
        payload: EvidenceVerifyRequest,
    ) -> Evidence:
        evidence = self.repo.get_evidence_by_id(evidence_id)
        if evidence is None or evidence.case_id != case_id:
            raise HTTPException(
                status_code=404,
                detail="Evidence not found for this investigation case",
            )

        previous_status = getattr(
            evidence.verification_status,
            "value",
            evidence.verification_status,
        )
        new_status = getattr(
            payload.verification_status,
            "value",
            payload.verification_status,
        )
        evidence.verification_status = payload.verification_status
        remarks = f"Verification status changed from {previous_status} to {new_status}."
        if payload.remarks:
            remarks = f"{remarks} {payload.remarks}"

        saved_evidence = self.repo.save(evidence)
        self.repo.add_log(
            InvestigationLog(
                case_id=case_id,
                officer_id=payload.officer_id,
                action="evidence_verification_changed",
                remarks=remarks,
            )
        )
        return saved_evidence


async def store_evidence_file(
    case_id: UUID,
    file: Optional[UploadFile],
) -> tuple[Optional[str], Optional[str]]:
    """Persist an uploaded evidence file and return (file_path, sha256_checksum)."""
    if not file:
        return None, None

    content = await file.read()
    checksum = compute_sha256(content)
    filename = safe_filename(file.filename or "evidence.bin")
    target_dir = ensure_storage_subdir(settings.STORAGE_PATH, f"evidence/{case_id}")
    target_path = target_dir / filename
    target_path.write_bytes(content)
    return str(target_path), checksum
