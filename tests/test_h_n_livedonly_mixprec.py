"""Unit and contract tests for H-N-LIVEDONLY and H-N-MIXPREC.

Synthetic text only. This file does not bake F_ACC-001 item ids, fixture
essays, gold labels, or after-percents into app/ or into expected scores.
Existing Path B, H-N-GATE, H-N-HCUES2, H-N-NOCUEMID, disclaimer, pin, and
the three short-draft tests are not relaxed here and must still be
collected separately.
"""

from __future__ import annotations

import math
import os
import re
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.h_n_livedonly_mixprec import (
    FLAG_H_N_LIVEDONLY,
    FLAG_H_N_MIXPREC,
    LIVEDONLY_PLACED_HEADLINE,
    livedonly_flag_enabled,
    mixprec_flag_enabled,
    resolve_sepflags_headline,
    should_place_livedonly,
    should_restore_mixprec,
)
from app.h_n_nocuemid import (
    FLAG_H_N_NOCUEMID,
    PLACED_HEADLINE,
    is_finite_percent,
    is_ratable_emission,
    nocuemid_flag_enabled,
)
from app.l0_cues import CUE_L_LIVED, CUE_L_NAMED, FLAG_H_N_HCUES2, hcues2_flag_enabled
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

# git hash-object at 52fae8eebad5ed079faafcff252679711cf9edf3, before this cut.
PROTECTED_TEST_BLOBS = {
    "tests/test_acceptance.py": "b7448c57fc3b2314b54c8382fddf6d61a69413d0",
    "tests/test_highlights_official.py": "2676529c923611e429b91954d72c46d92f8588fc",
    "tests/test_lane_a.py": "a52b22dd61a2d1a6d4e202184735d9728bbdaf03",
    "tests/test_l0_path_b_cues_agg.py": "5d8456063079e0d08c2a1b660fa1d70936edcf2a",
    "tests/test_h_n_gate_ratability.py": "6f4a2948367eff547c8bffc0a522e51bc83977f2",
    "tests/test_h_n_hcues2.py": "c94e30bedb34c89a3fd8bb3be7ce5039c45a19ee",
    "tests/test_h_n_nocuemid.py": "eaecc9058bcbc9dc495e233550e0d9f3caef2f1d",
    "tests/test_v2_honesty.py": "82d2e144f77812e00c0f358a09560d5a9e512ded",
}


@pytest.fixture
def livedonly_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_H_N_LIVEDONLY, "1")
    monkeypatch.setenv(FLAG_H_N_MIXPREC, "0")
    monkeypatch.setenv(FLAG_H_N_NOCUEMID, "0")
    monkeypatch.setenv(FLAG_H_N_HCUES2, "0")


@pytest.fixture
def mixprec_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_H_N_LIVEDONLY, "0")
    monkeypatch.setenv(FLAG_H_N_MIXPREC, "1")
    monkeypatch.setenv(FLAG_H_N_NOCUEMID, "0")
    monkeypatch.setenv(FLAG_H_N_HCUES2, "0")


@pytest.fixture
def both_new_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_H_N_LIVEDONLY, "1")
    monkeypatch.setenv(FLAG_H_N_MIXPREC, "1")
    monkeypatch.setenv(FLAG_H_N_NOCUEMID, "0")
    monkeypatch.setenv(FLAG_H_N_HCUES2, "0")


@pytest.fixture
def both_new_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_H_N_LIVEDONLY, "0")
    monkeypatch.setenv(FLAG_H_N_MIXPREC, "0")
    monkeypatch.setenv(FLAG_H_N_NOCUEMID, "0")
    monkeypatch.setenv(FLAG_H_N_HCUES2, "0")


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

SOLE_LIVED_BELOW = (
    "Yesterday I spilled tea on my notebook and walked toward the station. "
    "A neighbour waved from the doorway. I wrung the sleeve out over the drain. "
    "The bus had already gone, so I sat on the step and waited for the rain to thin."
)

