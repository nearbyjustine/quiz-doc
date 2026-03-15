import hashlib
from pathlib import Path


def extract_text(file_path: str) -> str:
    """Extract raw text from a PDF or DOCX file, preserving reading order."""
    path = Path(file_path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _extract_pdf(file_path)
    elif suffix == ".docx":
        return _extract_docx(file_path)
    else:
        raise ValueError(f"Unsupported file type: {suffix!r}. Only PDF and DOCX are supported.")


def _extract_pdf(file_path: str) -> str:
    import fitz  # PyMuPDF

    parts = []
    with fitz.open(file_path) as doc:
        for page in doc:
            page_text = page.get_text("text")
            if page_text.strip():   # skip image-only / blank pages
                parts.append(page_text)
    return "\n".join(parts)


def _extract_docx(file_path: str) -> str:
    from docx import Document

    doc = Document(file_path)
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    return "\n".join(paragraphs)


def compute_sha256(file_path: str) -> str:
    """Return hex SHA-256 digest of a file."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65_536), b""):
            h.update(chunk)
    return h.hexdigest()
