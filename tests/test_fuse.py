"""Pure F-WEIGHTED fuse math (WI-001). Soft PASS ≠ product Soft PASS."""

from __future__ import annotations

from dataclasses import asdict

import pytest

from app.check_v2.band_map import CHECK_SIGNAL_PERCENT, map_check_signal_percent
from app.fuse import (
    DELTA_PP,
    EXTERNAL_MASS,
    FUSE_RULE_ID,
    W_L0,
    FuseComponent,
    classify_selected_failures,
    compute_headline,
    is_usable,
    usable_percent,
)


def _l0(percent: float, *, component_id: str = "l0") -> FuseComponent:
    return FuseComponent(id=component_id, role="l0", percent=percent, status="ok")


def _a(percent: float | None, *, component_id: str = "gptzero", status: str = "ok") -> FuseComponent:
    return FuseComponent(id=component_id, role="lane_a", percent=percent, status=status)


def _assist(percent: float | None, *, component_id: str = "assist", status: str = "ok") -> FuseComponent:
    return FuseComponent(id=component_id, role="assist", percent=percent, status=status)


def _check(percent: float | None, *, status: str = "ok") -> FuseComponent:
    return FuseComponent(id="check_v2", role="check_v2", percent=percent, status=status)


# --- D13: usable / normalize ---


def test_d13_is_usable_accepts_percent_and_probability() -> None:
    assert is_usable(_a(0.0))
    assert is_usable(_a(100.0))
    assert is_usable(_a(50.0))
    assert is_usable(_a(0.5))  # probability → 50
    assert not is_usable(_a(None))
    assert not is_usable(_a(-1.0))
    assert not is_usable(_a(100.1))
    assert not is_usable(FuseComponent(id="x", role="lane_a", percent="na", status="ok"))  # type: ignore[arg-type]


# --- D0 / C0: no fuse ---


def test_d0_c0_l0_only_when_no_usable_externals() -> None:
    result = compute_headline(_l0(42.0), [])
    assert result["headline_mode"] == "l0_only"
    assert result["headline_percent"] == 42.0
    assert result["fuse_rule_id"] is None
    assert result["weights"] == {}
    assert result["conflict"]["severe"] is False
    assert result["headline_percent_weighted"] is None


# --- D1 / C1: L0 + Lane A ---


def test_d1_c1_weighted_when_gap_below_delta() -> None:
    result = compute_headline(_l0(70.0), [_a(80.0)])
    assert result["headline_mode"] == "weighted"
    assert result["fuse_rule_id"] == FUSE_RULE_ID
    # round(0.1*70 + 0.9*80) = round(79) = 79
    assert result["headline_percent"] == 79
    assert result["weights"]["l0"] == W_L0
    assert result["weights"]["gptzero"] == EXTERNAL_MASS
    assert abs(sum(result["weights"].values()) - 1.0) < 1e-12
    assert result["conflict"]["severe"] is False
    assert result["headline_percent_weighted"] is None


# --- D2 / C2: L0 + assist ---


def test_d2_c2_weighted_assist_only() -> None:
    result = compute_headline(_l0(50.0), [_assist(60.0)])
    assert result["headline_mode"] == "weighted"
    assert result["fuse_rule_id"] == FUSE_RULE_ID
    # round(0.1*50 + 0.9*60) = 59
    assert result["headline_percent"] == 59
    assert result["weights"] == {"l0": 0.1, "assist": 0.9}
    assert result["conflict"]["severe"] is False


# --- D3 / C3: L0 + A + assist ---


def test_d3_c3_external_mass_split_equally() -> None:
    result = compute_headline(_l0(50.0), [_a(55.0), _assist(60.0)])
    assert result["headline_mode"] == "weighted"
    # mean(E)=57.5; round(0.1*50 + 0.9*57.5) = round(56.75) = 57
    assert result["headline_percent"] == 57
    assert result["weights"]["l0"] == 0.1
    assert result["weights"]["gptzero"] == 0.45
    assert result["weights"]["assist"] == 0.45
    assert abs(sum(result["weights"].values()) - 1.0) < 1e-12


# --- D5: pro_override when severe gap + usable Lane A ---


def test_d5_pro_override_mean_lane_a_only() -> None:
    result = compute_headline(_l0(20.0), [_a(70.0, component_id="gptzero"), _a(90.0, component_id="copyleaks")])
    assert result["conflict"]["severe"] is True
    assert result["conflict"]["gap_pp"] == 70.0
    assert result["headline_mode"] == "pro_override"
    assert result["fuse_rule_id"] == FUSE_RULE_ID
    # mean(usable A) = 80
    assert result["headline_percent"] == 80
    # audit weighted: round(0.1*20 + 0.9*mean(80)) = round(2+72) = 74
    assert result["headline_percent_weighted"] == 74
    assert result["weights"]["l0"] == 0.1
    assert abs(sum(result["weights"].values()) - 1.0) < 1e-12