SOLE_LIVED_OVERLAP = (
    "Yesterday I spilled tea on my notebook and walked toward the station. "
    "A neighbour waved from the doorway. I went back for a towel."
)

SOLE_LIVED_ALREADY = (
    "Yesterday I reviewed the harbour timetable and walked toward the station. "
    "The clerk recorded each remark with care. I later compared the notes with the printed sheet. "
    "The group agreed to walk the path again on Thursday if the rain stayed light."
)

SOLE_NAMED_MIXPREC = (
    "Dr Chen walked past the stall. Mrs Lane waited near the drain. "
    "A pail rolled. Oil smeared the step. The radio died. Wind pushed the sign. "
    "The shutter stuck. Rain kept tapping the tin in uneven bursts."
)

SOLE_NAMED_LOW = (
    "Dr Chen spilled tea on a notebook. Mrs Lane waved from a doorway. "
    "The bus had already gone, so the clerk sat on the step and waited for the rain to thin."
)

SOLE_NAMED_ALREADY = (
    "Meet Dr Chen on 12 March 2020 at the hall after the first briefing. "
    "Ask Mrs Lane about the form on 3 May 2021 and bring the stamped copy. "
    "The clerk filed both papers before closing the office for the afternoon."
)

L2_BELOW = (
    "Yesterday I reviewed the notes with Dr Chen on 12 March 2020 at Central Station. "
    "Mrs Lane later asked about the printed sheet. I walked back toward the hall."
)

NOCUE_BELOW = (
    "Monday began with a slow walk around the harbour. A child asked about the old clock. "
    "Later the grocer stacked oranges near the door while a radio played a quiet song. "
    "By evening the same clock was still late, and the street smelled like rain and bread."
)

UNRATABLE_LIVED = "Yesterday I spilled tea on my notebook toward the station."
TOO_SHORT = "abcdefghijklmnopqrs"


def test_livedonly_places_sole_lived_headline_below_forty(livedonly_on: None) -> None:
    pre = _pre_debug(SOLE_LIVED_BELOW)
    assert pre.cues_enabled is True
    assert pre.H == 0
    assert list(pre.cues_fired) == [CUE_L_LIVED]
    assert pre.p_headline < 40
    assert pre.p_l0 < 40
    response = _score(_client(), SOLE_LIVED_BELOW)
    assert response.status_code == 200
    body = response.json()
    assert body["refusal"] is None
    assert body["headline_percent"] == LIVEDONLY_PLACED_HEADLINE
    assert body["score"]["independent_ai_risk_percent"] == LIVEDONLY_PLACED_HEADLINE
    assert _band(float(body["headline_percent"])) == "mid_uncertain"
    after = _pre_debug(SOLE_LIVED_BELOW)
    assert after.p_l0 == pre.p_l0
    assert after.p_cues == pre.p_cues
    assert after.p_headline == pre.p_headline
    assert after.H == pre.H and after.L == pre.L
    assert after.cues_fired == pre.cues_fired
    assert after.delta == pre.delta
    assert after.agg_applied == pre.agg_applied


def test_livedonly_does_not_place_sole_named(livedonly_on: None) -> None:
    pre = _pre_debug(SOLE_NAMED_MIXPREC)
    assert pre.H == 0 and pre.L == 1
    assert list(pre.cues_fired) == [CUE_L_NAMED]
    assert pre.p_headline < 40
    response = _score(_client(), SOLE_NAMED_MIXPREC)
    assert response.status_code == 200
    body = response.json()
    assert body["headline_percent"] == pre.p_headline
    assert body["score"]["independent_ai_risk_percent"] == pre.p_headline
    assert body["headline_percent"] != LIVEDONLY_PLACED_HEADLINE or pre.p_headline == LIVEDONLY_PLACED_HEADLINE


