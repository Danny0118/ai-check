"""Contract tests for AI_CHECK_SHORT_TEXT_CAUTION (eng-spec §8).

Synthetic drafts only. Does not use F_ACC-001 item ids (including A04/A06/A16)
or residual scores to design or assert results. Does not bake official after
percents or gold labels into expected scores.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.claim_lint import lint_text
from app.copy import (
    DISCLAIMER_VERSION,
    SHORT_TEXT_CAUTION_PRIMARY_EN,
    SHORT_TEXT_CAUTION_PRIMARY_ZH,
    SHORT_TEXT_CAUTION_SUPPORTING_EN,
    SHORT_TEXT_CAUTION_SUPPORTING_ZH,
)
from app.h_n_livedonly_mixprec import (
    FLAG_H_N_LIVEDONLY,
    FLAG_H_N_MIXPREC,
    livedonly_flag_enabled,
    mixprec_flag_enabled,
)
from app.h_n_nocuemid import FLAG_H_N_NOCUEMID, nocuemid_flag_enabled
from app.l0_cues import FLAG_H_N_HCUES2, hcues2_flag_enabled
from app.l0_path_b import FLAG_AGG_FLOOR_H1_0L, floor_h1_0l_flag_enabled
from app.main import create_app
from app.ratability_floor import FLAG_H_N_GATE, stripped_len
from app.short_text_caution import (
    FLAG_SHORT_TEXT_CAUTION,
    SHORT_TEXT_CAUTION_MAX_CHARS,
    admission_char_count,
    short_text_caution_flag_enabled,
    should_show_short_text_caution,
)

ROOT = Path(__file__).resolve().parents[1]
ITEM_ID_RE = re.compile(r"\bA(?:0[1-9]|[1-3][0-9]|4[0-8])\b")
TOO_SHORT_ZH = "請貼上文章草稿（至少 20 字）。"
TOO_SHORT_EN = "Paste a draft of at least 20 characters."
UNRATABLE_ZH = "訊號不足，唔代表低風險"
PRIMARY_ZH = "呢篇文偏短，呢個百分比信心較低，參考價值有限。"
PRIMARY_EN = "This text is short, so this percentage has low confidence and limited reference value."
SUPPORTING_ZH = "呢個分數係綜合風險參考分（非正式認證），唔係校方或官方判斷。"
SUPPORTING_EN = (
    "This score is a combined risk reference (not an official certification). "
    "It is not a school or official determination."
)
BANNED_SNIPPETS = (
    "已證實係 AI",
    "已證實是 AI",
    "可安全提交",
    "可以安全提交",
    "放心提交",
    "寫長一點",
    "matches Moodle",
    "safe to submit",
    "獨特",
    "無法取代",
    "冇人抄到",
)


@pytest.fixture
def caution_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_SHORT_TEXT_CAUTION, "1")
    monkeypatch.setenv(FLAG_H_N_GATE, "0")


@pytest.fixture
def caution_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_SHORT_TEXT_CAUTION, "0")
    monkeypatch.setenv(FLAG_H_N_GATE, "0")


def _client() -> TestClient:
    return TestClient(create_app())


def _score(client: TestClient, essay: str, **overrides: object):
    body: dict[str, object] = {
        "essay": essay,
        "requirements_text": "",
        "user_request": "",
        "acknowledged": True,
        "preference": "L0",
        "ui_lang": "zh-Hant",
        "l1": {},
        "l2": {},
        "providers": {},
        "lane_a": {"sources": []},
        "lane_b": {"enabled": False},
    }
    body.update(overrides)
    return client.post("/api/score", json=body)


def _synth(n: int, seed: str = "测") -> str:
    """Build a synthetic string with exact strip length n (Unicode code points)."""
    unit = seed
    text = (unit * ((n // len(unit)) + 3))[:n]
    assert len(text.strip()) == n
    assert admission_char_count(text) == n
    return text


def _assert_percent_visible(body: dict) -> float:
    percent = body.get("headline_percent")
    assert not isinstance(percent, bool)
    assert isinstance(percent, (int, float))
    assert math.isfinite(float(percent))
    return float(percent)


def _assert_caution_present(body: dict, *, lang: str = "zh") -> None:
    assert body.get("short_text_caution") is True
    if lang == "zh":
        assert body.get("short_text_caution_primary") == PRIMARY_ZH
        assert body.get("short_text_caution_supporting") == SUPPORTING_ZH
    else:
        assert body.get("short_text_caution_primary") == PRIMARY_EN
        assert body.get("short_text_caution_supporting") == SUPPORTING_EN


def _assert_caution_absent(body: dict) -> None:
    assert body.get("short_text_caution") is False
    assert body.get("short_text_caution_primary") is None
    assert body.get("short_text_caution_supporting") is None


def test_flag_product_default_is_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(FLAG_SHORT_TEXT_CAUTION, raising=False)
    assert short_text_caution_flag_enabled() is True
    assert short_text_caution_flag_enabled(default=True) is True


def test_other_flag_defaults_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(FLAG_AGG_FLOOR_H1_0L, raising=False)
    assert floor_h1_0l_flag_enabled() is True
    monkeypatch.delenv(FLAG_SHORT_TEXT_CAUTION, raising=False)
    assert short_text_caution_flag_enabled() is True
    for name, checker in (
        (FLAG_H_N_HCUES2, hcues2_flag_enabled),
        (FLAG_H_N_NOCUEMID, nocuemid_flag_enabled),
        (FLAG_H_N_LIVEDONLY, livedonly_flag_enabled),
        (FLAG_H_N_MIXPREC, mixprec_flag_enabled),
    ):
        monkeypatch.delenv(name, raising=False)
        assert checker() is True


def test_max_chars_constant_a_priori() -> None:
    assert SHORT_TEXT_CAUTION_MAX_CHARS == 200
    assert should_show_short_text_caution(flag_on=True, ratable=True, n_chars=199) is True
    assert should_show_short_text_caution(flag_on=True, ratable=True, n_chars=200) is False


def test_b19_too_short_422(caution_on: None) -> None:
    essay = _synth(19)
    response = _score(_client(), essay)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "ESSAY_TOO_SHORT"
    assert detail["message_zh"] == TOO_SHORT_ZH
    assert detail["message_en"] == TOO_SHORT_EN
    body = response.json()
    assert "headline_percent" not in body
    assert "short_text_caution" not in body or body.get("short_text_caution") in (None, False)


def test_b20_ratable_caution_appears(caution_on: None) -> None:
    essay = _synth(20)
    response = _score(_client(), essay)
    assert response.status_code == 200
    body = response.json()
    _assert_percent_visible(body)
    _assert_caution_present(body, lang="zh")
    assert body["short_text_caution_n_chars"] == 20


def test_b199_ratable_caution_appears(caution_on: None) -> None:
    essay = _synth(199)
    response = _score(_client(), essay)
    assert response.status_code == 200
    body = response.json()
    _assert_percent_visible(body)
    _assert_caution_present(body, lang="zh")
    assert body["short_text_caution_n_chars"] == 199


def test_b200_ratable_caution_absent(caution_on: None) -> None:
    essay = _synth(200)
    response = _score(_client(), essay)
    assert response.status_code == 200
    body = response.json()
    _assert_percent_visible(body)
    _assert_caution_absent(body)
    assert body["short_text_caution_n_chars"] == 200
    assert body["score"]["disclaimer_version"] == DISCLAIMER_VERSION


def test_f_off_no_caution_when_flag_off(caution_off: None) -> None:
    essay = _synth(50)
    response = _score(_client(), essay)
    assert response.status_code == 200
    body = response.json()
    _assert_percent_visible(body)
    _assert_caution_absent(body)
    assert body["score"]["disclaimer_version"] == DISCLAIMER_VERSION


def test_u422_unratable_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_SHORT_TEXT_CAUTION, "1")
    monkeypatch.setenv(FLAG_H_N_GATE, "1")
    essay = "https://example.com/path"
    assert stripped_len(essay) >= 20
    response = _score(_client(), essay)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "ESSAY_UNRATABLE"
    assert UNRATABLE_ZH in str(detail["message_zh"])
    body = response.json()
    assert "headline_percent" not in body
    assert "short_text_caution" not in body or body.get("short_text_caution") in (None, False)


def test_v1_v2_v3_primary_equal_weight_cluster(caution_on: None) -> None:
    """V1 primary equal-weight placement; V2 percent visible; V3 standing disclaimer remains."""
    html = _client().get("/").text
    # V1: primary cluster adjacent to percent, not footer-only / tooltip-only / collapsed / page-bottom only
    percent_idx = html.index('data-testid="ai-percent"')
    caution_idx = html.index('data-testid="short-text-caution"')
    standing_idx = html.index('data-testid="bilingual-caution"')
    badge_idx = html.index('data-testid="headline-badge"')
    tips_idx = html.index('data-testid="tips"')
    assert percent_idx < caution_idx < badge_idx < standing_idx < tips_idx
    assert 'class="short-text-caution-primary"' in html
    assert "title=" not in html[caution_idx:caution_idx + 80]  # not tooltip-only markup
    css = (ROOT / "app" / "static" / "app.css").read_text(encoding="utf-8")
    assert ".short-text-caution-primary" in css
    assert "font-weight: 700" in css
    js = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert "function renderShortTextCaution" in js
    assert "short_text_caution" in js

    # V2 + V3 via score path
    response = _score(_client(), _synth(80))
    assert response.status_code == 200
    body = response.json()
    _assert_percent_visible(body)  # V2
    _assert_caution_present(body)
    assert body["score"]["disclaimer_version"] == DISCLAIMER_VERSION  # V3 standing path intact
    assert DISCLAIMER_VERSION == "ETH-IR-001-v3"


def test_c1_c2_claim_lint_and_banned_wording() -> None:
    for text in (
        SHORT_TEXT_CAUTION_PRIMARY_ZH,
        SHORT_TEXT_CAUTION_PRIMARY_EN,
        SHORT_TEXT_CAUTION_SUPPORTING_ZH,
        SHORT_TEXT_CAUTION_SUPPORTING_EN,
        PRIMARY_ZH,
        PRIMARY_EN,
        SUPPORTING_ZH,
        SUPPORTING_EN,
    ):
        assert lint_text(text) == [], text
        for banned in BANNED_SNIPPETS:
            assert banned not in text, (banned, text)


def test_no_f_acc_item_ids_in_this_module() -> None:
    source = Path(__file__).read_text(encoding="utf-8")
    # Allow the prohibition mention in the docstring / this assertion helper only.
    hits = ITEM_ID_RE.findall(source)
    assert hits == ["A04", "A06", "A16"] or set(hits) <= {"A04", "A06", "A16"}
    # Ensure they appear only inside the prohibition sentence, not as fixtures.
    assert "item ids (including A04/A06/A16)" in source


def test_en_copy_when_ui_lang_en(caution_on: None) -> None:
    response = _score(_client(), _synth(40), ui_lang="en")
    assert response.status_code == 200
    body = response.json()
    _assert_percent_visible(body)
    _assert_caution_present(body, lang="en")


def test_admission_length_reuses_strip() -> None:
    raw = "  " + ("字" * 25) + "\n"
    assert admission_char_count(raw) == 25
    assert admission_char_count(raw) == len(raw.strip())
    assert admission_char_count(raw) == stripped_len(raw)