# --- D6: C2 severe gap keeps weighted (no Lane A) ---


def test_d6_c2_severe_gap_keeps_weighted() -> None:
    result = compute_headline(_l0(20.0), [_assist(80.0)])
    assert result["conflict"]["severe"] is True
    assert result["conflict"]["gap_pp"] >= DELTA_PP
    assert result["headline_mode"] == "weighted"
    assert result["fuse_rule_id"] == FUSE_RULE_ID
    # round(0.1*20 + 0.9*80) = 74
    assert result["headline_percent"] == 74
    assert result["headline_percent_weighted"] is None


# --- D11: weights always sum to 1 on fused paths ---


def test_d11_weight_sum_is_one_for_k_externals() -> None:
    for externals in (
        [_a(40.0)],
        [_assist(40.0)],
        [_a(40.0), _assist(50.0)],
        [_a(40.0, component_id="gptzero"), _a(50.0, component_id="copyleaks"), _assist(60.0)],
    ):
        result = compute_headline(_l0(45.0), externals)
        assert result["headline_mode"] in {"weighted", "pro_override"}
        assert abs(sum(result["weights"].values()) - 1.0) < 1e-12
        assert result["weights"]["l0"] == W_L0
        k = len(externals)
        for component in externals:
            assert abs(result["weights"][component.id] - EXTERNAL_MASS / k) < 1e-12


# --- Fail helpers (selected but non-usable) ---


def test_classify_selected_non_usable_as_failures() -> None:
    components = [
        _l0(30.0),
        _a(None, component_id="binoculars", status="ok"),
        _a(80.0, component_id="gptzero"),
        FuseComponent(id="assist", role="assist", percent=None, status="error", selected=True),
        FuseComponent(id="off", role="lane_a", percent=None, status="off", selected=False),
    ]
    failures = classify_selected_failures(components)
    ids = {item["id"] for item in failures}
    assert ids == {"binoculars", "assist"}
    assert all(item["reason"] == "non_usable_percent" for item in failures)


# --- ENGSPEC-015 §4.2–4.4: check_v2 joins E (A15-05 / ES15-IR-02) ---


@pytest.mark.parametrize("label", sorted(CHECK_SIGNAL_PERCENT))
def test_check_v2_band_percent_recovered_on_percent_scale(label: str) -> None:
    mapped = map_check_signal_percent(label)
    assert mapped is not None
    assert usable_percent(_check(mapped)) == float(mapped)
    assert is_usable(_check(mapped))


def test_check_v2_low_values_are_percent_not_probability() -> None:
    assert usable_percent(_check(1)) == 1.0
    assert usable_percent(_check(0.5)) == 0.5
    assert not is_usable(_check(None))
    assert not is_usable(_check(100.1))


def test_check_v2_dict_role_is_kept() -> None:
    result = compute_headline(_l0(45.0), [{"id": "check_v2", "role": "check_v2", "percent": 55}])
    assert result["weights"] == {"l0": W_L0, "check_v2": EXTERNAL_MASS}
    assert result["conflict"]["components"][1]["role"] == "check_v2"


def test_m0_absent_check_keeps_prior_behaviour() -> None:
    assert compute_headline(_l0(42.0), [])["headline_mode"] == "l0_only"
    with_a = compute_headline(_l0(70.0), [_a(80.0)])
    assert with_a["headline_percent"] == 79
    assert with_a["weights"] == {"l0": W_L0, "gptzero": EXTERNAL_MASS}


def test_m1_check_alone_takes_full_external_mass() -> None:
    result = compute_headline(_l0(45.0), [_check(55)])
    assert result["headline_mode"] == "weighted"
    assert result["fuse_rule_id"] == FUSE_RULE_ID
    # 0.1*45 + 0.9*55 = 54
    assert result["headline_percent"] == 54
    assert result["weights"] == {"l0": 0.1, "check_v2": 0.9}


def test_m2_lane_a_and_check_split_equally() -> None:
    result = compute_headline(_l0(50.0), [_a(60.0), _check(55)])
    assert result["headline_mode"] == "weighted"
    # mean(E)=57.5; 0.1*50 + 0.9*57.5 = 56.75 → 57
    assert result["headline_percent"] == 57
    assert result["weights"] == {"l0": 0.1, "gptzero": 0.45, "check_v2": 0.45}


def test_m3_assist_and_check_split_equally() -> None:
    result = compute_headline(_l0(50.0), [_assist(60.0), _check(55)])
    assert result["headline_mode"] == "weighted"
    assert result["headline_percent"] == 57
    assert result["weights"] == {"l0": 0.1, "assist": 0.45, "check_v2": 0.45}


