# Owner: Chinmay | Module: Tender
from pathlib import Path


def extract_text_from_bytes(content: bytes, filename: str) -> str:
    """Extract plain text from PDF or text-based tender documents using PyMuPDF."""
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        try:
            import fitz  # PyMuPDF

            with fitz.open(stream=content, filetype="pdf") as doc:
                return "\n".join(page.get_text("text") for page in doc).strip()
        except Exception:
            return ""
    try:
        return content.decode("utf-8", errors="ignore").strip()
    except Exception:
        return ""
