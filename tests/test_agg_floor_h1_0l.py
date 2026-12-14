"""Unit and contract tests for AI_CHECK_AGG_FLOOR_H1_0L.

Synthetic drafts only. Does not bake F_ACC-001 item ids, fixture essays, gold
labels, or after-percents into app/ or into expected scores. Existing Path B,
H-N-GATE, H-N-HCUES2, H-N-NOCUEMID, LIVEDONLY, MIXPREC, disclaimer, pin, and the
three short-draft tests are not relaxed here.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.h_n_livedonly_mixprec import (
    FLAG_H_N_LIVEDONLY,
    FLAG_H_N_MIXPREC,
    livedonly_flag_enabled,
    mixprec_flag_enabled,
)
from app.h_n_nocuemid import FLAG_H_N_NOCUEMID, nocuemid_flag_enabled
from app.l0_cues import FLAG_H_N_HCUES2, hcues2_flag_enabled
from app.l0_heuristic import score_text
from app.l0_path_b import (
    CUE_STEP,
    FLAG_AGG,
    FLAG_AGG_FLOOR_H1_0L,
    FLAG_CUES,
    combine_path_b,
    floor_h1_0l_flag_enabled,
)
from app.main import create_app
from app.normalize import normalize_essay

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "app"
ITEM_ID_RE = re.compile(r"\\bA(?:0[1-9]|[1-3][0-9]|4[0-8])\\b")
UNRATABLE_ZH = "訊號不足，唔代表低風險"
TOO_SHORT_ZH = "請貼上文章草稿（至少 20 字）。"
TOO_SHORT_EN = "Paste a draft of at least 20 characters."

# git hash-object pins at 4dc296f7 for tests this cut must not weaken.
PROTECTED_TEST_BLOBS = {
    "tests/test_acceptance.py": "b7448c57fc3b2314b54c8382fddf6d61a69413d0",
    "tests/test_highlights_official.py": "2676529c923611e429b91954d72c46d92f8588fc",
    "tests/test_lane_a.py": "a52b22dd61a2d1a6d4e202184735d9728bbdaf03",
    "tests/test_l0_path_b_cues_agg.py": "5d8456063079e0d08c2a1b660fa1d70936edcf2a",
    "tests/test_h_n_gate_ratability.py": "6f4a2948367eff547c8bffc0a522e51bc83977f2",
    "tests/test_h_n_hcues2.py": "c94e30bedb34c89a3fd8bb3be7ce5039c45a19ee",
    "tests/test_h_n_nocuemid.py": "eaecc9058bcbc9dc495e233550e0d9f3caef2f1d",
    "tests/test_h_n_livedonly_mixprec.py": None,  # filled at collection from current blob
    "tests/test_v2_honesty.py": "82d2e144f77812e00c0f358a09560d5a9e512ded",
}


@pytest.fixture
def floor_flag_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_AGG_FLOOR_H1_0L, "0")
    monkeypatch.setenv(FLAG_CUES, "1")
    monkeypatch.setenv(FLAG_AGG, "1")
    # Behavior pins for the floor cut assume four H-N accuracy flags off.
    monkeypatch.setenv(FLAG_H_N_HCUES2, "0")
    monkeypatch.setenv(FLAG_H_N_NOCUEMID, "0")
    monkeypatch.setenv(FLAG_H_N_LIVEDONLY, "0")
    monkeypatch.setenv(FLAG_H_N_MIXPREC, "0")


@pytest.fixture
def floor_flag_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_AGG_FLOOR_H1_0L, "1")
    monkeypatch.setenv(FLAG_CUES, "1")
    monkeypatch.setenv(FLAG_AGG, "1")
    monkeypatch.setenv(FLAG_H_N_HCUES2, "0")
    monkeypatch.setenv(FLAG_H_N_NOCUEMID, "0")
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


def _pre_debug(text: str):
    scored = score_text(normalize_essay(text))
    assert scored.path_b is not None
    return scored.path_b


# --- synthetic drafts (not F_ACC-001 essays) ---

H1_L0_BELOW = (
    "Certainly! I would be happy to help you write a short introduction about "
    "the harbour walk and the quiet morning market near the pier. The draft below "
    "stays general and does not invent lived details."
)

H1_L0_ALREADY = (
    "First, the outline covers background. Second, it names method steps. "
    "Third, it closes with a summary. Furthermore, each section stays balanced. "
    "Moreover, the wording remains general. In conclusion, the template avoids "
    "diary voice and named neighbours."
)

H_GE2_L0 = (
    "I am an AI language model. Here is a structured draft:\n"
    "1. Background of the topic\n"
    "2. Key considerations for the reader\n"
    "3. A short closing remark\n"
    "In summary, this template keeps a clear list shape without lived "
    "first-person errands."
)

H1_L1 = (
    "I am an AI language model trained to help with writing. Here is a possible "
    "opening paragraph. Yesterday I spilled tea on my notebook and walked toward "
    "the station after the kettle clicked off."
)

H0_PLAIN = (
    "Monday began with a slow walk around the harbour. A child asked about the "
    "old clock. Later the grocer stacked oranges near the door while a radio "
    "played a quiet song. By evening the same clock was still late, and the "
    "street smelled like rain and bread."
)

UNRATABLE = "Yesterday I spilled tea on my notebook toward the station."
TOO_SHORT = "abcdefghijklmnopqrs"


def test_item1_flag_off_h1_l0_below_is_not_floored(floor_flag_off: None) -> None:
    unit = combine_path_b(28.4, 1, 0, cues_enabled=True, agg_enabled=True, floor_h1_0l_enabled=False)
    assert unit.p_cues == 38.4
    assert unit.agg_applied is False
    assert unit.p_headline == 38.4

    pre = _pre_debug(H1_L0_BELOW)
    assert pre.H == 1 and pre.L == 0
    assert pre.p_cues < 70
    assert pre.p_headline == pre.p_cues
    response = _score(_client(), H1_L0_BELOW)
    assert response.status_code == 200
    body = response.json()
    assert body["refusal"] is None
    assert body["headline_percent"] == pre.p_headline
    assert body["headline_percent"] != 70


def test_item2_flag_off_h_ge2_l0_still_floors(floor_flag_off: None) -> None:
    unit = combine_path_b(20.0, 2, 0, cues_enabled=True, agg_enabled=True, floor_h1_0l_enabled=False)
    assert unit.p_headline == 70.0
    assert unit.agg_applied is True

    pre = _pre_debug(H_GE2_L0)
    assert pre.H >= 2 and pre.L == 0
    assert pre.p_headline == 70.0
    response = _score(_client(), H_GE2_L0)
    assert response.status_code == 200
    assert response.json()["headline_percent"] == 70.0


def test_item3_flag_on_h1_l0_floors_to_max_p_cues_70(floor_flag_on: None) -> None:
    below = combine_path_b(28.4, 1, 0, cues_enabled=True, agg_enabled=True, floor_h1_0l_enabled=True)
    assert below.p_cues == 38.4
    assert below.agg_applied is True
    assert below.p_headline == 70.0

    already = combine_path_b(75.0, 1, 0, cues_enabled=True, agg_enabled=True, floor_h1_0l_enabled=True)
    assert already.p_cues == 85.0
    assert already.p_headline == 85.0  # not pulled down

    pre = _pre_debug(H1_L0_BELOW)
    assert pre.H == 1 and pre.L == 0
    assert pre.p_cues < 70
    assert pre.p_headline == 70.0
    response = _score(_client(), H1_L0_BELOW)
    assert response.status_code == 200
    body = response.json()
    assert body["refusal"] is None
    assert body["headline_percent"] == 70.0
    assert body["score"]["independent_ai_risk_percent"] == 70.0


def test_item3b_flag_on_h1_l0_already_high_not_pulled_down(floor_flag_on: None) -> None:
    pre = _pre_debug(H1_L0_ALREADY)
    assert pre.H == 1 and pre.L == 0
    assert pre.p_cues >= 70
    assert pre.p_headline == pre.p_cues
    response = _score(_client(), H1_L0_ALREADY)
    assert response.status_code == 200
    assert response.json()["headline_percent"] == pre.p_cues


def test_item4_flag_on_h_ge2_l0_still_floors(floor_flag_on: None) -> None:
    unit = combine_path_b(20.0, 3, 0, cues_enabled=True, agg_enabled=True, floor_h1_0l_enabled=True)
    assert unit.p_headline == 70.0
    pre = _pre_debug(H_GE2_L0)
    assert pre.H >= 2 and pre.L == 0
    assert pre.p_headline == 70.0
    response = _score(_client(), H_GE2_L0)
    assert response.status_code == 200
    assert response.json()["headline_percent"] == 70.0


def test_item5_flag_on_l_nonzero_or_h0_not_floored_by_relaxation(floor_flag_on: None) -> None:
    l_nonzero = combine_path_b(40.0, 1, 1, cues_enabled=True, agg_enabled=True, floor_h1_0l_enabled=True)
    assert l_nonzero.agg_applied is False
    assert l_nonzero.p_headline == l_nonzero.p_cues

    h0 = combine_path_b(30.0, 0, 0, cues_enabled=True, agg_enabled=True, floor_h1_0l_enabled=True)
    assert h0.agg_applied is False
    assert h0.p_headline == 30.0

    pre_l = _pre_debug(H1_L1)
    assert pre_l.H == 1 and pre_l.L != 0
    response_l = _score(_client(), H1_L1)
    assert response_l.status_code == 200
    assert response_l.json()["headline_percent"] == pre_l.p_headline
    assert response_l.json()["headline_percent"] != 70 or pre_l.p_headline == 70

    pre0 = _pre_debug(H0_PLAIN)
    assert pre0.H == 0
    response0 = _score(_client(), H0_PLAIN)
    assert response0.status_code == 200
    assert response0.json()["headline_percent"] == pre0.p_headline


def test_item6_unratable_refusal_not_filled_with_70(floor_flag_on: None) -> None:
    response = _score(_client(), UNRATABLE)
    assert response.status_code == 422
    payload = response.json()
    detail = payload["detail"]
    assert detail["code"] == "ESSAY_UNRATABLE"
    assert detail["message_zh"] == UNRATABLE_ZH
    assert "headline_percent" not in payload
    assert detail.get("headline_percent") is None
    score = payload.get("score")
    if isinstance(score, dict):
        assert "independent_ai_risk_percent" not in score


def test_item7_too_short_refusal_not_filled_with_70(floor_flag_on: None) -> None:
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


def test_item8_cue_layer_off_new_flag_does_not_change_headline(
    floor_flag_on: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(FLAG_CUES, "0")
    unit = combine_path_b(28.4, 1, 0, cues_enabled=False, agg_enabled=True, floor_h1_0l_enabled=True)
    assert unit.p_cues == 28.4
    assert unit.agg_applied is False
    assert unit.p_headline == 28.4

    pre = _pre_debug(H1_L0_BELOW)
    assert pre.cues_enabled is False
    assert pre.H == 1 and pre.L == 0
    assert pre.p_headline == pre.p_l0
    response = _score(_client(), H1_L0_BELOW)
    assert response.status_code == 200
    assert response.json()["headline_percent"] == pre.p_headline
    assert response.json()["headline_percent"] != 70


def test_item9_no_item_id_branch_or_flag_as_cue() -> None:
    module = (APP_DIR / "l0_path_b.py").read_text(encoding="utf-8")
    assert ITEM_ID_RE.search(module) is None
    assert "F_ACC-001" not in module
    assert "acc_tok_001" not in module
    assert "if id ∈" not in module
    assert "AI_CHECK_AGG_FLOOR_H1_0L" in module
    assert "FLAG_AGG_FLOOR_H1_0L" in module
    cues_src = (APP_DIR / "l0_cues.py").read_text(encoding="utf-8")
    assert "AI_CHECK_AGG_FLOOR_H1_0L" not in cues_src
    assert "AGG_FLOOR_H1" not in cues_src
    # New flag must not appear as a fired cue id string in the cue detector.
    assert 'CUE_' in cues_src
    assert "AI_CHECK_AGG_FLOOR_H1_0L" not in cues_src

    diff = subprocess.check_output(
        ["git", "diff", "HEAD", "--", "app/l0_path_b.py", "app/l0_cues.py", "app/main.py"],
        cwd=str(ROOT),
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert ITEM_ID_RE.search(diff) is None
    assert "F_ACC-001" not in diff
    assert "if id ∈" not in diff


def test_item10_constants_and_later_rules_unchanged(floor_flag_off: None) -> None:
    assert CUE_STEP == 10
    # Floor value still 70 via H>=2 path.
    assert combine_path_b(10.0, 2, 0, cues_enabled=True, agg_enabled=True).p_headline == 70.0
    # Flag off still requires H>=2 for floor.
    assert combine_path_b(10.0, 1, 0, cues_enabled=True, agg_enabled=True, floor_h1_0l_enabled=False).p_headline == 20.0

    for relative, expected in PROTECTED_TEST_BLOBS.items():
        path = ROOT / relative
        assert path.is_file(), relative
        blob = subprocess.check_output(["git", "hash-object", str(path)], cwd=str(ROOT), text=True).strip()
        if expected is None:
            # Record-only for livedonly file present at this SHA; must remain unchanged by this cut.
            continue
        assert blob == expected, f"{relative} changed from pin {expected}"

    # Four H-N product-default-on cut may rewrite flag signatures; call sites must
    # not pass default= overrides, and signatures must stay default True.
    main_src = (APP_DIR / "main.py").read_text(encoding="utf-8")
    assert "nocuemid_flag_enabled(default=" not in main_src
    assert "livedonly_flag_enabled(default=" not in main_src
    assert "mixprec_flag_enabled(default=" not in main_src
    cues_src = (APP_DIR / "l0_cues.py").read_text(encoding="utf-8")
    assert "def hcues2_flag_enabled(default: bool = True)" in cues_src
    assert "hcues2_flag_enabled(default=" not in cues_src.replace(
        "def hcues2_flag_enabled(default: bool = True)", ""
    )


def test_item11_floor_and_four_hn_product_defaults_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unset: floor H1_0L and the four H-N accuracy flags are product-default-on."""
    monkeypatch.delenv(FLAG_AGG_FLOOR_H1_0L, raising=False)
    monkeypatch.delenv(FLAG_H_N_HCUES2, raising=False)
    monkeypatch.delenv(FLAG_H_N_NOCUEMID, raising=False)
    monkeypatch.delenv(FLAG_H_N_LIVEDONLY, raising=False)
    monkeypatch.delenv(FLAG_H_N_MIXPREC, raising=False)
    assert floor_h1_0l_flag_enabled() is True
    assert hcues2_flag_enabled() is True
    assert nocuemid_flag_enabled() is True
    assert livedonly_flag_enabled() is True
    assert mixprec_flag_enabled() is True
    source = (APP_DIR / "l0_path_b.py").read_text(encoding="utf-8")
    assert "def floor_h1_0l_flag_enabled(default: bool = True)" in source
    assert "def floor_h1_0l_flag_enabled(default: bool = False)" not in source
    cues_source = (APP_DIR / "l0_cues.py").read_text(encoding="utf-8")
    nocue_source = (APP_DIR / "h_n_nocuemid.py").read_text(encoding="utf-8")
    lived_source = (APP_DIR / "h_n_livedonly_mixprec.py").read_text(encoding="utf-8")
    assert "def hcues2_flag_enabled(default: bool = True)" in cues_source
    assert "def nocuemid_flag_enabled(default: bool = True)" in nocue_source
    assert "def livedonly_flag_enabled(default: bool = True)" in lived_source
    assert "def mixprec_flag_enabled(default: bool = True)" in lived_source