def test_livedonly_does_not_place_l2_even_when_p_l0_at_least_forty(livedonly_on: None) -> None:
    pre = _pre_debug(L2_BELOW)
    assert pre.L == 2
    assert CUE_L_NAMED in pre.cues_fired and CUE_L_LIVED in pre.cues_fired
    assert pre.p_l0 >= 40
    assert pre.p_headline < 40
    response = _score(_client(), L2_BELOW)
    assert response.status_code == 200
    body = response.json()
    assert body["headline_percent"] == pre.p_headline
    assert body["headline_percent"] != LIVEDONLY_PLACED_HEADLINE


def test_livedonly_does_not_place_when_emitted_already_at_least_forty(livedonly_on: None) -> None:
    pre = _pre_debug(SOLE_LIVED_ALREADY)
    assert list(pre.cues_fired) == [CUE_L_LIVED]
    assert pre.p_headline >= 40
    response = _score(_client(), SOLE_LIVED_ALREADY)
    assert response.status_code == 200
    body = response.json()
    assert body["headline_percent"] == pre.p_headline
    assert body["score"]["independent_ai_risk_percent"] == pre.p_headline


def test_unratable_sole_lived_refusal_is_not_placed(both_new_on: None) -> None:
    diagnostic = score_text(normalize_essay(UNRATABLE_LIVED)).path_b
    assert diagnostic is not None
    assert diagnostic.H == 0
    assert list(diagnostic.cues_fired) == [CUE_L_LIVED]
    assert diagnostic.p_headline < 40
    response = _score(_client(), UNRATABLE_LIVED)
    assert response.status_code == 422
    payload = response.json()
    detail = payload["detail"]
    assert detail["code"] == "ESSAY_UNRATABLE"
    assert detail["message_zh"] == UNRATABLE_ZH
    assert detail["message_en"] == "Signals are insufficient; this does not mean low risk."
    assert "headline_percent" not in payload
    assert detail.get("headline_percent") is None
    score = payload.get("score")
    if isinstance(score, dict):
        assert "independent_ai_risk_percent" not in score


def test_too_short_refusal_is_not_placed(both_new_on: None) -> None:
    assert len(TOO_SHORT.strip()) < 20
    response = _score(_client(), TOO_SHORT)
    assert response.status_code == 422
    payload = response.json()
    detail = payload["detail"]
    assert detail["code"] == "ESSAY_TOO_SHORT"
    assert detail["message_zh"] == TOO_SHORT_ZH
    assert detail["message_en"] == TOO_SHORT_EN
    assert "headline_percent" not in payload
    assert detail.get("headline_percent") is None


def test_mixprec_restores_l1_to_p_l0_not_forty(mixprec_on: None) -> None:
    pre = _pre_debug(SOLE_NAMED_MIXPREC)
    assert pre.cues_enabled is True
    assert pre.H == 0 and pre.L == 1
    assert pre.p_l0 >= 40
    assert pre.p_l0 != LIVEDONLY_PLACED_HEADLINE
    assert pre.p_headline < 40
    response = _score(_client(), SOLE_NAMED_MIXPREC)
    assert response.status_code == 200
    body = response.json()
    assert body["refusal"] is None
    assert body["headline_percent"] == pre.p_l0
    assert body["score"]["independent_ai_risk_percent"] == pre.p_l0
    assert body["headline_percent"] != LIVEDONLY_PLACED_HEADLINE
    assert _band(float(body["headline_percent"])) == "mid_uncertain"
    after = _pre_debug(SOLE_NAMED_MIXPREC)
    assert after.p_l0 == pre.p_l0
    assert after.p_headline == pre.p_headline
    assert after.H == pre.H and after.L == pre.L
    assert after.cues_fired == pre.cues_fired
    assert after.delta == pre.delta


def test_mixprec_does_not_restore_sole_named_when_p_l0_below_forty(mixprec_on: None) -> None:
    pre = _pre_debug(SOLE_NAMED_LOW)
    assert pre.H == 0 and pre.L == 1
    assert list(pre.cues_fired) == [CUE_L_NAMED]
    assert pre.p_l0 < 40
    assert pre.p_headline < 40
    response = _score(_client(), SOLE_NAMED_LOW)
    assert response.status_code == 200
    body = response.json()
    assert body["headline_percent"] == pre.p_headline
    assert body["headline_percent"] != pre.p_l0 or pre.p_headline == pre.p_l0


