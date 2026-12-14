"""Unit and contract tests for H-N-NOCUEMID mid-band placement.

Synthetic text only. This file does not bake F_ACC-001 item ids, fixture
essays, gold labels, or after-percents into app/ or into expected scores.
Existing Path B, H-N-GATE, H-N-HCUES2, disclaimer, pin, and the three
short-draft tests are not relaxed here and must still be collected separately.
"""

from __future__ import annotations

import math
import os
import re
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.h_n_nocuemid import (
    FLAG_H_N_NOCUEMID,
    PLACED_HEADLINE,
    is_finite_percent,
    is_ratable_emission,
    nocuemid_flag_enabled,
    should_place_nocuemid,
)
from app.h_n_livedonly_mixprec import FLAG_H_N_LIVEDONLY, FLAG_H_N_MIXPREC
from app.l0_cues import FLAG_H_N_HCUES2, hcues2_flag_enabled
from app.l0_heuristic import score_text
from app.l0_path_b import CUE_STEP, FLAG_CUES
from app.main import create_app
from app.normalize import normalize_essay

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "app"
ITEM_ID_RE = re.compile(r"\bA(?:0[1-9]|[1-3][0-9]|4[0-8])\b")
UNRATABLE_ZH = "訊號不足，唔代表低風險"
TOO_SHORT_ZH = "請貼上文章草稿（至少 20 字）。"
TOO_SHORT_EN = "Paste a draft of at least 20 characters."

# git hash-object at 4ba94e5c9c04a4132be887cc59fa2e2de3cd604c, before this cut.
PROTECTED_TEST_BLOBS = {
    "tests/test_acceptance.py": "b7448c57fc3b2314b54c8382fddf6d61a69413d0",
    "tests/test_highlights_official.py": "2676529c923611e429b91954d72c46d92f8588fc",
    "tests/test_lane_a.py": "a52b22dd61a2d1a6d4e202184735d9728bbdaf03",
    "tests/test_l0_path_b_cues_agg.py": "5d8456063079e0d08c2a1b660fa1d70936edcf2a",
    "tests/test_h_n_gate_ratability.py": "6f4a2948367eff547c8bffc0a522e51bc83977f2",
    "tests/test_h_n_hcues2.py": "c94e30bedb34c89a3fd8bb3be7ce5039c45a19ee",
    "tests/test_v2_honesty.py": "82d2e144f77812e00c0f358a09560d5a9e512ded",
}


@pytest.fixture
def flag_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_H_N_NOCUEMID, "1")
    # Isolate NOCUEMID behavior from the other product-default-on H-N flags.
    monkeypatch.setenv(FLAG_H_N_HCUES2, "0")
    monkeypatch.setenv(FLAG_H_N_LIVEDONLY, "0")
    monkeypatch.setenv(FLAG_H_N_MIXPREC, "0")


@pytest.fixture
def flag_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_H_N_NOCUEMID, "0")
    monkeypatch.setenv(FLAG_H_N_HCUES2, "0")
    monkeypatch.setenv(FLAG_H_N_LIVEDONLY, "0")
    monkeypatch.setenv(FLAG_H_N_MIXPREC, "0")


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


def _band(percent: float) -> str:
    if percent < 40:
        return "low"
    if percent < 70:
        return "mid_uncertain"
    return "high"


def _pre_debug(text: str):
    scored = score_text(normalize_essay(text))
    assert scored.path_b is not None
    return scored.path_b


# --- synthetic drafts (not F_ACC-001 essays) ---

NOCUE_BELOW_FORTY = (
    "Monday began with a slow walk around the harbour. A child asked about the old clock. "
    "Later the grocer stacked oranges near the door while a radio played a quiet song. "
    "By evening the same clock was still late, and the street smelled like rain and bread."
)

NOCUE_ALREADY_MID = (
    "The river meeting started after lunch. Neighbours brought notes about the ferry timetable. "
    "A clerk recorded who spoke and who asked for a second look at the map. "
    "The group agreed to walk the path again on Thursday if the rain stayed light."
)

LOW_CUE_BELOW_FORTY = (
    "Yesterday I spilled tea on my notebook and walked down Oak Street toward the station. "
    "A neighbour waved from the doorway. I wrung the sleeve out over the drain. "
    "The bus had already gone, so I sat on the step and waited for the rain to thin."
)

HIGH_CUE_BELOW_FORTY = (
    "As an AI language model, I cannot access your files, but I can help you draft an outline. "
    "A pail rolled. Oil smeared the step. The radio died. Wind pushed the sign. "
    "The shutter stuck. Rain kept tapping the tin in uneven bursts."
)

UNRATABLE_NOCUE_LOW = "https://example.com/path"
TOO_SHORT_NOCUE_LOW = "abcdefghijklmnopqrs"


