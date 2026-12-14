"""R-Native slice 2 wire: score HTTP early branch and guarded headline.

Engineering checks only. Not product Soft PASS, not an accuracy claim.
"""

from __future__ import annotations

import pathlib
import urllib.request

import pytest
from fastapi.testclient import TestClient

from app.fuse import FuseComponent, classify_selected_failures, compute_headline
from app.main import (
    _assist_component,
    _check_v2_component,
    _component_snapshot,
    _lane_a_components,
    build_headline_fields,
    create_app,
)
from app.normalize import normalize_essay
from app.r_native.lane_a_binoculars import RUNTIME_ENV, WEIGHTS_DIR_ENV
from app.r_native.paste_text import run_paste_text
from app.r_native.profile import FLAG_AI_CHECK_R_NATIVE, PROFILE_ID, is_r_native_enabled

ESSAY = (
    "I kept the lab notebook open on the bench. The first reading was 12.4, "
    "then the heater clicked off, and the second reading fell to 9.1. "
    "I wrote the times in the margin because the worksheet asked for them. "
    "My partner checked the scale. We did not agree about the third trial."
)
RULES = (
    "Write 500 words. Include an introduction, a method section, and a conclusion. "
    "Marks: clarity 10, evidence 10. Use two observations from your own lab notes. "
    "不得代寫。"
)
_INSUFFICIENT = {
    "check_overall_label": "insufficient_signals",
    "coverage": {"sufficient": False},
}
_FROZEN = {
    "l0_only": (
        42.0,
        {"status": "off", "sources": []},
        _INSUFFICIENT,
    ),
    "weighted": (
        70.0,
        {
            "status": "ok",
            "sources": [{"provider": "gptzero", "status": "ok", "ai_probability": 0.8}],
        },
        _INSUFFICIENT,
    ),
    "fail-like": (
        42.0,
        {
            "status": "error",
            "sources": [{"provider": "gptzero", "status": "error", "ai_probability": None}],
        },
        _INSUFFICIENT,
    ),
}
_TIP_LANE_B_SCORE_KEYS = ("score", "band", "confidence", "flags")
_TIP_CHROME_KEYS = (
    "score",
    "detection",
    "advice",
    "tips",
    "tips_blocked",
    "check_v2",
    "highlights",
    "headline_percent",
    "headline_mode",
)


def _score(client: TestClient, **overrides: object) -> object:
    body: dict[str, object] = {
        "essay": ESSAY,
        "requirements_text": RULES,
        "acknowledged": True,
        "preference": "auto",
    }
    body.update(overrides)
    return client.post("/api/score", json=body)


def _tip_compute_headline_path(
    l0_percent: float,
    lane_a_result: dict[str, object],
    assist_reading: dict[str, object] | None,
    *,
    lane_b_on: bool,
    check_v2_report: dict[str, object] | None,
) -> dict[str, object]:
    """Tip assembler with ``compute_headline`` at the fuse call. Flag-off oracle."""
    l0 = FuseComponent(id="l0", role="l0", percent=float(l0_percent), status="ok", selected=True)
    components: list[FuseComponent] = [l0, *_lane_a_components(lane_a_result)]
    assist = _assist_component(assist_reading, lane_b_on=lane_b_on)
    if assist is not None:
        components.append(assist)
    check_signal = _check_v2_component(check_v2_report)
    if check_signal is not None:
        components.append(check_signal)
    snapshots = [_component_snapshot(item) for item in components]
    failures = classify_selected_failures(components)
    if failures:
        return {
            "headline_mode": "fail",
            "headline_percent": None,
            "fuse_rule_id": None,
            "weights": {},
            "conflict": {"severe": False, "gap_pp": 0.0, "components": []},
            "headline_percent_weighted": None,
            "detection_status": "fail",
            "failures": failures,
            "headline_components": snapshots,
        }
    externals = [item for item in components if item.role != "l0"]
    fused = compute_headline(l0, externals)
    return {
        **fused,
        "detection_status": "ok",
        "failures": [],
        "headline_components": snapshots,
    }


@pytest.mark.parametrize("name", ["l0_only", "weighted", "fail-like"])
@pytest.mark.parametrize("raw", [None, "", "0", "false", "off"])
def test_flag_off_build_headline_fields_matches_tip_compute_headline(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    raw: str | None,
) -> None:
    if raw is None:
        monkeypatch.delenv(FLAG_AI_CHECK_R_NATIVE, raising=False)
    else:
        monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, raw)
    assert is_r_native_enabled() is False
    l0_percent, lane_a, check = _FROZEN[name]
    wired = build_headline_fields(
        l0_percent,
        lane_a,
        None,
        lane_b_on=False,
        check_v2_report=check,
    )
    tip = _tip_compute_headline_path(
        l0_percent,
        lane_a,
        None,
        lane_b_on=False,
        check_v2_report=check,
    )
    assert wired == tip


def test_flag_on_score_returns_r_native_envelope(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    monkeypatch.delenv(WEIGHTS_DIR_ENV, raising=False)
    monkeypatch.delenv(RUNTIME_ENV, raising=False)
    assert len(ESSAY) >= 20
    client = TestClient(create_app())
    response = _score(client)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    expected = run_paste_text(normalize_essay(ESSAY))
    assert body == expected
    assert body["profile_id"] == PROFILE_ID
    assert body["tip_fuse_applied"] is False
    assert body["applies_tip_h2_binoculars_whole_fail"] is False
    assert "headline_band" in body["headline"]
    assert body["headline"]["headline_band"] is None
    assert body["headline"]["hk_zh_hant_cal"] is None
    assert body["headline"]["ai_percent"] is None
    assert body["headline"]["ai_probability"] is None
    assert body["headline"]["claims_ai_probability"] is False
    assert "headline_percent" not in body
    assert "headline_percent" not in body["headline"]
    for key in _TIP_CHROME_KEYS:
        assert key not in body


def test_flag_on_score_does_not_enter_tip_lanes_or_weight_io(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    monkeypatch.delenv(WEIGHTS_DIR_ENV, raising=False)
    monkeypatch.delenv(RUNTIME_ENV, raising=False)
    client = TestClient(create_app())

    def _forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("tip lane or weight I/O")

    monkeypatch.setattr("app.main.run_lane_a", _forbidden)
    monkeypatch.setattr("app.main.run_lane_b", _forbidden)
    monkeypatch.setattr("app.main.run_ladder", _forbidden)
    monkeypatch.setattr(pathlib.Path, "exists", _forbidden)
    monkeypatch.setattr(urllib.request, "urlopen", _forbidden)
    monkeypatch.setattr("app.lane_a.score_with_library", _forbidden)
    response = _score(client)
    assert response.status_code == 200
    body = response.json()
    assert body["profile_id"] == PROFILE_ID
    assert body["tip_fuse_applied"] is False
    assert body["ingest"]["kind"] == "paste-text"
    assert body["lane_a"]["weight_io"] is False
    assert body["lane_a"]["network"] is False


def test_flag_on_lane_b_stub_does_not_write_tip_score_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    monkeypatch.delenv(WEIGHTS_DIR_ENV, raising=False)
    monkeypatch.delenv(RUNTIME_ENV, raising=False)
    client = TestClient(create_app())
    response = _score(client)
    assert response.status_code == 200
    lane_b = response.json()["lane_b"]
    assert lane_b["writes_tip_score_path"] is False
    assert lane_b["kind"] == "annotation"
    for key in _TIP_LANE_B_SCORE_KEYS:
        assert key not in lane_b