def test_mixprec_does_not_apply_when_emitted_already_at_least_forty(mixprec_on: None) -> None:
    pre = _pre_debug(SOLE_NAMED_ALREADY)
    assert pre.H == 0 and pre.L == 1
    assert pre.p_l0 >= 40
    assert pre.p_headline >= 40
    response = _score(_client(), SOLE_NAMED_ALREADY)
    assert response.status_code == 200
    body = response.json()
    assert body["headline_percent"] == pre.p_headline
    assert body["score"]["independent_ai_risk_percent"] == pre.p_headline


def test_mixprec_does_not_restore_l2_downshift(mixprec_on: None) -> None:
    pre = _pre_debug(L2_BELOW)
    assert pre.L == 2
    assert pre.p_l0 >= 40
    assert pre.p_headline < 40
    response = _score(_client(), L2_BELOW)
    assert response.status_code == 200
    body = response.json()
    assert body["headline_percent"] == pre.p_headline
    assert body["headline_percent"] != pre.p_l0


def test_sole_named_is_not_itself_a_placement_condition(livedonly_on: None) -> None:
    pre = _pre_debug(SOLE_NAMED_LOW)
    assert list(pre.cues_fired) == [CUE_L_NAMED]
    assert pre.p_headline < 40
    response = _score(_client(), SOLE_NAMED_LOW)
    assert response.status_code == 200
    body = response.json()
    assert body["headline_percent"] == pre.p_headline
    assert _band(float(body["headline_percent"])) == "low"


def test_both_new_flags_off_leaves_existing_headlines(both_new_off: None) -> None:
    for essay in (SOLE_LIVED_BELOW, SOLE_LIVED_OVERLAP, SOLE_NAMED_MIXPREC):
        pre = _pre_debug(essay)
        response = _score(_client(), essay)
        assert response.status_code == 200
        body = response.json()
        assert body["headline_percent"] == pre.p_headline
        assert body["score"]["independent_ai_risk_percent"] == pre.p_headline


def test_overlap_tie_prefers_mixprec_p_l0(both_new_on: None, monkeypatch: pytest.MonkeyPatch) -> None:
    pre = _pre_debug(SOLE_LIVED_OVERLAP)
    assert pre.H == 0 and pre.L == 1
    assert list(pre.cues_fired) == [CUE_L_LIVED]
    assert pre.p_l0 >= 40
    assert pre.p_l0 != LIVEDONLY_PLACED_HEADLINE
    assert pre.p_headline < 40

    both = _score(_client(), SOLE_LIVED_OVERLAP)
    assert both.status_code == 200
    both_body = both.json()
    assert both_body["headline_percent"] == pre.p_l0
    assert both_body["score"]["independent_ai_risk_percent"] == pre.p_l0
    assert both_body["headline_percent"] != LIVEDONLY_PLACED_HEADLINE

    monkeypatch.setenv(FLAG_H_N_LIVEDONLY, "1")
    monkeypatch.setenv(FLAG_H_N_MIXPREC, "0")
    lived_only = _score(_client(), SOLE_LIVED_OVERLAP)
    assert lived_only.status_code == 200
    assert lived_only.json()["headline_percent"] == LIVEDONLY_PLACED_HEADLINE

    monkeypatch.setenv(FLAG_H_N_LIVEDONLY, "0")
    monkeypatch.setenv(FLAG_H_N_MIXPREC, "1")
    mix_only = _score(_client(), SOLE_LIVED_OVERLAP)
    assert mix_only.status_code == 200
    assert mix_only.json()["headline_percent"] == pre.p_l0


