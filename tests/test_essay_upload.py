"""Essay file intake. Empty or unsupported files do not become a score."""

from __future__ import annotations

import zipfile
from io import BytesIO
from pathlib import Path

from docx import Document
from fastapi.testclient import TestClient
from fpdf import FPDF
from pptx import Presentation

from app.i18n import LANGS, catalog
from app.main import create_app

ROOT = Path(__file__).resolve().parents[1]


def _client() -> TestClient:
    return TestClient(create_app())


def _pdf(text: str) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.multi_cell(0, 8, text)
    return bytes(pdf.output())


def _docx(text: str) -> bytes:
    document = Document()
    document.add_paragraph(text)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _pptx(title: str, body: str) -> bytes:
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[1])
    slide.shapes.title.text = title
    slide.placeholders[1].text = body
    buffer = BytesIO()
    presentation.save(buffer)
    return buffer.getvalue()


def test_index_offers_essay_office_upload() -> None:
    html = _client().get("/").text
    essay_tag = html.split('id="essay-file"', 1)[1].split(">", 1)[0]
    assert 'data-testid="essay-file"' in html
    assert "multiple" in essay_tag
    assert ".txt" in essay_tag
    assert ".md" in essay_tag
    assert "text/plain" in essay_tag
    assert "text/markdown" in essay_tag
    assert ".markdown" not in essay_tag
    assert ".pdf" in essay_tag and ".docx" in essay_tag and ".pptx" in essay_tag
    assert "multiple" in html.split('id="rules-file"', 1)[1].split(">", 1)[0]
    assert 'data-testid="essay-chips"' in html
    assert 'data-testid="rules-chips"' in html
    assert "上傳 .txt／.md／PDF／Word／PowerPoint" in html
    assert len(LANGS) == 20
    for code, _name in LANGS:
        label = catalog(code)["upload_essay"]
        assert ".txt" in label and ".md" in label, code
    assert "1997–2003" in html
    assert "不會貼進框內" not in html
    assert "essay-file-clear" not in html
    script = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert "essay.value = data.text" not in script
    assert "rules.value = data.text" not in script
    assert "essayAttachments" in script
    assert "rulesAttachments" in script
    assert "MAX_ATTACHMENTS = 8" in script
    assert "MAX_JOINED_CHARS = 100000" in script
    assert '.join("\\n\\n")' in script


def test_essay_pdf_docx_and_pptx_fill_text() -> None:
    client = _client()
    sentence = "The lab notebook stayed open on the bench after the heater clicked off."
    pdf = client.post("/api/essay/extract", files={"file": ("notes.pdf", _pdf(sentence), "application/pdf")})
    assert pdf.status_code == 200
    assert sentence in pdf.json()["text"]
    docx = client.post(
        "/api/essay/extract",
        files={"file": ("notes.docx", _docx(sentence), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert docx.status_code == 200
    assert sentence in docx.json()["text"]
    pptx = client.post(
        "/api/essay/extract",
        files={"file": ("notes.pptx", _pptx("Lab", sentence), "application/vnd.openxmlformats-officedocument.presentationml.presentation")},
    )
    assert pptx.status_code == 200
    assert sentence in pptx.json()["text"]
    assert "score" not in pdf.json()


def test_office_package_with_too_many_members_is_refused() -> None:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as package:
        for index in range(201):
            package.writestr(f"word/part{index}.xml", b"<p/>")
    response = _client().post(
        "/api/essay/extract",
        files={"file": ("notes.docx", buffer.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "FILE_TOO_LARGE"


def test_legacy_doc_and_ppt_fail_closed() -> None:
    client = _client()
    doc = client.post("/api/essay/extract", files={"file": ("old.doc", b"not a real document", "application/msword")})
    assert doc.status_code == 415
    assert doc.json()["detail"]["code"] == "UNSUPPORTED_LEGACY_DOC"
    ppt = client.post("/api/essay/extract", files={"file": ("old.ppt", b"not a real deck", "application/vnd.ms-powerpoint")})
    assert ppt.status_code == 415
    assert ppt.json()["detail"]["code"] == "UNSUPPORTED_LEGACY_PPT"


def test_empty_and_unsupported_essay_files_do_not_return_text() -> None:
    client = _client()
    empty = Document()
    buffer = BytesIO()
    empty.save(buffer)
    blank = client.post(
        "/api/essay/extract",
        files={"file": ("blank.docx", buffer.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert blank.status_code == 422
    assert blank.json()["detail"]["code"] == "EXTRACT_EMPTY"
    huge = client.post("/api/essay/extract", files={"file": ("big.docx", b"x" * (5 * 1024 * 1024 + 1), "application/octet-stream")})
    assert huge.status_code == 413
    assert huge.json()["detail"]["code"] == "FILE_TOO_LARGE"
    for name, mime in (
        ("notes.rtf", "application/rtf"),
        ("notes.html", "text/html"),
        ("notes", "application/octet-stream"),
        ("notes.markdown", "text/markdown"),
    ):
        wrong = client.post("/api/essay/extract", files={"file": (name, b"hello draft", mime)})
        assert wrong.status_code == 415, name
        assert wrong.json()["detail"]["code"] == "UNSUPPORTED_TYPE"


def test_plain_txt_and_md_extract() -> None:
    client = _client()
    txt = client.post("/api/essay/extract", files={"file": ("notes.txt", b"hello draft", "text/plain")})
    assert txt.status_code == 200
    body = txt.json()
    assert "hello draft" in body["text"]
    assert body["chars"] > 0
    md = client.post(
        "/api/essay/extract",
        files={"file": ("notes.md", "# Heading\n\nA paragraph.".encode(), "text/markdown")},
    )
    assert md.status_code == 200
    md_body = md.json()
    assert "Heading" in md_body["text"]
    assert md_body["chars"] > 0


def test_whitespace_txt_is_extract_empty() -> None:
    response = _client().post("/api/essay/extract", files={"file": ("blank.txt", b"   \n\t", "text/plain")})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "EXTRACT_EMPTY"


def test_oversized_plain_txt_and_md_are_too_large() -> None:
    client = _client()
    payload = b"x" * (5 * 1024 * 1024 + 1)
    for name in ("big.txt", "big.md"):
        response = client.post("/api/essay/extract", files={"file": (name, payload, "application/octet-stream")})
        assert response.status_code == 413, name
        assert response.json()["detail"]["code"] == "FILE_TOO_LARGE"