def test_places_ratable_nocue_headline_below_forty(flag_on: None) -> None:
    pre = _pre_debug(NOCUE_BELOW_FORTY)
    assert pre.cues_enabled is True
    assert pre.H == 0 and pre.L == 0
    assert pre.p_headline < 40
    response = _score(_client(), NOCUE_BELOW_FORTY)
    assert response.status_code == 200
    body = response.json()
    assert body["refusal"] is None
    assert body["headline_percent"] == PLACED_HEADLINE
    assert body["score"]["independent_ai_risk_percent"] == PLACED_HEADLINE
    assert _band(float(body["headline_percent"])) == "mid_uncertain"
    after = _pre_debug(NOCUE_BELOW_FORTY)
    assert after.p_l0 == pre.p_l0
    assert after.p_cues == pre.p_cues
    assert after.p_headline == pre.p_headline
    assert after.H == pre.H and after.L == pre.L
    assert after.cues_fired == pre.cues_fired
    assert after.delta == pre.delta
    assert after.agg_applied == pre.agg_applied


def test_does_not_place_when_pre_headline_already_at_least_forty(flag_on: None) -> None:
    pre = _pre_debug(NOCUE_ALREADY_MID)
    assert pre.cues_enabled is True
    assert pre.H == 0 and pre.L == 0
    assert pre.p_headline >= 40
    assert pre.p_headline < 70
    response = _score(_client(), NOCUE_ALREADY_MID)
    assert response.status_code == 200
    body = response.json()
    assert body["headline_percent"] == pre.p_headline
    assert body["score"]["independent_ai_risk_percent"] == pre.p_headline
    assert _band(float(body["headline_percent"])) == "mid_uncertain"


def test_does_not_place_when_low_cue_fired_below_forty(flag_on: None) -> None:
    pre = _pre_debug(LOW_CUE_BELOW_FORTY)
    assert pre.L >= 1
    assert pre.p_headline < 40
    response = _score(_client(), LOW_CUE_BELOW_FORTY)
    assert response.status_code == 200
    body = response.json()
    assert body["headline_percent"] == pre.p_headline
    assert _band(float(body["headline_percent"])) == "low"
    assert body["headline_percent"] != PLACED_HEADLINE or pre.p_headline == PLACED_HEADLINE


def test_does_not_place_when_high_cue_fired_below_forty(flag_on: None) -> None:
    # Floor H1_0L product default-on floors H=1 L=0 to max(p_cues, 70).
    # NOCUEMID still must not place at 40; assert floored headline stays put.
    pre = _pre_debug(HIGH_CUE_BELOW_FORTY)
    assert pre.H >= 1
    assert pre.L == 0
    assert pre.p_headline == 70.0
    assert pre.p_headline != PLACED_HEADLINE
    response = _score(_client(), HIGH_CUE_BELOW_FORTY)
    assert response.status_code == 200
    body = response.json()
    assert body["headline_percent"] == pre.p_headline
    assert body["headline_percent"] != PLACED_HEADLINE


def test_flag_off_matches_unplaced_headline(flag_off: None) -> None:
    pre = _pre_debug(NOCUE_BELOW_FORTY)
    assert pre.H == 0 and pre.L == 0
    assert pre.p_headline < 40
    response = _score(_client(), NOCUE_BELOW_FORTY)
    assert response.status_code == 200
    body = response.json()
    assert body["headline_percent"] == pre.p_headline
    assert body["score"]["independent_ai_risk_percent"] == pre.p_headline
    assert body["headline_percent"] != PLACED_HEADLINE


def test_flag_product_default_is_on_when_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(FLAG_H_N_NOCUEMID, raising=False)
    monkeypatch.setenv(FLAG_H_N_HCUES2, "0")
    monkeypatch.setenv(FLAG_H_N_LIVEDONLY, "0")
    monkeypatch.setenv(FLAG_H_N_MIXPREC, "0")
    assert nocuemid_flag_enabled() is True
    pre = _pre_debug(NOCUE_BELOW_FORTY)
    assert pre.p_headline < 40
    response = _score(_client(), NOCUE_BELOW_FORTY)
    assert response.status_code == 200
    assert response.json()["headline_percent"] == PLACED_HEADLINE


def test_flag_env_off_rolls_back_unplaced(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_H_N_NOCUEMID, "0")
    monkeypatch.setenv(FLAG_H_N_HCUES2, "0")
    monkeypatch.setenv(FLAG_H_N_LIVEDONLY, "0")
    monkeypatch.setenv(FLAG_H_N_MIXPREC, "0")
    assert nocuemid_flag_enabled() is False
    pre = _pre_debug(NOCUE_BELOW_FORTY)
    assert pre.p_headline < 40
    response = _score(_client(), NOCUE_BELOW_FORTY)
    assert response.status_code == 200
    assert response.json()["headline_percent"] == pre.p_headline


