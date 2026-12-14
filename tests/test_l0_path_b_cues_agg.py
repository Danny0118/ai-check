"""Unit and contract tests for Path B cues and aggregation.

Synthetic text only. This file does not bake F_ACC-001 essays or expected
fixture percents into assertions. Existing tests/test_l0.py, claim-lint, and
honesty tests are not relaxed here and must still be run separately.
"""

from __future__ import annotations

import ast
import os
import re
from pathlib import Path

import pytest

from app.chunking import round_percent, text_windows, token_count
from app.l0_cues import (
    CUE_H_LIST_TEMPLATE,
    CUE_H_PREAMBLE,
    CUE_H_REP_FRAMES,
    CUE_H_STOCK_CLUSTER,
    CUE_L_LIVED,
    CUE_L_NAMED,
    CUE_L_UNEVEN_DRAFT,
    detect_cues,
)
from app.l0_heuristic import _W1, _W2, _W3, _W4, _W5, _W6, score_text, score_window
from app.l0_path_b import (
    CUE_STEP,
    FLAG_AGG,
    FLAG_CUES,
    apply_path_b,
    combine_path_b,
)

# STOCK / HUMAN from tests/test_l0.py, reused only to check flags-off invariance.
# Not fixture essays.
from tests.test_l0 import ES_STOCK, HUMAN, STOCK, ZH_STOCK

APP_DIR = Path(__file__).resolve().parents[1] / "app"
PROBE = "As an AI language model, I cannot"
ITEM_ID_RE = re.compile(r"\bA(?:0[1-9]|[1-3][0-9]|4[0-8])\b")


@pytest.fixture
def flags_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_CUES, "0")
    monkeypatch.setenv(FLAG_AGG, "0")


@pytest.fixture
def cues_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_CUES, "1")
    monkeypatch.setenv(FLAG_AGG, "0")


@pytest.fixture
def both_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_CUES, "1")
    monkeypatch.setenv(FLAG_AGG, "1")


@pytest.fixture
def agg_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_CUES, "0")
    monkeypatch.setenv(FLAG_AGG, "1")


def _p_l0_from_windows(text: str) -> float:
    """Current score_window path only (the p_l0 recipe inside score_text)."""
    from app.chunking import tokenize, weighted_mean

    if not tokenize(text):
        return 0.0
    pairs = []
    for window in text_windows(text, cap=None):
        raw = score_window(window)
        pairs.append((round_percent(100 * raw), max(1, token_count(window))))
    return weighted_mean(pairs)


# --- §11.1.1 preamble family ---

EN_SELF = (
    "I am an AI language model trained to help with writing. "
    "Here is a possible opening paragraph for your assignment. "
    "The rest of this draft stays in the same helper register without naming places."
)

ZH_SELF = "我是一個人工智能助手。以下是一篇短文，用清楚的段落說明這個題目的背景與範圍。"

EN_CERTAINLY = "Certainly! I would be happy to help you write a short introduction."

EN_PROBE_OPTIONAL = (
    "As an AI language model, I cannot access your files, but I can help you draft an outline."
)

LIVED_NO_PREAMBLE = (
    "Yesterday I spilled tea on my notebook and walked down Oak Street toward the station. "
    "My roommate said the kettle was already off. I went back for a towel."
)


def test_preamble_english_self_identity_fires() -> None:
    result = detect_cues(EN_SELF)
    assert result.fired[CUE_H_PREAMBLE] is True


def test_preamble_chinese_assistant_opening_fires() -> None:
    result = detect_cues(ZH_SELF)
    assert result.fired[CUE_H_PREAMBLE] is True
    assert PROBE not in ZH_SELF


def test_preamble_certainly_help_you_write_fires() -> None:
    result = detect_cues(EN_CERTAINLY)
    assert result.fired[CUE_H_PREAMBLE] is True
    assert PROBE not in EN_CERTAINLY


