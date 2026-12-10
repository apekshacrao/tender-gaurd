# Owner: Shared | Module: Shared
import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4


def generate_uuid() -> UUID:
    """Generate a new random UUID4."""
    return uuid4()


def utc_now() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(timezone.utc)


def compute_sha256(content: bytes) -> str:
    """Compute hex SHA-256 checksum for uploaded file bytes."""
    return hashlib.sha256(content).hexdigest()


def safe_filename(filename: str) -> str:
    """Sanitize an uploaded filename to prevent path traversal."""
    base = Path(filename).name
    return re.sub(r"[^A-Za-z0-9._-]", "_", base) or "upload.bin"


def ensure_storage_subdir(base_path: str, subdir: str) -> Path:
    """Ensure a subdirectory exists inside the configured storage root."""
    target = Path(base_path) / subdir
    target.mkdir(parents=True, exist_ok=True)
    return target
