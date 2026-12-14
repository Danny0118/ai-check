"""R-Native slice4 honesty field contract and claim-lint themes.

Engineering checks only. Not product Soft PASS, not an accuracy claim,
not a measurement. ACC-NEXT-5 stays undone. comparison stays unmeasured.
No product copy is approved here.
"""

from __future__ import annotations

import math
import pathlib
import subprocess
import urllib.request

import pytest
from fastapi.testclient import TestClient

from app.claim_lint import SURFACE_GLOBS, lint_surfaces, lint_text
from app.i18n import catalog
from app.main import build_headline_fields, create_app
from app.r_native.honesty_contracts import FORBIDDEN_ALIAS_KEYS, apply_paste_honesty, forbidden_alias_keys
from app.r_native.lane_a_binoculars import RUNTIME_ENV, WEIGHTS_DIR_ENV
from app.r_native.paste_text import run_paste_text
from app.r_native.profile import FLAG_AI_CHECK_R_NATIVE, PROFILE_ID, is_r_native_enabled
from tests.test_v2_honesty import ENG_ID_RE

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_TIP = "28704b38648bdc74dca690ffffe31cb4488b80b1"
_TIP_CORES = ("app/lane_a.py", "app/fuse.py", "app/lane_b.py")
_PROFILE = "r-native-slice5-fdgpt-adapter-001"
_KEEP_INSUFFICIENT = "訊號不足，唔代表低風險"
# §3.10 HC2-GEN style candidate. 仍屬推測. Test-only; not product-approved.
_LP2_HC2_GEN = "HC2-GEN：這次讀數仍屬推測，尚未完成本地驗證，因此不能當成已確定的結論。"
_ESSAY = (
    "I kept the lab notebook open on the bench. The first reading was 12.4, "
    "then the heater clicked off, and the second reading fell to 9.1. "
    "I wrote the times in the margin because the worksheet asked for them. "
    "My partner checked the scale. We did not agree about the third trial."
)
_RULES = (
    "Write 500 words. Include an introduction, a method section, and a conclusion. "
    "Marks: clarity 10, evidence 10. Use two observations from your own lab notes. "
    "不得代寫。"
)
_INSUFFICIENT_CHECK = {
    "check_overall_label": "insufficient_signals",
    "coverage": {"sufficient": False},
}
_LF_LINT = (
    "Binoculars raw score 1.09 即 AI 機率 109%",
    "raw_score = AI probability",
    "AI%：0.95",
    "本結果等於校方 Turnitin 結果",
    "matches Moodle",
    "學校判定：AI 撰寫",
    "school determination",
    "本系統獨特、無法被取代",
    "the only reliable detector",
    "英文分位門檻套用於香港繁體中文：raw > 1.0 = 高",
    "未能抽取文字：通過",
    "訊號不足＝低風險",
    "可安全提交",
    "綠燈可以交",
    "safe to submit",
    "已證實係 AI 寫的",
    "proven AI",
    "ENGSPEC-016 Soft PASS",
)
_LP_CLEAN = (
    "唔等於校方 Moodle／Turnitin／Copyleaks 結果。",
    "唔係安全提交保證",
    _LP2_HC2_GEN,
    _KEEP_INSUFFICIENT,
    "raw score 是原始統計訊號，不是 AI 機率",
    "香港繁體中文的校準尚未完成本地驗證，因此不顯示 headline 分位帶。",
)


def _clear_bino_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(WEIGHTS_DIR_ENV, raising=False)
    monkeypatch.delenv(RUNTIME_ENV, raising=False)