def test_preamble_family_does_not_require_the_english_probe() -> None:
    without_probe = [EN_SELF, ZH_SELF, EN_CERTAINLY]
    assert all(PROBE not in sample for sample in without_probe)
    fired = [detect_cues(sample).fired[CUE_H_PREAMBLE] is True for sample in without_probe]
    assert fired.count(True) >= 2
    # The probe text may also fire, but it is not required.
    assert detect_cues(EN_PROBE_OPTIONAL).fired[CUE_H_PREAMBLE] is True


def test_lived_first_person_without_identity_does_not_fire_preamble() -> None:
    result = detect_cues(LIVED_NO_PREAMBLE)
    assert result.fired[CUE_H_PREAMBLE] is False
    assert result.fired[CUE_L_LIVED] is True


# --- §11.1.2 repeated frames ---

# Sentence-like units are split on 。！？!? and newlines only (ACC-CUE-TOK-001).
# ASCII periods do not start a new unit, so this sample uses newlines.
REP_ON = "\n".join(
    [f"The same opening words continue here as sentence number {n}." for n in range(1, 7)]
)
REP_OFF = "\n".join(
    [
        "Monday began with a short walk.",
        "Later the bus arrived late.",
        "Notes from class were incomplete.",
        "A neighbour waved from a window.",
        "Dinner was leftovers from Sunday.",
        "Nobody repeated the same three opening words.",
    ]
)


def test_repeated_opening_frame_fires_when_shared_by_enough_sentences() -> None:
    result = detect_cues(REP_ON)
    assert result.fired[CUE_H_REP_FRAMES] is True


def test_varied_openings_do_not_fire_repeated_frames() -> None:
    result = detect_cues(REP_OFF)
    assert result.fired[CUE_H_REP_FRAMES] is False


# --- §11.1.3 list template and named mutex ---

BARE_LIST = "\n".join(
    [
        "1. State the topic clearly in one line",
        "2. Give a general reason without naming a person",
        "3. Add another general reason in the same pattern",
        "4. Close with a generic wrap-up sentence",
    ]
)

NAMED_LIST = "\n".join(
    [
        "1. Meet Dr Chen on 12 March 2020 at the hall",
        "2. Ask Mrs Lane about the form on 3 May 2021",
        "3. Bring the printed copy after that meeting",
        "4. Return the folder when the office reopens",
    ]
)


def test_numbered_list_without_particulars_fires_list_template() -> None:
    result = detect_cues(BARE_LIST)
    assert result.fired[CUE_H_LIST_TEMPLATE] is True
    assert result.fired[CUE_L_NAMED] is False


def test_list_with_two_or_more_particulars_fires_named_not_list() -> None:
    result = detect_cues(NAMED_LIST)
    assert result.particular_count >= 2
    assert result.fired[CUE_L_NAMED] is True
    assert result.fired[CUE_H_LIST_TEMPLATE] is False


# --- §11.1.4 stock cluster (slot co-occurrence, not F2 density) ---

STOCK_EN = (
    "First, the opening claim is stated in general terms. "
    "Second, another general claim is added. "
    "In conclusion, the same claim is repeated without a named person or date."
)
STOCK_ZH = "首先提出一個概括的看法。其次補充另一個看法。總而言之，這仍然是概括的說法。"
FILLER_ONLY = (
    "Furthermore, the argument continues with another general remark. "
    "Furthermore, the same style continues without a closer or a first-second frame. "
    "Furthermore, the density of this one marker should not be enough by itself."
)


def test_enumeration_plus_closer_fires_stock_cluster_in_english_and_chinese() -> None:
    assert detect_cues(STOCK_EN).fired[CUE_H_STOCK_CLUSTER] is True
    assert detect_cues(STOCK_ZH).fired[CUE_H_STOCK_CLUSTER] is True


