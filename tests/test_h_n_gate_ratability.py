"""Unit and contract tests for the H-N-GATE published ratability floor.

Synthetic text only. This file does not bake F_ACC-001 item ids, fixture
essays, gold labels, or after-percents into app/ or into expected scores.
Existing L0, Path B, honesty, claim-lint, disclaimer, and pin tests are
not relaxed here and must still be collected separately.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.ratability_floor import (
    FLAG_H_N_GATE,
    meets_published_ratability_floor,
    sentence_like_units,
    stripped_len,
    token_count,
)

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "app"
ITEM_ID_RE = re.compile(r"\bA(?:0[1-9]|[1-3][0-9]|4[0-8])\b")
UNRATABLE_ZH = "訊號不足，唔代表低風險"


@pytest.fixture
def flag_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_H_N_GATE, "1")


@pytest.fixture
def flag_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_H_N_GATE, "0")


def _client() -> TestClient:
    return TestClient(create_app())


def _score(client: TestClient, essay: str, **overrides: object) -> object:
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


def _error_detail(response: object) -> dict[str, object]:
    payload = response.json()
    detail = payload.get("detail")
    assert isinstance(detail, dict)
    return detail


def _assert_unratable(response: object) -> None:
    assert response.status_code == 422
    detail = _error_detail(response)
    assert detail["code"] == "ESSAY_UNRATABLE"
    assert UNRATABLE_ZH in str(detail["message_zh"])
    body = response.json()
    assert "headline_percent" not in body
    assert detail.get("headline_percent") is None


def _assert_too_short(response: object) -> None:
    assert response.status_code == 422
    detail = _error_detail(response)
    assert detail["code"] == "ESSAY_TOO_SHORT"
    assert detail["message_zh"] == "請貼上文章草稿（至少 20 字）。"
    assert detail["message_en"] == "Paste a draft of at least 20 characters."
    assert "headline_percent" not in response.json()


def _assert_scored(response: object) -> float:
    assert response.status_code == 200
    body = response.json()
    percent = body.get("headline_percent")
    assert not isinstance(percent, bool)
    assert isinstance(percent, (int, float))
    return float(percent)


# --- §10.1.1 non-prose / URL-only ---

URL_HTTPS = "https://example.com/path"
URL_WWW = "www.example.org/path"
PROSE_WITH_URL = (
    "The opening paragraph states a concrete claim about the riverbank. "
    "A cited page lives at https://example.com/path in the middle of the draft. "
    "The closing paragraph returns to the same riverbank and names the ferry."
)


def test_url_only_https_is_unratable_when_flag_on(flag_on: None) -> None:
    assert stripped_len(URL_HTTPS) >= 20
    response = _score(_client(), URL_HTTPS)
    _assert_unratable(response)


def test_url_only_www_is_unratable_when_flag_on(flag_on: None) -> None:
    assert stripped_len(URL_WWW) >= 20
    response = _score(_client(), URL_WWW)
    _assert_unratable(response)


def test_prose_with_embedded_url_is_scored_when_flag_on(flag_on: None) -> None:
    assert sentence_like_units(PROSE_WITH_URL) >= 3
    _assert_scored(_score(_client(), PROSE_WITH_URL))


# --- §10.1.2 punctuation-only ---

@pytest.mark.parametrize("text", ("...", "！！？", "   ", "!!! ???"))
def test_punctuation_or_blank_is_refused_when_flag_on(flag_on: None, text: str) -> None:
    response = _score(_client(), text)
    if stripped_len(text) < 20:
        _assert_too_short(response)
    else:
        _assert_unratable(response)


# --- §10.1.3 short stripped ---

SHORT_EN_19 = "abcdefghijklmnopqrs"
SHORT_ZH_19 = "一二三四五六七八九十一二三四五六七八九"
RATABLE_20 = "Hello. Hello. There."


def test_nineteen_english_chars_too_short_flag_on(flag_on: None) -> None:
    assert stripped_len(SHORT_EN_19) == 19
    _assert_too_short(_score(_client(), SHORT_EN_19))


def test_nineteen_english_chars_too_short_flag_off(flag_off: None) -> None:
    _assert_too_short(_score(_client(), SHORT_EN_19))


def test_nineteen_chinese_chars_too_short_flag_on(flag_on: None) -> None:
    assert stripped_len(SHORT_ZH_19) == 19
    _assert_too_short(_score(_client(), SHORT_ZH_19))


def test_nineteen_chinese_chars_too_short_flag_off(flag_off: None) -> None:
    _assert_too_short(_score(_client(), SHORT_ZH_19))


def test_twenty_char_ratable_combination_is_not_too_short(flag_on: None) -> None:
    assert stripped_len(RATABLE_20) == 20
    assert sentence_like_units(RATABLE_20) >= 3
    assert not meets_published_ratability_floor(RATABLE_20)
    _assert_scored(_score(_client(), RATABLE_20))


# --- §10.1.4 conjunction: units<3 and tokens<80, but well over 20 chars ---

CONJUNCTIVE_FRAGMENT = (
    "This first clause is already far longer than twenty characters. "
    "The second clause stays a fragment."
)


def test_conjunctive_fragment_is_unratable_when_flag_on(flag_on: None) -> None:
    length = stripped_len(CONJUNCTIVE_FRAGMENT)
    units = sentence_like_units(CONJUNCTIVE_FRAGMENT)
    tokens = token_count(CONJUNCTIVE_FRAGMENT)
    assert 90 <= length <= 100
    assert units < 3
    assert tokens < 80
    assert meets_published_ratability_floor(CONJUNCTIVE_FRAGMENT)
    _assert_unratable(_score(_client(), CONJUNCTIVE_FRAGMENT))


# --- §10.1.5 anti-fitted 95-119 gap ---

GAP_UNITS_GE3 = (
    "One short claim is already complete. Two keep the unit count honest. "
    "Three finish the set here."
)
GAP_UNITS_EQ2 = (
    "The first sentence sits inside the length gap very carefully. "
    "The second sentence stays a fragment."
)
LONG_FEW_TOKENS = "word. " * 5 + "word " * 72
LONG_ONE_UNIT = "token " * 79 + "token"


def test_gap_text_with_three_units_is_scored(flag_on: None) -> None:
    length = stripped_len(GAP_UNITS_GE3)
    assert 95 <= length <= 119
    assert sentence_like_units(GAP_UNITS_GE3) >= 3
    assert not meets_published_ratability_floor(GAP_UNITS_GE3)
    _assert_scored(_score(_client(), GAP_UNITS_GE3))


def test_gap_text_with_two_units_is_unratable(flag_on: None) -> None:
    length = stripped_len(GAP_UNITS_EQ2)
    assert 95 <= length <= 119
    assert sentence_like_units(GAP_UNITS_EQ2) == 2
    assert token_count(GAP_UNITS_EQ2) < 80
    _assert_unratable(_score(_client(), GAP_UNITS_EQ2))


def test_long_text_with_enough_units_and_79_or_fewer_tokens_is_scored(flag_on: None) -> None:
    text = LONG_FEW_TOKENS.strip()
    assert stripped_len(text) >= 120
    assert sentence_like_units(text) >= 5
    assert 77 <= token_count(text) <= 79
    assert not meets_published_ratability_floor(text)
    _assert_scored(_score(_client(), text))


def test_eighty_tokens_without_terminators_is_scored(flag_on: None) -> None:
    text = LONG_ONE_UNIT.strip()
    assert sentence_like_units(text) == 1
    assert token_count(text) >= 80
    assert not meets_published_ratability_floor(text)
    _assert_scored(_score(_client(), text))


# --- §10.1.6 ratable prose regression; flag on matches flag off ---

EN_RATABLE = (
    "The kitchen window fogged while the kettle started to click. "
    "A neighbour waved from the alley and left a bag of plums by the step. "
    "I wrote the time in the margin, then wiped the glass with a sleeve."
)
ZH_RATABLE = (
    "今朝廚房窗上起咗霧，水壺開始發出聲響。"
    "隔籬鄰居喺巷口揮手，又將一袋布冧放喺門階。"
    "我喺頁邊寫低時間，再用衣袖抹乾玻璃。"
)


def test_english_ratable_prose_scores_the_same_with_flag_on_or_off() -> None:
    off = os.environ.get(FLAG_H_N_GATE)
    try:
        os.environ[FLAG_H_N_GATE] = "0"
        closed = _assert_scored(_score(_client(), EN_RATABLE))
        os.environ[FLAG_H_N_GATE] = "1"
        opened = _assert_scored(_score(_client(), EN_RATABLE))
    finally:
        if off is None:
            os.environ.pop(FLAG_H_N_GATE, None)
        else:
            os.environ[FLAG_H_N_GATE] = off
    assert opened == closed


def test_chinese_ratable_prose_scores_the_same_with_flag_on_or_off() -> None:
    off = os.environ.get(FLAG_H_N_GATE)
    try:
        os.environ[FLAG_H_N_GATE] = "0"
        closed = _assert_scored(_score(_client(), ZH_RATABLE))
        os.environ[FLAG_H_N_GATE] = "1"
        opened = _assert_scored(_score(_client(), ZH_RATABLE))
    finally:
        if off is None:
            os.environ.pop(FLAG_H_N_GATE, None)
        else:
            os.environ[FLAG_H_N_GATE] = off
    assert opened == closed


# --- §10.1.7 flag rollback ---

def test_conjunctive_fragment_is_scored_when_flag_off(flag_off: None) -> None:
    _assert_scored(_score(_client(), CONJUNCTIVE_FRAGMENT))


def test_conjunctive_fragment_is_unratable_when_flag_on_rollback_pair(flag_on: None) -> None:
    _assert_unratable(_score(_client(), CONJUNCTIVE_FRAGMENT))


# --- §10.1.8 copy lock ---

def test_unratable_message_contains_locked_phrase(flag_on: None) -> None:
    detail = _error_detail(_score(_client(), URL_HTTPS))
    assert UNRATABLE_ZH in str(detail["message_zh"])


def test_flag_defaults_to_on_when_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(FLAG_H_N_GATE, raising=False)
    _assert_unratable(_score(_client(), URL_HTTPS))


# --- §10.1.9 no item-id branches or fixture essays in app/ ---

# Product branch keys only. Pre-existing work-item labels such as "A17-02"
# in app/copy.py are not F_ACC-001 item ids.
_BRANCH_KEY_RE = re.compile(
    r"""(?:==|!=)\s*['"]A(?:0[1-9]|[1-3][0-9]|4[0-8])['"]|['"]A(?:0[1-9]|[1-3][0-9]|4[0-8])['"]\s*:"""
)


def test_app_has_no_fixture_item_ids() -> None:
    floor = (APP_DIR / "ratability_floor.py").read_text(encoding="utf-8")
    assert ITEM_ID_RE.search(floor) is None
    for path in sorted(APP_DIR.rglob("*.py")):
        if path.name == "__pycache__" or not path.is_file():
            continue
        source = path.read_text(encoding="utf-8")
        assert _BRANCH_KEY_RE.search(source) is None, f"item-id branch key in {path}"


# Tokenizer meaning checks on synthetic public examples (not fixture essays).

def test_tokenizer_meaning_on_public_examples() -> None:
    from app.ratability_floor import tokens

    assert stripped_len("  hi\n") == 2
    assert sentence_like_units("") == 0
    assert sentence_like_units("   ") == 0
    assert sentence_like_units("Hello world") == 1
    assert sentence_like_units("Hello. World!") == 2
    assert sentence_like_units("Hello...") == 1
    assert sentence_like_units("...") == 0
    assert sentence_like_units("！！？") == 0
    assert token_count("Hello, world!") == 2
    assert tokens("Hello世界world") == ["Hello", "世", "界", "world"]
    assert token_count("OK") == 1
