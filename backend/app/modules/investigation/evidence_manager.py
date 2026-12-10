# Owner: Sushanth | Module: Investigation
from typing import Optional
from uuid import UUID

from fastapi import UploadFile

from app.core.config import settings
from app.shared.utils import compute_sha256, ensure_storage_subdir, safe_filename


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