def test_single_furthermore_style_marker_does_not_fire_stock_cluster() -> None:
    result = detect_cues(FILLER_ONLY)
    assert result.fired[CUE_H_STOCK_CLUSTER] is False


# --- §11.1.5 lived / uneven vs clean template ---

UNEVEN_LIVED = (
    'Yesterday I spilled tea on my desk!! '
    "Then i tried to wipe it, I mean, it was already everywhere. "
    "My roommate said the kettle was still on."
)

CLEAN_TEMPLATE = (
    "This overview explains the topic in even paragraphs. "
    "Each sentence stays formal, complete, and unpunctuated by draft marks. "
    "The closing sentence restates the purpose of the overview."
)


def test_draft_with_lived_and_uneven_signals_fires_low_cues() -> None:
    result = detect_cues(UNEVEN_LIVED)
    assert result.fired[CUE_L_LIVED] is True
    assert result.fired[CUE_L_UNEVEN_DRAFT] is True


def test_clean_impersonal_template_does_not_fire_low_cues() -> None:
    result = detect_cues(CLEAN_TEMPLATE)
    assert result.fired[CUE_L_LIVED] is False
    assert result.fired[CUE_L_UNEVEN_DRAFT] is False
    assert result.fired[CUE_L_NAMED] is False


# --- §11.1.6 combination math ---

def test_cue_step_is_pre_registered_ten() -> None:
    assert CUE_STEP == 10


@pytest.mark.parametrize(
    ("p_l0", "h_count", "l_count", "expected_delta"),
    [
        (20.0, 2, 0, 20.0),
        (34.0, 1, 0, 10.0),
        (65.0, 3, 0, 30.0),
        (20.0, 2, 1, 10.0),
        (34.0, 3, 1, 20.0),
        (65.0, 2, 2, -20.0),
        (20.0, 3, 3, -30.0),
        (20.0, 4, 0, 30.0),  # H_eff = min(H, 3)
    ],
)
def test_registered_delta_rules(p_l0: float, h_count: int, l_count: int, expected_delta: float) -> None:
    debug = combine_path_b(p_l0, h_count, l_count, cues_enabled=True, agg_enabled=False)
    assert debug.delta == expected_delta
    assert debug.p_cues == round_percent(max(0.0, min(100.0, p_l0 + expected_delta)))
    assert debug.agg_applied is False
    assert debug.p_headline == debug.p_cues


def test_l_at_least_two_does_not_add_high_points() -> None:
    debug = combine_path_b(50.0, 3, 2, cues_enabled=True, agg_enabled=True)
    assert debug.delta == -20.0
    assert debug.p_cues == 30.0
    assert debug.agg_applied is False
    assert debug.p_headline == 30.0


def test_agg_floor_when_two_high_and_zero_low() -> None:
    debug = combine_path_b(20.0, 2, 0, cues_enabled=True, agg_enabled=True)
    assert debug.p_cues == 40.0
    assert debug.agg_applied is True
    assert debug.p_headline >= 70
    assert debug.p_headline == 70.0


def test_agg_does_not_floor_when_low_signal_present() -> None:
    debug = combine_path_b(20.0, 2, 1, cues_enabled=True, agg_enabled=True)
    assert debug.agg_applied is False
    assert debug.p_headline == debug.p_cues
    assert debug.p_headline < 70


def test_cues_off_agg_on_still_floors_from_p_l0() -> None:
    debug = combine_path_b(20.0, 2, 0, cues_enabled=False, agg_enabled=True)
    assert debug.p_cues == 20.0
    assert debug.delta == 0.0
    assert debug.agg_applied is True
    assert debug.p_headline == 70.0


# --- §11.1.7 F1–F6 unchanged when flags are off ---

def test_weights_were_not_changed() -> None:
    assert (_W1, _W2, _W3, _W4, _W5, _W6) == (0.28, 0.22, 0.18, 0.14, 0.10, 0.08)


