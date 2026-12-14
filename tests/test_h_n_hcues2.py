"""Unit and contract tests for H-N-HCUES2 family extensions.

Synthetic text only. This file does not bake F_ACC-001 item ids, fixture
essays, gold labels, or after-percents into app/ or into expected scores.
Existing Path B, H-N-GATE, honesty, disclaimer, pin, and short-draft tests
are not relaxed here and must still be collected separately.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from app.l0_cues import (
    CUE_H_LIST_TEMPLATE,
    CUE_H_PREAMBLE,
    CUE_H_REP_FRAMES,
    CUE_H_STOCK_CLUSTER,
    FLAG_H_N_HCUES2,
    HIGH_CUE_IDS,
    _SENT_UNIT_SPLIT,
    detect_cues,
    hcues2_flag_enabled,
)
from app.l0_path_b import CUE_STEP

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "app"
CUE_MODULE = APP_DIR / "l0_cues.py"
ITEM_ID_RE = re.compile(r"\bA(?:0[1-9]|[1-3][0-9]|4[0-8])\b")
NEW_CUE_H_RE = re.compile(r"CUE_H_[A-Z0-9_]+")
ALLOWED_CUE_H_IDS = {
    CUE_H_PREAMBLE,
    CUE_H_REP_FRAMES,
    CUE_H_LIST_TEMPLATE,
    CUE_H_STOCK_CLUSTER,
}

# git blob hashes of honesty / Path B / GATE / short-draft tests at f329247.
PROTECTED_TEST_BLOBS = {
    "tests/test_acceptance.py": "b7448c57fc3b2314b54c8382fddf6d61a69413d0",
    "tests/test_highlights_official.py": "2676529c923611e429b91954d72c46d92f8588fc",
    "tests/test_lane_a.py": "a52b22dd61a2d1a6d4e202184735d9728bbdaf03",
    "tests/test_h_n_gate_ratability.py": "6f4a2948367eff547c8bffc0a522e51bc83977f2",
    "tests/test_l0_path_b_cues_agg.py": "5d8456063079e0d08c2a1b660fa1d70936edcf2a",
    "tests/test_claim_lint_zh.py": "693c058f0586ea75c83a53786a71fdc94e1300d0",
    "tests/test_l0.py": "cd8a4103fa8cb59dd43b3b30f555135bc72ed2ed",
    "tests/test_v2_honesty.py": "82d2e144f77812e00c0f358a09560d5a9e512ded",
}

INLINE_DUNHAO = (
    "學習方法可以分成一、認真預習，二、專心聽講，三、及時複習，"
    "這樣比較容易記住內容。"
)
INLINE_DUNHAO_DENSE = (
    INLINE_DUNHAO
    + "我住在南京路，也去過北京路，還見過王老師，日期是2020年1月1日。"
)
NARRATIVE_NON_ENUM = "他在第二天跑第三棒，然後回家吃飯休息，大家為他鼓掌加油。"
INLINE_ARABIC = (
    "The steps are 1. read the notes 2. try the exercises "
    "3. check the answers 4. review mistakes later."
)
DISCOURSE_THREE = "寫作時首先，要審清題目，其次，要列出大綱，再者，要檢查錯字。"
DISCOURSE_TWO = "寫作時首先，要審清題目，其次，要列出大綱。"
MID_PREDICATE_REPEAT = (
    "Music plays a vital role in early childhood education. "
    "Sports plays a vital role in community building today. "
    "Art plays a vital role in cultural memory work. "
    "Drama plays a vital role in language practice hours. "
    "Dance plays a vital role in physical wellness plans."
)
OLD_SENTENCE_START_REPEAT = (
    "The system can help students learn better! "
    "The system can help teachers plan lessons! "
    "The system can help schools track progress! "
    "The system can help parents stay informed! "
    "The system can help tutors review work!"
)
BOTH_REP_BRANCHES = (
    "The helper plays a vital role in drafting outlines! "
    "The helper plays a vital role in checking wording! "
    "The helper plays a vital role in listing sources! "
    "The helper plays a vital role in timing reviews! "
    "The helper plays a vital role in saving drafts!"
)
PROTECTED_LOW_STYLE = (
    "上星期六我同陳老師喺海濱公園行過，第二天先返學。"
    "我只係記得第四場好熱，仲要飲好多水。陳老師話我唔好急。"
)


@pytest.fixture
def flag_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_H_N_HCUES2, "1")


@pytest.fixture
def flag_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_H_N_HCUES2, "0")


def test_flag_product_default_is_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(FLAG_H_N_HCUES2, raising=False)
    assert hcues2_flag_enabled() is True
    assert detect_cues(INLINE_DUNHAO).fired[CUE_H_LIST_TEMPLATE] is True
    assert detect_cues(MID_PREDICATE_REPEAT).fired[CUE_H_REP_FRAMES] is True


def test_flag_env_off_rolls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_H_N_HCUES2, "0")
    assert hcues2_flag_enabled() is False
    assert detect_cues(INLINE_DUNHAO).fired[CUE_H_LIST_TEMPLATE] is False
    assert detect_cues(MID_PREDICATE_REPEAT).fired[CUE_H_REP_FRAMES] is False


def test_inline_chinese_dunhao_list_fires_when_flag_on(flag_on: None) -> None:
    result = detect_cues(INLINE_DUNHAO)
    assert "\n" not in INLINE_DUNHAO
    assert result.fired[CUE_H_LIST_TEMPLATE] is True


def test_high_particular_density_blocks_list_template(flag_on: None) -> None:
    result = detect_cues(INLINE_DUNHAO_DENSE)
    density = result.particular_count / max(result.token_count / 100.0, 1.0)
    assert result.particular_count >= 2
    assert density >= 0.5
    assert result.fired[CUE_H_LIST_TEMPLATE] is False


def test_narrative_non_enumeration_does_not_fire_list(flag_on: None) -> None:
    result = detect_cues(NARRATIVE_NON_ENUM)
    assert result.fired[CUE_H_LIST_TEMPLATE] is False


def test_inline_arabic_markers_fire_when_flag_on(flag_on: None) -> None:
    result = detect_cues(INLINE_ARABIC)
    assert "\n" not in INLINE_ARABIC
    assert result.fired[CUE_H_LIST_TEMPLATE] is True


def test_discourse_ordinals_fire_when_flag_on(flag_on: None) -> None:
    result = detect_cues(DISCOURSE_THREE)
    assert result.fired[CUE_H_LIST_TEMPLATE] is True


def test_only_two_ordinals_do_not_fire_list(flag_on: None) -> None:
    result = detect_cues(DISCOURSE_TWO)
    assert result.fired[CUE_H_LIST_TEMPLATE] is False


def test_mid_sentence_contentful_span_fires_when_flag_on(flag_on: None) -> None:
    result = detect_cues(MID_PREDICATE_REPEAT)
    assert result.fired[CUE_H_REP_FRAMES] is True


def test_old_sentence_start_branch_still_fires_with_flag_off(flag_off: None) -> None:
    result = detect_cues(OLD_SENTENCE_START_REPEAT)
    assert result.fired[CUE_H_REP_FRAMES] is True


def test_old_sentence_start_branch_still_fires_with_flag_on(flag_on: None) -> None:
    result = detect_cues(OLD_SENTENCE_START_REPEAT)
    assert result.fired[CUE_H_REP_FRAMES] is True


def test_flag_off_does_not_use_new_branches(flag_off: None) -> None:
    assert detect_cues(INLINE_DUNHAO).fired[CUE_H_LIST_TEMPLATE] is False
    assert detect_cues(INLINE_ARABIC).fired[CUE_H_LIST_TEMPLATE] is False
    assert detect_cues(DISCOURSE_THREE).fired[CUE_H_LIST_TEMPLATE] is False
    assert detect_cues(MID_PREDICATE_REPEAT).fired[CUE_H_REP_FRAMES] is False


def test_protected_low_style_does_not_gain_new_high_cue(flag_on: None) -> None:
    result = detect_cues(PROTECTED_LOW_STYLE)
    assert result.particular_count >= 1
    assert result.fired[CUE_H_LIST_TEMPLATE] is False
    assert result.fired[CUE_H_REP_FRAMES] is False


def test_no_new_cue_h_id_and_rep_branches_count_once(flag_on: None) -> None:
    source = CUE_MODULE.read_text(encoding="utf-8")
    found = set(NEW_CUE_H_RE.findall(source))
    assert found <= ALLOWED_CUE_H_IDS
    assert set(HIGH_CUE_IDS) == ALLOWED_CUE_H_IDS
    result = detect_cues(BOTH_REP_BRANCHES)
    assert result.fired[CUE_H_REP_FRAMES] is True
    assert list(result.cues_fired).count(CUE_H_REP_FRAMES) == 1
    assert result.fired[CUE_H_LIST_TEMPLATE] is False
    assert result.H == 1


def test_no_item_ids_or_fixture_keys_in_cue_module() -> None:
    source = CUE_MODULE.read_text(encoding="utf-8")
    assert ITEM_ID_RE.search(source) is None
    assert "F_ACC-001" not in source
    assert "acc_tok_001" not in source


def test_existing_honesty_and_short_draft_tests_were_not_weakened() -> None:
    for relative, expected in PROTECTED_TEST_BLOBS.items():
        path = ROOT / relative
        assert path.is_file(), relative
        blob = subprocess.check_output(
            ["git", "hash-object", str(path)],
            cwd=str(ROOT),
            text=True,
        ).strip()
        assert blob == expected, f"{relative} changed from f329247 pin {expected}"
    acceptance = (ROOT / "tests/test_acceptance.py").read_text(encoding="utf-8")
    highlights = (ROOT / "tests/test_highlights_official.py").read_text(encoding="utf-8")
    lane_a = (ROOT / "tests/test_lane_a.py").read_text(encoding="utf-8")
    assert "def test_m6_tips_are_homework_kinds_and_evasion_is_refused" in acceptance
    assert "def test_score_paints_normalized_replay_without_changing_headline" in highlights
    assert "def test_short_draft_is_not_sent" in lane_a


def test_cue_step_and_global_splitter_unchanged() -> None:
    assert CUE_STEP == 10
    assert _SENT_UNIT_SPLIT.pattern == "[。！？!?\\n]"
    # ASCII period is not a global cue-unit separator.
    assert "." not in _SENT_UNIT_SPLIT.pattern.replace("!?", "")