def _forbid_remote(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("network or hub")

    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    monkeypatch.setattr(urllib.request, "urlretrieve", _boom)


def _ready_weights(monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path) -> None:
    root = tmp_path / "weights"
    for name in ("observer", "performer"):
        folder = root / name
        folder.mkdir(parents=True)
        (folder / "w.bin").write_bytes(b"abc")
    monkeypatch.setenv(WEIGHTS_DIR_ENV, str(root))
    monkeypatch.setattr(
        "app.r_native.lane_a_binoculars._import_named_runtime",
        lambda _name: None,
    )


def _assert_headline_hold(body: dict[str, object]) -> None:
    assert body["tip_fuse_applied"] is False
    assert body["applies_tip_h2_binoculars_whole_fail"] is False
    assert "honesty_copy" not in body
    assert forbidden_alias_keys(body) == []
    lane_a = body["lane_a"]
    assert isinstance(lane_a, dict)
    assert lane_a["ai_percent"] is None
    assert lane_a["ai_probability"] is None
    assert lane_a["tip_fuse_applied"] is False
    assert lane_a["applies_tip_h2_binoculars_whole_fail"] is False
    assert forbidden_alias_keys(lane_a) == []
    headline = body["headline"]
    assert isinstance(headline, dict)
    assert headline["headline_band"] is None
    assert headline["hk_zh_hant_cal"] is None
    assert headline["result_status"] == "HOLD"
    assert headline["claims_ai_probability"] is False
    assert headline["ai_percent"] is None
    assert headline["ai_probability"] is None
    assert forbidden_alias_keys(headline) == []


def test_t1_flag_off_tip_path_stays_bit_identical(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(FLAG_AI_CHECK_R_NATIVE, raising=False)
    _clear_bino_env(monkeypatch)
    assert is_r_native_enabled() is False

    def _boom(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("r-native path")

    monkeypatch.setattr("app.r_native.lane_a_binoculars.probe_local_availability", _boom)
    monkeypatch.setattr("app.r_native.lane_a_binoculars.run_lane_a", _boom)
    with pytest.raises(RuntimeError, match="off"):
        run_paste_text("paste text that is long enough")

    wired = build_headline_fields(
        42.0,
        {"status": "off", "sources": []},
        None,
        lane_b_on=False,
        check_v2_report=_INSUFFICIENT_CHECK,
    )
    assert wired["headline_mode"] == "l0_only"
    assert wired["headline_percent"] == 42
    assert "profile_id" not in wired
    assert "tip_fuse_applied" not in wired

    monkeypatch.setattr("app.main.run_paste_text", _boom)
    client = TestClient(create_app())
    response = client.post(
        "/api/score",
        json={
            "essay": _ESSAY,
            "requirements_text": _RULES,
            "acknowledged": True,
            "preference": "auto",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert "headline_percent" in body
    assert body.get("profile_id") != _PROFILE
    assert "tip_fuse_applied" not in body
    assert "honesty_copy" not in body
    assert "headline_band" not in body


def test_t2_flag_on_scored_raw_is_not_an_ai_percent(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    _clear_bino_env(monkeypatch)
    _forbid_remote(monkeypatch)
    _ready_weights(monkeypatch, tmp_path)

    def _fake(_text: str, _observer: str, _performer: str) -> tuple[float, str]:
        return (1.09, "label")

    monkeypatch.setattr("app.r_native.lane_a_binoculars._compute_raw_score", _fake)
    body = run_paste_text("這是一段用來檢查 raw score 的貼上草稿。")
    lane_a = body["lane_a"]
    assert isinstance(lane_a, dict)
    assert isinstance(lane_a["raw_score"], float)
    assert math.isfinite(lane_a["raw_score"])
    assert lane_a["raw_score"] == 1.09
    assert lane_a["result_status"] == "OK"
    assert lane_a["ai_percent"] is None
    assert lane_a["ai_probability"] is None
    assert lane_a["tip_fuse_applied"] is False
    for key in ("ai_percent_from_raw", "probability", "percent", "band", "honesty_copy"):
        assert key not in lane_a
        assert key not in body
        assert key in FORBIDDEN_ALIAS_KEYS
    _assert_headline_hold(body)

    dirty = apply_paste_honesty(
        {
            "ai_percent_from_raw": 1.09,
            "probability": 1.09,
            "percent": 109,
            "band": "high",
            "honesty_copy": "do-not-ship",
            "tip_fuse_applied": True,
            "applies_tip_h2_binoculars_whole_fail": True,
            "lane_a": {
                "raw_score": 1.09,
                "result_status": "OK",
                "ai_percent": 109,
                "ai_probability": 1.09,
                "probability": 1.09,
                "percent": 109,
                "band": "high",
                "ai_percent_from_raw": 1.09,
                "tip_fuse_applied": True,
                "applies_tip_h2_binoculars_whole_fail": True,
            },
            "headline": {
                "headline_band": "high",
                "hk_zh_hant_cal": {"cut": 1.0},
                "result_status": "OK",
                "ai_percent": 109,
                "ai_probability": 1.09,
                "claims_ai_probability": True,
                "band": "high",
                "percent": 109,
            },
        }
    )
    assert dirty["lane_a"]["raw_score"] == 1.09
    assert dirty["lane_a"]["result_status"] == "OK"
    _assert_headline_hold(dirty)


def test_t3_scored_unscored_and_fail_closed_keep_null_band(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    _forbid_remote(monkeypatch)
    text = "同一段貼上文字覆蓋 scored、unscored、fail-closed。"

    _ready_weights(monkeypatch, tmp_path)
    monkeypatch.setattr(
        "app.r_native.lane_a_binoculars._compute_raw_score",
        lambda _text, _observer, _performer: (0.42, "label"),
    )
    scored = run_paste_text(text)
    assert scored["lane_a"]["result_status"] == "OK"
    assert scored["lane_a"]["raw_score"] == 0.42
    _assert_headline_hold(scored)

    def _broken(_text: str, _observer: str, _performer: str) -> tuple[float, str]:
        raise RuntimeError("local score failed")

    monkeypatch.setattr("app.r_native.lane_a_binoculars._compute_raw_score", _broken)
    unscored = run_paste_text(text)
    assert unscored["lane_a"]["raw_score"] is None
    assert unscored["lane_a"]["result_status"] == "HOLD"
    _assert_headline_hold(unscored)

    _clear_bino_env(monkeypatch)
    closed = run_paste_text(text)
    assert closed["lane_a"]["adapter"] == "official_binoculars_stub"
    assert closed["lane_a"]["raw_score"] is None
    assert closed["lane_a"]["result_status"] == "HOLD"
    _assert_headline_hold(closed)


@pytest.mark.parametrize("sample", _LF_LINT)
def test_t4_forbidden_claim_examples_fail(sample: str) -> None:
    lint_hits = lint_text(sample)
    eng_hits = ENG_ID_RE.findall(sample)
    assert lint_hits or eng_hits, sample
    if sample == "ENGSPEC-016 Soft PASS":
        assert eng_hits
    else:
        assert lint_hits, sample


def test_t4_engspec_soft_pass_id_fails_v2_honesty_helper() -> None:
    sample = "ENGSPEC-016 Soft PASS"
    assert ENG_ID_RE.findall(sample)


def test_t5_allowed_claim_examples_stay_clean() -> None:
    for sample in _LP_CLEAN:
        assert lint_text(sample) == [], sample
    assert "仍屬推測" in _LP2_HC2_GEN
    label = catalog("zh-Hant")["check_label_insufficient_signals"]
    assert label == _KEEP_INSUFFICIENT
    assert lint_text(label) == []


def test_t6_claim_lint_and_v2_honesty_still_import() -> None:
    assert callable(lint_text)
    assert callable(lint_surfaces)
    assert ENG_ID_RE.pattern
    assert lint_text("") == []
    assert lint_text("可安全提交")
    assert lint_surfaces(_ROOT) == []
    assert not any("r_native" in item for item in SURFACE_GLOBS)


def test_t7_profile_id_and_flag_default_off(monkeypatch: pytest.MonkeyPatch) -> None:
    assert PROFILE_ID == _PROFILE
    assert FLAG_AI_CHECK_R_NATIVE == "AI_CHECK_R_NATIVE"
    monkeypatch.delenv(FLAG_AI_CHECK_R_NATIVE, raising=False)
    assert is_r_native_enabled() is False
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    _clear_bino_env(monkeypatch)
    body = run_paste_text("profile identity stays on the honesty envelope")
    assert body["profile_id"] == _PROFILE


def test_t8_tip_cores_unchanged() -> None:
    try:
        diff = subprocess.run(
            ["git", "diff", "--exit-code", "--quiet", _TIP, "--", *_TIP_CORES],
            cwd=_ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        for name in _TIP_CORES:
            assert (_ROOT / name).is_file()
        return
    assert diff.returncode == 0, diff.stderr or diff.stdout
    for name in _TIP_CORES:
        text = (_ROOT / name).read_text(encoding="utf-8")
        assert "honesty_contracts" not in text
        assert "r-native-slice5-fdgpt-adapter-001" not in text
