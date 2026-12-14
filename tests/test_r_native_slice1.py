"""R-Native slice 1 contracts (paste-text only, profile default off).

Engineering checks only. Not product Soft PASS, not an accuracy claim.
"""

from __future__ import annotations

import ast
import pathlib
import urllib.request

import pytest

from app.fuse import FuseComponent, classify_selected_failures, compute_headline
from app.lane_a import score_with_library
from app.r_native import guarded_compute_headline
from app.r_native.bom import describe_temperature, profile_bom
from app.r_native.headline import HK_ZH_HANT_CAL, headline_band_schema
from app.r_native.lane_a_binoculars import RUNTIME_ENV, WEIGHTS_DIR_ENV
from app.r_native.lane_a_stub import run_lane_a_stub
from app.r_native.lane_b_stub import apply_lane_b_annotation, run_lane_b_stub
from app.r_native.paste_text import run_paste_text
from app.r_native.profile import FLAG_AI_CHECK_R_NATIVE, PROFILE_ID, is_r_native_enabled

_APP_R_NATIVE = pathlib.Path(__file__).resolve().parents[1] / "app" / "r_native"
_TIP_SCORE_KEYS = (
    "score",
    "band",
    "confidence",
    "flags",
    "percent",
    "headline_percent",
    "headline_mode",
    "ai_probability",
)
_FETCH_TOKENS = (
    "urlopen",
    "urlretrieve",
    "hf_hub_download",
    "snapshot_download",
    "from binoculars",
    "import binoculars",
    "import requests",
    "import httpx",
    "PdfReader",
    "pypdf",
    "python-docx",
)


def _l0(percent: float | None) -> FuseComponent:
    return FuseComponent(id="l0", role="l0", percent=percent, status="ok")


def _lane_a(percent: float | None, *, component_id: str = "gptzero") -> FuseComponent:
    return FuseComponent(id=component_id, role="lane_a", percent=percent, status="ok", selected=True)


def _cases() -> dict[str, tuple[FuseComponent, list[FuseComponent]]]:
    return {
        "l0_only": (_l0(42.0), []),
        "weighted": (_l0(70.0), [_lane_a(80.0)]),
        "fail": (_l0(None), [_lane_a(80.0)]),
    }


def _r_native_sources() -> str:
    parts: list[str] = []
    for path in sorted(_APP_R_NATIVE.glob("*.py")):
        parts.append(path.read_text(encoding="utf-8"))
    return "\n".join(parts)


@pytest.mark.parametrize("raw", [None, "", "0", "false", "no", "off", "FALSE", " Off ", "maybe"])
def test_profile_flag_defaults_off(monkeypatch: pytest.MonkeyPatch, raw: str | None) -> None:
    if raw is None:
        monkeypatch.delenv(FLAG_AI_CHECK_R_NATIVE, raising=False)
    else:
        monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, raw)
    assert is_r_native_enabled() is False


@pytest.mark.parametrize("raw", ["1", "true", "yes", "on", "TRUE", " On "])
def test_profile_flag_on_truthy(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, raw)
    assert is_r_native_enabled() is True


@pytest.mark.parametrize("name", ["l0_only", "weighted", "fail"])
@pytest.mark.parametrize("raw", [None, "", "0", "false", "off"])
def test_profile_off_guarded_headline_matches_tip_fuse(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    raw: str | None,
) -> None:
    if raw is None:
        monkeypatch.delenv(FLAG_AI_CHECK_R_NATIVE, raising=False)
    else:
        monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, raw)
    l0, externals = _cases()[name]
    direct = compute_headline(l0, externals)
    wrapped = guarded_compute_headline(l0, externals)
    assert wrapped == direct
    assert wrapped["headline_mode"] == direct["headline_mode"]
    assert wrapped["headline_percent"] == direct["headline_percent"]


