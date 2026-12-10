# Owner: Chinmay | Module: Tender
from io import BytesIO
from pathlib import Path
from typing import Optional
import xml.etree.ElementTree as ET
import zipfile

import pymupdf

from app.shared.exceptions import BadRequestException

MAX_DOCUMENT_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB

ALLOWED_DOCUMENT_CONFIG: dict[str, dict[str, object]] = {
    ".pdf": {
        "canonical_mime": "application/pdf",
        "accepted_mimes": {"application/pdf", "application/x-pdf", "application/octet-stream"},
    },
    ".docx": {
        "canonical_mime": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "accepted_mimes": {
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/zip",
            "application/octet-stream",
        },
    },
}

_WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def validate_tender_document(
    filename: str,
    content: bytes,
    content_type: Optional[str] = None,
) -> tuple[str, str]:
    """Validate uploaded tender document extension, size, MIME type, and signature.

    Returns (extension, canonical_mime_type).
    """
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_DOCUMENT_CONFIG:
        raise BadRequestException(
            "Unsupported file type. Only PDF (.pdf) and Word (.docx) documents are allowed.",
            details={"filename": filename, "allowed_extensions": sorted(ALLOWED_DOCUMENT_CONFIG)},
        )

    if not content:
        raise BadRequestException("Uploaded document is empty.")

    if len(content) > MAX_DOCUMENT_SIZE_BYTES:
        raise BadRequestException(
            f"Uploaded document exceeds maximum allowed size of {MAX_DOCUMENT_SIZE_BYTES // (1024 * 1024)} MB."
        )

    config = ALLOWED_DOCUMENT_CONFIG[suffix]
    normalized_mime = (content_type or "").split(";")[0].strip().lower()
    accepted_mimes: set[str] = config["accepted_mimes"]  # type: ignore[assignment]
    if normalized_mime and normalized_mime not in accepted_mimes:
        raise BadRequestException(
            f"Invalid MIME type '{normalized_mime}' for {suffix} document."
        )

    if suffix == ".pdf" and b"%PDF-" not in content[:1024]:
        raise BadRequestException("File content does not match a valid PDF signature.")

    if suffix == ".docx":
        if not content.startswith(b"PK\x03\x04"):
            raise BadRequestException("File content does not match a valid DOCX archive signature.")
        try:
            with zipfile.ZipFile(BytesIO(content)) as archive:
                if "word/document.xml" not in archive.namelist():
                    raise BadRequestException("Invalid DOCX structure: missing word/document.xml.")
        except zipfile.BadZipFile as exc:
            raise BadRequestException("Uploaded DOCX file is corrupted or unreadable.") from exc

    return suffix, str(config["canonical_mime"])


def _extract_pdf_text(content: bytes) -> str:
    """Extract plain text from PDF bytes using PyMuPDF."""
    try:
        with pymupdf.open(stream=content, filetype="pdf") as doc:
            pages = [page.get_text("text").strip() for page in doc]
            return "\n".join(page for page in pages if page).strip()
    except Exception as exc:
        raise BadRequestException("Failed to parse PDF document; file may be corrupted.") from exc


def _extract_docx_text(content: bytes) -> str:
    """Extract paragraph text from DOCX OpenXML bytes without external dependencies."""
    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            xml_bytes = archive.read("word/document.xml")
        root = ET.fromstring(xml_bytes)
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as exc:
        raise BadRequestException("Failed to parse DOCX document; file may be corrupted.") from exc

    paragraphs: list[str] = []
    for paragraph in root.iter(f"{_WORD_NS}p"):
        parts: list[str] = []
        for elem in paragraph.iter():
            if elem.tag == f"{_WORD_NS}t" and elem.text:
                parts.append(elem.text)
            elif elem.tag == f"{_WORD_NS}tab":
                parts.append("\t")
            elif elem.tag == f"{_WORD_NS}br":
                parts.append("\n")
        line = "".join(parts).strip()
        if line:
            paragraphs.append(line)
    return "\n".join(paragraphs).strip()


def extract_text_from_bytes(content: bytes, filename: str) -> str:
    """Extract plain text from validated PDF or DOCX tender documents."""
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        return _extract_pdf_text(content)
    if suffix == ".docx":
        return _extract_docx_text(content)
    raise BadRequestException(
        "Unsupported file type. Only PDF (.pdf) and Word (.docx) documents are allowed."
    )