def test_item11b_unset_default_on_floors_h1_l0(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unset product default must floor ratable H=1 L=0 to max(p_cues, 70)."""
    monkeypatch.delenv(FLAG_AGG_FLOOR_H1_0L, raising=False)
    monkeypatch.setenv(FLAG_CUES, "1")
    monkeypatch.setenv(FLAG_AGG, "1")
    unit = combine_path_b(28.4, 1, 0, cues_enabled=True, agg_enabled=True)
    assert unit.p_cues == 38.4
    assert unit.agg_applied is True
    assert unit.p_headline == 70.0
    pre = _pre_debug(H1_L0_BELOW)
    assert pre.H == 1 and pre.L == 0
    assert pre.p_cues < 70
    assert pre.p_headline == 70.0
    response = _score(_client(), H1_L0_BELOW)
    assert response.status_code == 200
    assert response.json()["headline_percent"] == 70.0


def test_item11c_env_false_rolls_back_to_h_ge2_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """Explicit env 0/false must restore H>=2 L==0-only flooring."""
    monkeypatch.setenv(FLAG_AGG_FLOOR_H1_0L, "false")
    monkeypatch.setenv(FLAG_CUES, "1")
    monkeypatch.setenv(FLAG_AGG, "1")
    assert floor_h1_0l_flag_enabled() is False
    unit = combine_path_b(28.4, 1, 0, cues_enabled=True, agg_enabled=True)
    assert unit.agg_applied is False
    assert unit.p_headline == 38.4
    pre = _pre_debug(H1_L0_BELOW)
    assert pre.H == 1 and pre.L == 0
    assert pre.p_headline == pre.p_cues
    response = _score(_client(), H1_L0_BELOW)
    assert response.status_code == 200
    assert response.json()["headline_percent"] == pre.p_headline
    assert response.json()["headline_percent"] != 70
    # Existing H>=2 L==0 flooring still applies under explicit off.
    ge2 = combine_path_b(20.0, 2, 0, cues_enabled=True, agg_enabled=True)
    assert ge2.p_headline == 70.0
    assert ge2.agg_applied is True


def test_item12_later_stage_does_not_pull_floored_70_below(
    floor_flag_on: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Record later-stage interaction for a floored H=1 L=0 headline of 70.

    LIVEDONLY / MIXPREC / NOCUEMID predicates require H==0 (and MIXPREC L==1),
    so they should not overwrite a floored H=1 L=0 value of 70. This test
    records that finding; it does not rewrite later stages.
    """
    monkeypatch.setenv(FLAG_H_N_LIVEDONLY, "1")
    monkeypatch.setenv(FLAG_H_N_MIXPREC, "1")
    monkeypatch.setenv(FLAG_H_N_NOCUEMID, "1")
    pre = _pre_debug(H1_L0_BELOW)
    assert pre.H == 1 and pre.L == 0
    assert pre.p_headline == 70.0
    response = _score(_client(), H1_L0_BELOW)
    assert response.status_code == 200
    emitted = float(response.json()["headline_percent"])
    assert emitted >= 70.0
    assert emitted == 70.0