def test_profile_on_does_not_apply_tip_h2_to_binoculars_raw(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    l0 = _l0(40.0)
    binoculars = _lane_a(None, component_id="binoculars")
    tip_failures = classify_selected_failures([l0, binoculars])
    assert {item["id"] for item in tip_failures} == {"binoculars"}
    wrapped = guarded_compute_headline(l0, [binoculars])
    assert wrapped["applies_tip_h2_binoculars_whole_fail"] is False
    assert wrapped.get("headline_mode") != "fail"
    assert wrapped["headline_band"] is None
    assert wrapped["hk_zh_hant_cal"] is None
    assert wrapped["profile_id"] == PROFILE_ID
    assert wrapped["tip_fuse_applied"] is False


def test_profile_on_paste_text_does_not_fetch_weights(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    monkeypatch.delenv(WEIGHTS_DIR_ENV, raising=False)
    monkeypatch.delenv(RUNTIME_ENV, raising=False)

    def _forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("weight or network I/O")

    monkeypatch.setattr(pathlib.Path, "exists", _forbidden)
    monkeypatch.setattr(urllib.request, "urlopen", _forbidden)
    monkeypatch.setattr("app.lane_a.score_with_library", _forbidden)
    result = run_paste_text("這是一段學生貼上的草稿。")
    assert result["profile_id"] == PROFILE_ID
    assert result["ingest"]["kind"] == "paste-text"
    assert result["ingest"]["pdf_worker"] is False
    assert result["tip_fuse_applied"] is False
    assert result["applies_tip_h2_binoculars_whole_fail"] is False
    assert result["lane_a"]["status"] == "FAIL/HOLD"
    assert result["lane_a"]["weight_io"] is False
    assert result["lane_a"]["network"] is False
    assert score_with_library is not None


def test_r_native_sources_have_no_fetch_or_pdf_worker() -> None:
    source = _r_native_sources()
    for token in _FETCH_TOKENS:
        assert token not in source
    tree_ok = True
    for path in _APP_R_NATIVE.glob("*.py"):
        ast.parse(path.read_text(encoding="utf-8"))
    assert tree_ok is True


def test_lane_a_stub_is_fail_hold_without_io(monkeypatch: pytest.MonkeyPatch) -> None:
    def _forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("weight or network I/O")

    monkeypatch.setattr(pathlib.Path, "exists", _forbidden)
    monkeypatch.setattr(urllib.request, "urlopen", _forbidden)
    row = run_lane_a_stub("paste only")
    assert row["status"] == "FAIL/HOLD"
    assert row["result_status"] == "HOLD"
    assert row["raw_score"] is None
    assert row["ai_percent"] is None
    assert row["network"] is False
    assert row["weight_io"] is False
    assert row["applies_tip_h2_binoculars_whole_fail"] is False


def test_lane_b_does_not_write_tip_score_path() -> None:
    l0 = _l0(40.0)
    external = _lane_a(50.0)
    components = [l0, external]
    before = compute_headline(l0, [external])
    annotation = run_lane_b_stub("貼上的作業草稿")
    for key in _TIP_SCORE_KEYS:
        assert key not in annotation
    assert annotation["writes_tip_score_path"] is False
    hostile = {
        "kind": "annotation",
        "score": 99,
        "band": "high",
        "confidence": "high",
        "flags": ["ai"],
        "percent": 99,
        "headline_percent": 99,
        "headline_mode": "weighted",
        "ai_probability": 0.99,
    }
    returned = apply_lane_b_annotation(components, hostile)
    assert returned == components
    assert [item.percent for item in returned] == [40.0, 50.0]
    assert compute_headline(l0, [external]) == before


def test_headline_band_schema_keeps_hk_cal_null_and_tip_percent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(FLAG_AI_CHECK_R_NATIVE, raising=False)
    assert HK_ZH_HANT_CAL is None
    schema = headline_band_schema(result_status="HOLD")
    assert "headline_band" in schema
    assert schema["headline_band"] is None
    assert schema["hk_zh_hant_cal"] is None
    assert schema["claims_ai_probability"] is False
    assert schema["ai_percent"] is None
    assert schema["ai_probability"] is None
    assert "headline_percent" not in schema
    l0, externals = _cases()["weighted"]
    direct = compute_headline(l0, externals)
    wrapped = guarded_compute_headline(l0, externals)
    assert wrapped["headline_mode"] == "weighted"
    assert wrapped["headline_percent"] == direct["headline_percent"]
    assert wrapped["headline_percent"] == 79


def test_bom_splits_temperature_keys_and_temp_0_is_not_official_best() -> None:
    record = profile_bom()
    assert "schema_temperature" in record
    assert "model_card_non_thinking_temperature" in record
    assert record["schema_temperature"] is not record["model_card_non_thinking_temperature"] or (
        record["schema_temperature"] is None and record["model_card_non_thinking_temperature"] is None
    )
    assert set(record) >= {
        "schema_temperature",
        "model_card_non_thinking_temperature",
        "think_flag",
        "seed",
        "runtime",
        "gguf_digest",
    }
    assert record["temp_0_is_official_best"] is False
    assert record["profile_id"] == PROFILE_ID
    labelled = describe_temperature(0.0)
    assert labelled["value"] == 0.0
    assert labelled["official_best"] is False
    card = record["model_card_non_thinking_temperature"]
    schema_temp = record["schema_temperature"]
    assert card != "official_best"
    assert schema_temp != "official_best"