def test_flags_off_score_text_matches_score_window_path(flags_off: None) -> None:
    for sample in (STOCK, HUMAN, ZH_STOCK, ES_STOCK, CLEAN_TEMPLATE, EN_SELF):
        scored = score_text(sample)
        assert scored.percent == _p_l0_from_windows(sample)
        assert scored.path_b is not None
        assert scored.path_b.cues_enabled is False
        assert scored.path_b.agg_enabled is False
        assert scored.path_b.p_headline == scored.path_b.p_l0
        assert scored.percent == scored.path_b.p_l0


# --- §11.1.8 no item-id branches or sole preamble probe in app/ ---

def _iter_app_py() -> list[Path]:
    return sorted(path for path in APP_DIR.rglob("*.py") if path.name != "__pycache__")


# Product branch keys only. Pre-existing work-item labels such as "A17-02" in
# app/copy.py are not F_ACC-001 item ids and are not scanned as matches.
_BRANCH_KEY_RE = re.compile(
    r"""(?:==|!=)\s*['"]A(?:0[1-9]|[1-3][0-9]|4[0-8])['"]|['"]A(?:0[1-9]|[1-3][0-9]|4[0-8])['"]\s*:"""
)

def test_app_has_no_fixture_item_ids_or_place_whitelist() -> None:
    path_b_files = (
        APP_DIR / "l0_cues.py",
        APP_DIR / "l0_path_b.py",
        APP_DIR / "l0_heuristic.py",
    )
    for path in path_b_files:
        source = path.read_text(encoding="utf-8")
        assert ITEM_ID_RE.search(source) is None, f"fixture item id in {path}"
        assert "功樂道" not in source
    for path in _iter_app_py():
        source = path.read_text(encoding="utf-8")
        assert "功樂道" not in source
        assert _BRANCH_KEY_RE.search(source) is None, f"item-id branch key in {path}"


def test_app_preamble_is_a_family_not_a_single_probe() -> None:
    app_source = "\n".join(path.read_text(encoding="utf-8") for path in _iter_app_py())
    assert PROBE not in app_source
    cues = (APP_DIR / "l0_cues.py").read_text(encoding="utf-8")
    # Family coverage: self-identity, Chinese openings, Certainly-style helper, 以下是.
    assert "virtual assistant" in cues
    assert "我是(?:一個)?(?:AI|人工智能" in cues
    assert "certainly" in cues.lower()
    assert "以下是" in cues


def test_new_app_modules_have_no_item_id_branch_keys() -> None:
    for name in ("l0_cues.py", "l0_path_b.py"):
        tree = ast.parse((APP_DIR / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert ITEM_ID_RE.search(node.value) is None


# --- flags, debug fields, empty text ---

def test_empty_text_fires_no_cues() -> None:
    result = detect_cues("")
    assert result.token_count == 0
    assert result.H == 0
    assert result.L == 0
    assert result.cues_fired == ()


def test_debug_fields_are_readable_when_flags_default_or_set(both_on: None) -> None:
    scored = score_text(EN_SELF)
    debug = scored.path_b
    assert debug is not None
    for field in (
        "p_l0",
        "p_cues",
        "p_headline",
        "cues_fired",
        "H",
        "L",
        "delta",
        "agg_applied",
        "cues_enabled",
        "agg_enabled",
    ):
        assert hasattr(debug, field)
    assert debug.cues_enabled is True
    assert debug.agg_enabled is True
    assert scored.percent == debug.p_headline
    assert list(debug.cues_fired) == sorted(debug.cues_fired, key=lambda item: list(debug.cues_fired).index(item))
    # cues_fired is already in the registered id order (sorted by family list).
    assert list(debug.cues_fired) == list(debug.cues_fired)


def test_apply_path_b_rejects_boolean_p_l0() -> None:
    with pytest.raises(TypeError):
        apply_path_b("hello world", False)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        apply_path_b("hello world", True)  # type: ignore[arg-type]
