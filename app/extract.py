"""Server-side plain-text extract for essay files.

One primary path, free libraries only: pypdf, python-docx, python-pptx.
Legacy .doc and .ppt fail closed. Extracted text is untrusted user data.
"""

from __future__ import annotations

import zipfile
from io import BytesIO
from pathlib import Path

from docx import Document
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pypdf import PdfReader

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
_OFFICE_MAX_MEMBERS = 200
_OFFICE_MAX_UNPACKED = 20 * 1024 * 1024
ESSAY_SUFFIXES = frozenset({".pdf", ".doc", ".docx", ".ppt", ".pptx", ".txt", ".md"})


class ExtractError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def extract_pdf_text(data: bytes) -> str:
    if not data.startswith(b"%PDF"):
        raise ExtractError("EXTRACT_FAILED")
    try:
        reader = PdfReader(BytesIO(data))
        pages = [(page.extract_text() or "") for page in reader.pages]
    except Exception as exc:  # pypdf raises a wide family of parse errors
        raise ExtractError("EXTRACT_FAILED") from exc
    return "\n".join(pages).strip()


def _assert_office_package(data: bytes) -> None:
    """Reject path tricks and packages that would expand far past the upload cap."""
    if not data.startswith(b"PK"):
        raise ExtractError("EXTRACT_FAILED")
    try:
        with zipfile.ZipFile(BytesIO(data)) as package:
            infos = package.infolist()
    except zipfile.BadZipFile as exc:
        raise ExtractError("EXTRACT_FAILED") from exc
    if len(infos) > _OFFICE_MAX_MEMBERS:
        raise ExtractError("FILE_TOO_LARGE")
    total = 0
    for info in infos:
        parts = Path(info.filename).parts
        if info.filename.startswith(("/", "\\")) or ".." in parts:
            raise ExtractError("EXTRACT_FAILED")
        total += info.file_size
        if total > _OFFICE_MAX_UNPACKED:
            raise ExtractError("FILE_TOO_LARGE")


def extract_docx_text(data: bytes) -> str:
    _assert_office_package(data)
    try:
        document = Document(BytesIO(data))
    except Exception as exc:  # bad zip, truncated package, unreadable XML
        raise ExtractError("EXTRACT_FAILED") from exc
    parts: list[str] = []
    for paragraph in document.paragraphs:
        line = paragraph.text.strip()
        if line:
            parts.append(line)
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                line = cell.text.strip()
                if line:
                    parts.append(line)
    return "\n".join(parts).strip()


def _pptx_shape_lines(shape: object) -> list[str]:
    lines: list[str] = []
    if getattr(shape, "shape_type", None) == MSO_SHAPE_TYPE.GROUP:
        for child in shape.shapes:
            lines.extend(_pptx_shape_lines(child))
        return lines
    if getattr(shape, "has_table", False):
        for row in shape.table.rows:
            for cell in row.cells:
                line = cell.text.strip()
                if line:
                    lines.append(line)
        return lines
    if getattr(shape, "has_text_frame", False):
        for paragraph in shape.text_frame.paragraphs:
            line = paragraph.text.strip()
            if line:
                lines.append(line)
    return lines


def extract_pptx_text(data: bytes) -> str:
    _assert_office_package(data)
    try:
        presentation = Presentation(BytesIO(data))
    except Exception as exc:  # bad zip or unreadable slide XML
        raise ExtractError("EXTRACT_FAILED") from exc
    parts: list[str] = []
    for slide in presentation.slides:
        for shape in slide.shapes:
            parts.extend(_pptx_shape_lines(shape))
    return "\n".join(parts).strip()


def extract_essay_file(filename: str, data: bytes) -> str:
    """Return non-empty plain text or raise ExtractError. Never returns blank."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise ExtractError("FILE_TOO_LARGE")
    suffix = Path(filename or "").suffix.lower()
    if suffix not in ESSAY_SUFFIXES:
        raise ExtractError("UNSUPPORTED_TYPE")
    if suffix == ".doc":
        raise ExtractError("UNSUPPORTED_LEGACY_DOC")
    if suffix == ".ppt":
        raise ExtractError("UNSUPPORTED_LEGACY_PPT")
    if suffix == ".pdf":
        text = extract_pdf_text(data)
    elif suffix == ".docx":
        text = extract_docx_text(data)
    elif suffix == ".pptx":
        text = extract_pptx_text(data)
    elif suffix in {".txt", ".md"}:
        text = data.decode("utf-8", errors="replace")
    else:
        raise ExtractError("UNSUPPORTED_TYPE")
    if not text.strip():
        raise ExtractError("EXTRACT_EMPTY")
    return text.strip()
