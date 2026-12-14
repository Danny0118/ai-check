"""Assignment-rules intake. Tips stay closed until this gate passes.

Word and PowerPoint are not accepted here. Essay upload uses app.extract.
"""

from __future__ import annotations

from pathlib import Path

from app.extract import MAX_UPLOAD_BYTES, ExtractError, extract_pdf_text

MIN_CHARS = 40
ALLOWED_SUFFIXES = {".txt", ".md", ".pdf"}


def normalize_requirements(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def requirements_ok(text: str) -> bool:
    return len(normalize_requirements(text)) >= MIN_CHARS


def extract_upload(filename: str, data: bytes) -> str:
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("FILE_TOO_LARGE")
    suffix = Path(filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise ValueError("UNSUPPORTED_TYPE")
    if suffix == ".pdf":
        try:
            return extract_pdf_text(data)
        except ExtractError as exc:
            raise ValueError("PDF_EXTRACT_FAILED") from exc
    return data.decode("utf-8", errors="replace")