def test_m4_lane_a_assist_check_weights_sum_to_one() -> None:
    externals = [_a(50.0), _assist(60.0), _check(55)]
    result = compute_headline(_l0(50.0), externals)
    assert result["headline_mode"] == "weighted"
    # mean(E)=55; 0.1*50 + 0.9*55 = 54.5 → round-half-even 54
    assert result["headline_percent"] == int(round(W_L0 * 50.0 + EXTERNAL_MASS * 55.0))
    assert result["weights"]["l0"] == W_L0
    for component in externals:
        assert abs(result["weights"][component.id] - EXTERNAL_MASS / 3) < 1e-12
    assert abs(sum(result["weights"].values()) - 1.0) < 1e-12


def test_m5_selected_check_hard_error_is_failure() -> None:
    failures = classify_selected_failures([_l0(30.0), _a(80.0), _check(None, status="error")])
    assert failures == [
        {"id": "check_v2", "role": "check_v2", "status": "error", "reason": "non_usable_percent"}
    ]


def test_m6_severe_gap_overrides_to_lane_a_only_and_lists_check() -> None:
    result = compute_headline(_l0(20.0), [_a(90.0), _check(85)])
    assert result["conflict"]["severe"] is True
    assert result["headline_mode"] == "pro_override"
    assert result["headline_percent"] == 90
    # audit: 0.1*20 + 0.9*87.5 = 80.75 → 81
    assert result["headline_percent_weighted"] == 81
    assert "check_v2" in {item["id"] for item in result["conflict"]["components"]}
    assert abs(sum(result["weights"].values()) - 1.0) < 1e-12


def test_severe_gap_with_check_but_no_lane_a_keeps_weighted() -> None:
    result = compute_headline(_l0(15.0), [_check(85)])
    assert result["conflict"]["severe"] is True
    assert result["headline_mode"] == "weighted"
    # 0.1*15 + 0.9*85 = 78
    assert result["headline_percent"] == 78
    assert result["headline_percent_weighted"] is None


def test_h4_fuse_output_makes_no_adjudication_claim() -> None:
    for externals in ([_check(85)], [_a(90.0), _check(85)], []):
        result = compute_headline(_l0(20.0), externals)
        assert result.get("is_adjudication") in (None, False)


# --- A17-10: highlight / verify_judge payloads are not fuse inputs ---

_H1_H4_KEYS = (
    "headline_percent",
    "headline_mode",
    "fuse_rule_id",
    "weights",
    "conflict",
    "headline_percent_weighted",
)

_HIGHLIGHT_JUDGE_NOISE = {
    "highlight": {
        "spans": [{"start": 0, "end": 4, "text": "I ke", "paint": "fluorescent"}],
        "evidence_status": "ok",
    },
    "highlights": {
        "schema": "ai-check-highlights-v0",
        "sources": [{"source_id": "gptzero", "spans": [{"text": "noise"}], "evidence_status": "ok"}],
    },
    "verify_judge": {"used": True, "status": "failed", "label": "有支援", "score": 0},
}


def _with_highlight_and_judge(component: FuseComponent) -> dict[str, object]:
    return {**asdict(component), **_HIGHLIGHT_JUDGE_NOISE}


def test_a17_10_highlight_and_verify_judge_leave_headline_and_h1_h4() -> None:
    """A17-10: same lane numbers, with or without highlight / verify_judge, keep H1–H4.

    L0-only, a usable Lane A (gap under Δ), a severe Lane A (H3 pro_override), and Check-in-E.
    """
    shapes: dict[str, tuple[FuseComponent, list[FuseComponent], str, object]] = {
        "l0_only": (_l0(42.0), [], "l0_only", 42.0),
        "lane_a": (_l0(70.0), [_a(80.0)], "weighted", 79),
        "lane_a_severe": (_l0(20.0), [_a(90.0)], "pro_override", 90),
        "check_in_e": (_l0(45.0), [_check(55)], "weighted", 54),
    }
    for name, (l0, externals, mode, percent) in shapes.items():
        bare = compute_headline(l0, externals)
        dirty = compute_headline(
            _with_highlight_and_judge(l0),
            [_with_highlight_and_judge(item) for item in externals],
        )
        assert bare["headline_mode"] == mode, name
        assert bare["headline_percent"] == percent, name
        for key in _H1_H4_KEYS:
            assert bare[key] == dirty[key], (name, key)
        assert bare.get("is_adjudication") in (None, False)
        assert dirty.get("is_adjudication") in (None, False)
        if mode == "pro_override":
            assert bare["headline_percent_weighted"] == 83
            assert bare["conflict"]["severe"] is True
        elif mode == "weighted":
            assert bare["weights"]["l0"] == W_L0
            assert abs(sum(bare["weights"].values()) - 1.0) < 1e-12
            assert bare["headline_percent_weighted"] is None
        else:
            assert bare["weights"] == {}
            assert bare["fuse_rule_id"] is None
            assert bare["headline_percent_weighted"] is None