def test_cue_layer_off_does_not_write(both_new_on: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_CUES, "0")
    for essay in (SOLE_LIVED_BELOW, SOLE_LIVED_OVERLAP, SOLE_NAMED_MIXPREC):
        pre = _pre_debug(essay)
        assert pre.cues_enabled is False
        response = _score(_client(), essay)
        assert response.status_code == 200
        body = response.json()
        assert body["headline_percent"] == pre.p_headline


@pytest.mark.parametrize(
    "emitted_base",
    [None, float("nan"), float("inf"), float("-inf"), True, False, "36.8", object()],
)
def test_non_finite_or_non_numeric_emitted_base_is_not_written(emitted_base: object) -> None:
    assert is_finite_percent(emitted_base) is False
    assert should_place_livedonly(
        flag_on=True,
        ratable=True,
        cues_enabled=True,
        H=0,
        cues_fired=(CUE_L_LIVED,),
        emitted_base=emitted_base,
    ) is False
    assert should_restore_mixprec(
        flag_on=True,
        ratable=True,
        cues_enabled=True,
        H=0,
        L=1,
        p_l0=45.0,
        emitted_base=emitted_base,
    ) is False
    assert resolve_sepflags_headline(
        livedonly_flag_on=True,
        mixprec_flag_on=True,
        ratable=True,
        cues_enabled=True,
        H=0,
        L=1,
        cues_fired=(CUE_L_LIVED,),
        p_l0=45.0,
        emitted_base=emitted_base,
    ) is None


def test_non_ratable_emission_is_not_written() -> None:
    assert is_ratable_emission({"text": "refused"}, {"headline_percent": 12.0}) is False
    assert is_ratable_emission(None, {"headline_percent": None}) is False
    assert resolve_sepflags_headline(
        livedonly_flag_on=True,
        mixprec_flag_on=True,
        ratable=False,
        cues_enabled=True,
        H=0,
        L=1,
        cues_fired=(CUE_L_LIVED,),
        p_l0=45.0,
        emitted_base=18.0,
    ) is None


def test_overlap_resolver_prefers_p_l0_and_same_candidate_emits_it() -> None:
    overlap = resolve_sepflags_headline(
        livedonly_flag_on=True,
        mixprec_flag_on=True,
        ratable=True,
        cues_enabled=True,
        H=0,
        L=1,
        cues_fired=(CUE_L_LIVED,),
        p_l0=45.9,
        emitted_base=35.9,
    )
    assert overlap == 45.9
    same = resolve_sepflags_headline(
        livedonly_flag_on=True,
        mixprec_flag_on=True,
        ratable=True,
        cues_enabled=True,
        H=0,
        L=1,
        cues_fired=(CUE_L_LIVED,),
        p_l0=40.0,
        emitted_base=30.0,
    )
    assert same == 40.0


def test_existing_nocuemid_placement_is_unchanged(both_new_on: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_H_N_NOCUEMID, "1")
    pre = _pre_debug(NOCUE_BELOW)
    assert pre.H == 0 and pre.L == 0
    assert pre.cues_fired == ()
    assert pre.p_headline < 40
    response = _score(_client(), NOCUE_BELOW)
    assert response.status_code == 200
    body = response.json()
    assert body["headline_percent"] == PLACED_HEADLINE
    assert body["score"]["independent_ai_risk_percent"] == PLACED_HEADLINE


