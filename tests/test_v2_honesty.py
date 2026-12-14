"""WI-F06 honesty gates: content-hash archive copy (A17), kill list (A9′), live payments off (A19).

ENGSPEC-014: no engineering ids on primary HTML (A6); eth1–5 stay on /about (A17).
"""

from __future__ import annotations

import re
from html import escape
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.claim_lint import lint_text
from app.i18n import LANGS as UI_LANGS, catalog
from app.main import create_app
from app.pages import render_about, render_index

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
COPY_PY = (ROOT / "app" / "copy.py").read_text(encoding="utf-8")
APP_JS = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")

LANGS = ("zh-Hant", "zh-Hans", "en", "ja")
ROUTE_TOKEN = "/api/v2/verify/signature"
ARCHIVE_RE = re.compile(r"archive|存檔|存档|雜湊|杂凑|hash", re.IGNORECASE)
BANNED_RE = re.compile(r"簽名|签名|署名|signature|proof|證明|证明", re.IGNORECASE)
STRING_RE = re.compile(r'"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'|`([^`]*)`')
HTML_TEXT_RE = re.compile(r">([^<]+)<")
ENG_ID_RE = re.compile(r"(?i:soft\s+pass)|ENGSPEC-|AI-CHECK-|\b[0-9a-f]{40}\b|(?i:kill\s+list)|不做清單")

README_OUT_OF_SCOPE = (
    "圖像或藝術作品偵測",
    "即時聊天",
    "全網監察",
    "法律核證",
    "自建發票",
    "企業席位",
    "保證認得所有商業浮水印",
    "鎖定售價",
    "校方認證或準確率認證",
)

SOURCE = {
    "source_id": "gov-1",
    "text": "The library opened in 2019.",
    "kind": "official",
    "date": "2024-05-01",
    "url": "",
}


def _string_literals(source: str) -> list[str]:
    return [next(part for part in match.groups() if part is not None) for match in STRING_RE.finditer(source)]


def _archive_banned(segments: list[str]) -> list[str]:
    return [segment for segment in segments if ARCHIVE_RE.search(segment) and BANNED_RE.search(segment)]


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app())


@pytest.mark.parametrize("lang", LANGS)
def test_a17_copy_catalog(lang):
    pack = catalog(lang)
    hits = [
        (key, value)
        for key, value in pack.items()
        if isinstance(value, str) and (ARCHIVE_RE.search(key) or ARCHIVE_RE.search(value)) and BANNED_RE.search(value)
    ]
    assert hits == [], (lang, hits)


@pytest.mark.parametrize("lang", LANGS)
def test_a17_copy_rendered_html(lang):
    for html in (render_index(lang), render_about(lang)):
        segments = HTML_TEXT_RE.findall(html) + _string_literals(html)
        assert _archive_banned(segments) == [], lang


@pytest.mark.parametrize("lang", [code for code, _name in UI_LANGS])
def test_a6_engspec014_no_soft_pass_or_eng_ids_on_primary_html(lang):
    for page in (render_index(lang), render_about(lang)):
        assert ENG_ID_RE.findall(page) == [], lang


def test_a15_10_no_soft_pass_or_eng_ids_in_use_script():
    assert ENG_ID_RE.findall(APP_JS) == []


@pytest.mark.parametrize("lang", LANGS)
def test_a17_engspec014_eth_points_stay_on_about(lang):
    pack = catalog(lang)
    page = render_about(lang)
    for index in range(1, 6):
        value = pack[f"eth{index}"]
        assert value.strip(), (lang, index)
        assert f"<li><p>{escape(value)}</p></li>" in page, (lang, index)


def test_a17_copy_source_literals():
    assert _archive_banned(_string_literals(COPY_PY)) == []
    assert _archive_banned(_string_literals(APP_JS)) == []


def test_a17_copy_readme():
    lines = [line.replace(ROUTE_TOKEN, "") for line in README.splitlines() if re.search(r"存檔|archive|雜湊", line, re.I)]
    assert any("內容雜湊存檔" in line for line in lines)
    assert [line for line in lines if BANNED_RE.search(line)] == []


def test_a17_header(client):
    response = client.post(ROUTE_TOKEN, json={"text": "The library opened in 2019.", "sources": [SOURCE]})
    assert response.status_code == 200
    disposition = response.headers["content-disposition"]
    assert "attachment" in disposition
    match = re.search(r'filename="?([^";]+)"?', disposition)
    assert match
    filename = match.group(1)
    assert not BANNED_RE.search(filename), filename
    assert filename == "ai-check-verify-archive.json" or "content-hash" in filename


@pytest.mark.parametrize("route", ("/api/v2/verify", ROUTE_TOKEN))
@pytest.mark.parametrize(
    "payload",
    (
        {"text": "   ", "sources": [SOURCE]},
        {"text": "The library opened in 2019.", "sources": [SOURCE, {**SOURCE, "text": "Opened in 2020."}]},
    ),
    ids=("empty_text", "duplicate_source_id"),
)
def test_a17_errors(client, route, payload):
    response = client.post(route, json=payload)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert isinstance(detail, dict) and detail.get("code"), detail
    for key in ("message_zh", "message_en"):
        assert detail.get(key), (key, detail)
        assert not BANNED_RE.search(detail[key]), (key, detail[key])


def test_a9_readme_out_of_scope():
    """Public README lists what the program does not offer, without internal process names."""
    for item in README_OUT_OF_SCOPE:
        assert item in README, item
    assert "### 本程式不提供" in README
    for banned in ("Soft PASS", "ENGSPEC", "ACC-NEXT-5", "Research Chief", "Path R", "AI-CHECK-IR-", "不做清單", "kill list"):
        assert banned not in README, banned
    assert lint_text(README) == []


def test_a19_live_payments_off():
    from app.quota_v2 import config

    assert config.LIVE_PAYMENTS_ENABLED is False


def test_a17_16_highlights_not_color_only_and_disclaimers_remain() -> None:
    """A17-16: a highlight name is text, not color alone. Independent-risk lines stay. No school determination."""
    page = render_index("zh-Hant")
    for testid in ("nonschool-oneliner", "bilingual-caution", "ack-modal"):
        assert f'data-testid="{testid}"' in page
    assert "不是學校的檢查結果" in page
    for banned in ("學校判定", "school determination", "這是學校的檢查結果"):
        assert banned not in page
        assert banned not in APP_JS
    paint = APP_JS[APP_JS.index("function renderPainted") : APP_JS.index("function reasonBlock")]
    assert 'className = "ai-hl"' in paint
    assert 'className = "visually-hidden"' in paint
    assert 't("hl_suspicious"' in paint
    assert 'className = "mark"' not in paint
    assert catalog("zh-Hant")["hl_suspicious"] == "可疑（來源：{source}）"
    assert lint_text(catalog("zh-Hant")["hl_suspicious"]) == []
    assert lint_text(page) == []


def test_a17_19_readme_certification_stays_off_primary_use_chrome() -> None:
    """Primary use chrome does not show an accuracy certification or a baseline commit."""
    assert "主畫面的 AI 檢查率同核對不顯示準確率認證，也不顯示基準 commit" in README
    assert "不是校方判定" in README
    page = render_index("zh-Hant")
    about = render_about("zh-Hant")
    for surface in (page, about, APP_JS):
        assert "ENGSPEC-017" not in surface
        assert ENG_ID_RE.findall(surface) == []
    assert lint_text(README) == []


def test_a17_19_replay_chrome_strings_stay_out_of_soft_pass_and_tip_sha():
    keys = ("layout_may_differ", "hl_suspicious", "replay_reasons_title")
    for lang in ("zh-Hant", "en", "zh-Hans"):
        pack = catalog(lang)
        for key in keys:
            assert pack[key].strip(), (lang, key)
            assert ENG_ID_RE.findall(pack[key]) == [], (lang, key, pack[key])
            assert lint_text(pack[key]) == [], (lang, key)
    page = render_index("zh-Hant")
    assert catalog("zh-Hant")["layout_may_differ"] == "排版可能同原本檔案唔一樣"
    assert "不是學校的檢查結果" in page
    assert ENG_ID_RE.findall(page) == []
    assert ENG_ID_RE.findall(APP_JS) == []