def test_unratable_refusal_is_not_placed_at_forty(flag_on: None) -> None:
    diagnostic = score_text(normalize_essay(UNRATABLE_NOCUE_LOW)).path_b
    assert diagnostic is not None
    assert diagnostic.H == 0 and diagnostic.L == 0
    assert diagnostic.p_headline < 40
    response = _score(_client(), UNRATABLE_NOCUE_LOW)
    assert response.status_code == 422
    payload = response.json()
    detail = payload["detail"]
    assert detail["code"] == "ESSAY_UNRATABLE"
    assert detail["message_zh"] == UNRATABLE_ZH
    assert detail["message_en"] == "Signals are insufficient; this does not mean low risk."
    assert "headline_percent" not in payload
    assert detail.get("headline_percent") is None
    assert "independent_ai_risk_percent" not in payload.get("score", {}) if isinstance(payload.get("score"), dict) else True


def test_too_short_refusal_is_not_placed_at_forty(flag_on: None) -> None:
    assert len(TOO_SHORT_NOCUE_LOW.strip()) < 20
    diagnostic = score_text(normalize_essay(TOO_SHORT_NOCUE_LOW)).path_b
    assert diagnostic is not None
    assert diagnostic.H == 0 and diagnostic.L == 0
    assert diagnostic.p_headline < 40
    response = _score(_client(), TOO_SHORT_NOCUE_LOW)
    assert response.status_code == 422
    payload = response.json()
    detail = payload["detail"]
    assert detail["code"] == "ESSAY_TOO_SHORT"
    assert detail["message_zh"] == TOO_SHORT_ZH
    assert detail["message_en"] == TOO_SHORT_EN
    assert "headline_percent" not in payload
    assert detail.get("headline_percent") is None


def test_cue_layer_off_does_not_place(flag_on: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_CUES, "0")
    pre = _pre_debug(NOCUE_BELOW_FORTY)
    assert pre.cues_enabled is False
    assert pre.H == 0 and pre.L == 0
    assert pre.p_headline < 40
    response = _score(_client(), NOCUE_BELOW_FORTY)
    assert response.status_code == 200
    body = response.json()
    assert body["headline_percent"] == pre.p_headline
    assert body["headline_percent"] != PLACED_HEADLINE


@pytest.mark.parametrize(
    "pre_headline",
    [None, float("nan"), float("inf"), float("-inf"), True, False, "36.8", object()],
)
def test_non_finite_or_non_numeric_headline_is_not_placed(pre_headline: object) -> None:
    assert should_place_nocuemid(
        flag_on=True,
        ratable=True,
        cues_enabled=True,
        H=0,
        L=0,
        pre_headline=pre_headline,
    ) is False
    assert is_finite_percent(pre_headline) is False


def test_non_ratable_emission_is_not_placed() -> None:
    assert is_ratable_emission({"text": "refused"}, {"headline_percent": 12.0}) is False
    assert is_ratable_emission(None, {"headline_percent": None}) is False
    assert should_place_nocuemid(
        flag_on=True,
        ratable=False,
        cues_enabled=True,
        H=0,
        L=0,
        pre_headline=12.0,
    ) is False


def test_no_item_ids_or_fixture_keys_in_new_product_files() -> None:
    new_module = (APP_DIR / "h_n_nocuemid.py").read_text(encoding="utf-8")
    assert ITEM_ID_RE.search(new_module) is None
    assert "F_ACC-001" not in new_module
    assert "acc_tok_001" not in new_module
    diff = subprocess.check_output(
        ["git", "diff", "HEAD", "--", "app/h_n_nocuemid.py", "app/main.py", "app/ladder.py"],
        cwd=str(ROOT),
        text=True,
    )
    assert ITEM_ID_RE.search(diff) is None
    assert "F_ACC-001" not in diff
    assert "acc_tok_001" not in diff
    assert "if id ∈" not in diff


def test_existing_honesty_and_short_draft_tests_were_not_weakened() -> None:
    for relative, expected in PROTECTED_TEST_BLOBS.items():
        path = ROOT / relative
        assert path.is_file(), relative
        blob = subprocess.check_output(
            ["git", "hash-object", str(path)],
            cwd=str(ROOT),
            text=True,
        ).strip()
        assert blob == expected, f"{relative} changed from 4ba94e5 pin {expected}"
    acceptance = (ROOT / "tests/test_acceptance.py").read_text(encoding="utf-8")
    highlights = (ROOT / "tests/test_highlights_official.py").read_text(encoding="utf-8")
    lane_a = (ROOT / "tests/test_lane_a.py").read_text(encoding="utf-8")
    assert "def test_m6_tips_are_homework_kinds_and_evasion_is_refused" in acceptance
    assert "def test_score_paints_normalized_replay_without_changing_headline" in highlights
    assert "def test_short_draft_is_not_sent" in lane_a
    assert CUE_STEP == 10


def test_hcues2_product_default_is_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(FLAG_H_N_HCUES2, raising=False)
    assert hcues2_flag_enabled() is True
    source = (APP_DIR / "l0_cues.py").read_text(encoding="utf-8")
    assert "def hcues2_flag_enabled(default: bool = True)" in source
    new_module = (APP_DIR / "h_n_nocuemid.py").read_text(encoding="utf-8")
    assert FLAG_H_N_HCUES2 not in new_module