def test_new_product_files_have_no_item_id_branch() -> None:
    new_module = (APP_DIR / "h_n_livedonly_mixprec.py").read_text(encoding="utf-8")
    assert ITEM_ID_RE.search(new_module) is None
    assert "F_ACC-001" not in new_module
    assert "acc_tok_001" not in new_module
    assert "if id ∈" not in new_module
    test_source = (ROOT / "tests" / "test_h_n_livedonly_mixprec.py").read_text(encoding="utf-8")
    assert "F_ACC-001" in test_source
    diff = subprocess.check_output(
        [
            "git",
            "diff",
            "HEAD",
            "--",
            "app/h_n_livedonly_mixprec.py",
            "app/main.py",
            "app/ladder.py",
            "app/h_n_nocuemid.py",
        ],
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
        assert blob == expected, f"{relative} changed from 52fae8ee pin {expected}"
    acceptance = (ROOT / "tests/test_acceptance.py").read_text(encoding="utf-8")
    highlights = (ROOT / "tests/test_highlights_official.py").read_text(encoding="utf-8")
    lane_a = (ROOT / "tests/test_lane_a.py").read_text(encoding="utf-8")
    assert "def test_m6_tips_are_homework_kinds_and_evasion_is_refused" in acceptance
    assert "def test_score_paints_normalized_replay_without_changing_headline" in highlights
    assert "def test_short_draft_is_not_sent" in lane_a
    assert CUE_STEP == 10


def test_four_product_defaults_are_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(FLAG_H_N_LIVEDONLY, raising=False)
    monkeypatch.delenv(FLAG_H_N_MIXPREC, raising=False)
    monkeypatch.delenv(FLAG_H_N_NOCUEMID, raising=False)
    monkeypatch.delenv(FLAG_H_N_HCUES2, raising=False)
    assert livedonly_flag_enabled() is True
    assert mixprec_flag_enabled() is True
    assert nocuemid_flag_enabled() is True
    assert hcues2_flag_enabled() is True
    new_module = (APP_DIR / "h_n_livedonly_mixprec.py").read_text(encoding="utf-8")
    cues_source = (APP_DIR / "l0_cues.py").read_text(encoding="utf-8")
    nocue_source = (APP_DIR / "h_n_nocuemid.py").read_text(encoding="utf-8")
    assert "def livedonly_flag_enabled(default: bool = True)" in new_module
    assert "def mixprec_flag_enabled(default: bool = True)" in new_module
    assert "def hcues2_flag_enabled(default: bool = True)" in cues_source
    assert "def nocuemid_flag_enabled(default: bool = True)" in nocue_source
    # Default-on places sole-LIVED below forty at 40.
    pre = _pre_debug(SOLE_LIVED_BELOW)
    assert pre.p_headline < 40
    response = _score(_client(), SOLE_LIVED_BELOW)
    assert response.status_code == 200
    assert response.json()["headline_percent"] == LIVEDONLY_PLACED_HEADLINE


def test_four_product_defaults_env_off_rollback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each flag rolls back independently with env 0; all-off matches prior default-off."""
    monkeypatch.delenv(FLAG_H_N_LIVEDONLY, raising=False)
    monkeypatch.delenv(FLAG_H_N_MIXPREC, raising=False)
    monkeypatch.delenv(FLAG_H_N_NOCUEMID, raising=False)
    monkeypatch.delenv(FLAG_H_N_HCUES2, raising=False)
    monkeypatch.setenv(FLAG_H_N_HCUES2, "0")
    assert hcues2_flag_enabled() is False
    assert nocuemid_flag_enabled() is True
    assert livedonly_flag_enabled() is True
    assert mixprec_flag_enabled() is True
    monkeypatch.setenv(FLAG_H_N_NOCUEMID, "0")
    assert nocuemid_flag_enabled() is False
    assert livedonly_flag_enabled() is True
    assert mixprec_flag_enabled() is True
    monkeypatch.setenv(FLAG_H_N_LIVEDONLY, "0")
    assert livedonly_flag_enabled() is False
    assert mixprec_flag_enabled() is True
    monkeypatch.setenv(FLAG_H_N_MIXPREC, "0")
    assert mixprec_flag_enabled() is False
    assert hcues2_flag_enabled() is False
    assert nocuemid_flag_enabled() is False
    assert livedonly_flag_enabled() is False
    pre = _pre_debug(SOLE_LIVED_BELOW)
    response = _score(_client(), SOLE_LIVED_BELOW)
    assert response.status_code == 200
    assert response.json()["headline_percent"] == pre.p_headline
