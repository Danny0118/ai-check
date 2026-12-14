"""ENGSPEC-013 §3.3–3.4 pure Check synthesis (WI-001), amended by DELTA-001 §1 (WI-F01).

Fixture matrix (effective scores; "-" = stub/missing):

| case                          | F | W | S | C | M | label                | rule exercised                           |
|-------------------------------|---|---|---|---|---|----------------------|------------------------------------------|
| s_m_only_stubs                | - | - | 3 | - | 3 | insufficient_signals | coverage gate: no F/W, only 2 measured   |
| s_c_m_only (T-CK-03)          | - | - | 3 | 3 | 3 | insufficient_signals | coverage gate: F or W must be measured   |
| f_s_c_low (T-CK-04)           | 1 | - | 1 | 1 | - | low                  | sufficient coverage -> evidence-based low|
| m_alone_w_f_zero              | 0 | 0 | 0 | 0 | 3 | low                  | M cannot alone produce high              |
| s_c_only (INV-SC-NOT-HIGH)    | 0 | 0 | 3 | 3 | 0 | mid_uncertain        | W=F=0 and only S/C -> never high         |
| sum_3 / sum_4 / sum_7 / sum_8 | . | . | . | . | . | low/mid/mid/high     | sum bands                                |
| missing_high                  | 2 | 2 | 2 | 2 | - | mid_uncertain        | missing data -> one band down            |
| f_traces                      | 3 | 2 | 1 | 0 | 2 | mid_uncertain        | F>=2 and S+C low -> processing traces    |
| w_family (T-CK-05)            | - | 3 | - | - | - | high                 | W=3 precedes gate, family named, not proof|
"""

from __future__ import annotations

import itertools
import json

import pytest
from fastapi.testclient import TestClient

from app.check_v2 import CheckReport, Vote, VoteError, synthesize
from app.check_v2.schemas import (
    CANNOT_DO_PARTIAL,
    CHECK_LABELS,
    CHECK_OUTPUT_LABELS,
    CHECK_REPORT_KEYS,
    contains_forbidden_claim,
)
from app.check_v2.stubs import STUB_REASON, score_C, score_F, score_W
from app.check_v2.synthesis import _sum_band
from app.check_v2.wire import S_BANDS, band_score, build_check_votes, run_check
from app.l0_heuristic import METHOD_ID as L0_METHOD_ID
from app.l0_heuristic import score_text
from app.main import create_app

FAMILY = "example_family"


def ok(vote_id: str, score: int, **kwargs: object) -> Vote:
    if vote_id == "W" and score > 0:
        kwargs.setdefault("family", FAMILY)
    return Vote(id=vote_id, score=score, status="ok", reasons=(f"test:{vote_id}{score}",), **kwargs)  # type: ignore[arg-type]


def all_ok(f: int, w: int, s: int, c: int, m: int) -> list[Vote]:
    return [ok("F", f), ok("W", w), ok("S", s), ok("C", c), ok("M", m)]


def report_text(report: CheckReport) -> str:
    return json.dumps(report.as_dict(), ensure_ascii=False)


# --- stubs -----------------------------------------------------------------


@pytest.mark.parametrize("scorer, vote_id", [(score_F, "F"), (score_W, "W"), (score_C, "C")])
def test_stubs_are_stub_status_zero_score(scorer, vote_id):
    vote = scorer("some text")
    assert vote.id == vote_id
    assert vote.status == "stub"
    assert vote.score == 0
    assert STUB_REASON in vote.reasons


# --- S + M only / M weight -------------------------------------------------


def test_s_and_m_only_with_stubs_is_insufficient_signals():
    # ENGSPEC-013 §3.2 S+M-only ship line (which returned `low`) is superseded by DELTA-001 §1.2 (ES13D-IR-02).
    report = synthesize([score_F(), score_W(), score_C(), ok("S", 3), ok("M", 3)])
    assert report.check_overall_label == "insufficient_signals"
    assert report.confidence == "low"
    assert report.sum_effective == 3
    assert "m_capped_by_w_plus_f" in report.check_notes
    assert "insufficient_signals_coverage_gate" in report.check_notes
    assert CANNOT_DO_PARTIAL in report.cannot_do
    data = report.as_dict()
    assert data["coverage"] == {"measured": ["S", "M"], "sufficient": False}
    assert data["check_coverage"]["full_coverage"] is False
    assert data["check_coverage"]["stub_votes"] == ["F", "W", "C"]


def test_m_alone_with_w_plus_f_zero_is_not_high():
    report = synthesize(all_ok(0, 0, 0, 0, 3))
    assert report.check_overall_label == "low"
    assert report.sum_effective == 0
    assert "m_capped_by_w_plus_f" in report.check_notes


def test_m_contribution_capped_at_w_plus_f():
    report = synthesize(all_ok(1, 0, 3, 3, 3))
    assert report.sum_effective == 8
    assert report.check_overall_label == "high"


def test_s_and_c_only_is_at_most_mid():
    report = synthesize(all_ok(0, 0, 3, 3, 0))
    assert report.check_overall_label == "mid_uncertain"


@pytest.mark.parametrize("m", [0, 3])
def test_invariant_s_and_c_only_never_high(m):
    # INV-SC-NOT-HIGH (IR14-04): with W=F=0, M contributes 0 and S+C <= 6 < 8.
    report = synthesize(all_ok(0, 0, 3, 3, m))
    assert report.as_dict()["coverage"]["sufficient"] is True
    assert report.check_overall_label != "high"
    assert "capped_mid_s_c_only" not in report.check_notes


# --- coverage gate (DELTA-001 §1, WI-F01) ------------------------------------

PROBE_TEXT = "As an AI language model, I cannot browse the internet. " * 8


def test_ck01_probe_text_is_insufficient_signals_not_low():
    report = run_check(PROBE_TEXT)
    assert report["check_overall_label"] == "insufficient_signals"
    assert report["check_overall_label"] != "low"
    assert report["confidence"] == "low"
    assert report["coverage"] == {"measured": ["S"], "sufficient": False}
    assert CANNOT_DO_PARTIAL in report["cannot_do"]
    assert report["stability"] in {"standard", "medium", "low"}
    assert report["method_ids"][0] == "check_v2_synthesis_v0_1"
    assert all(vote["reasons"] for vote in report["votes"])


def test_ck01_direct_s3_with_stubs_is_insufficient_signals():
    report = synthesize([score_F(), score_W(), score_C(), ok("S", 3)])
    assert report.check_overall_label == "insufficient_signals"
    assert report.confidence == "low"
    assert report.as_dict()["coverage"] == {"measured": ["S"], "sufficient": False}


def test_ck03_s_c_m_without_f_or_w_is_insufficient_signals():
    report = synthesize([score_F(), score_W(), ok("S", 3), ok("C", 3), ok("M", 3)])
    assert report.check_overall_label == "insufficient_signals"
    assert report.as_dict()["coverage"] == {"measured": ["S", "C", "M"], "sufficient": False}


def test_ck04_f_s_c_measured_low_is_allowed():
    report = synthesize([ok("F", 1), score_W(), ok("S", 1), ok("C", 1)])
    assert report.check_overall_label == "low"
    assert report.as_dict()["coverage"] == {"measured": ["F", "S", "C"], "sufficient": True}
    assert "band_down_missing_data" in report.check_notes


def test_ck05_measured_w3_alone_is_high_with_capped_confidence():
    report = synthesize([score_F(), ok("W", 3), score_C()])
    data = report.as_dict()
    assert report.check_overall_label == "high"
    assert data["coverage"] == {"measured": ["W"], "sufficient": False}
    assert f"w_family:{FAMILY}" in report.check_notes
    assert report.confidence in {"mid", "low"}
    assert "insufficient_signals_coverage_gate" not in report.check_notes
    assert not contains_forbidden_claim(report_text(report))


def test_ck06_stub_zero_is_not_measured():
    report = synthesize([score_F(), ok("W", 0), ok("S", 0), score_C(), ok("M", 0)])
    measured = report.as_dict()["coverage"]["measured"]
    assert "F" not in measured
    assert "C" not in measured
    assert measured == ["W", "S", "M"]


_VOTE_STATES = ("ok0", "ok3", "stub", "missing", "error")


def _vote_in_state(vote_id: str, state: str) -> Vote:
    if state.startswith("ok"):
        return ok(vote_id, int(state[2:]))
    return Vote(id=vote_id, score=0, status=state)  # type: ignore[arg-type]


def test_property_insufficient_coverage_is_never_low():
    for states in itertools.product(_VOTE_STATES, repeat=5):
        votes = [_vote_in_state(vote_id, state) for vote_id, state in zip("FWSCM", states)]
        report = synthesize(votes)
        label = report.check_overall_label
        assert label in CHECK_OUTPUT_LABELS
        if report.as_dict()["coverage"]["sufficient"]:
            assert label in CHECK_LABELS
        elif states[1] == "ok3":
            assert label == "high"
            assert report.confidence in {"mid", "low"}
        else:
            assert label == "insufficient_signals", states
            assert report.confidence == "low"


# --- sum bands ---------------------------------------------------------------


@pytest.mark.parametrize(
    "scores, label",
    [
        ((0, 0, 0, 0, 0), "low"),
        ((1, 0, 1, 1, 0), "low"),
        ((1, 0, 2, 1, 0), "mid_uncertain"),
        ((1, 1, 2, 2, 1), "mid_uncertain"),
        ((2, 2, 2, 2, 0), "high"),
    ],
)
def test_sum_bands(scores, label):
    assert synthesize(all_ok(*scores)).check_overall_label == label


def test_sum_eight_needs_two_strong_votes():
    assert _sum_band(8, 1) == "mid_uncertain"
    assert _sum_band(8, 2) == "high"


# --- missing data ------------------------------------------------------------


def test_missing_vote_moves_high_down_one_band():
    report = synthesize([ok("F", 2), ok("W", 2), ok("S", 2), ok("C", 2)])
    assert report.check_overall_label == "mid_uncertain"
    assert "band_down_missing_data" in report.check_notes
    assert report.as_dict()["check_coverage"]["missing_votes"] == ["M"]


def test_stub_vote_moves_mid_down_one_band():
    votes = [ok("F", 1), ok("W", 0), ok("S", 3), score_C(), ok("M", 1)]
    assert synthesize(votes).check_overall_label == "low"


def test_error_vote_counts_as_missing():
    votes = [ok("F", 2), ok("W", 2), ok("S", 2), ok("C", 2), Vote(id="M", score=0, status="error")]
    assert synthesize(votes).check_overall_label == "mid_uncertain"


# --- F processing traces -----------------------------------------------------


def test_f_traces_with_low_s_c_caps_mid_and_notes():
    report = synthesize(all_ok(3, 2, 1, 0, 2))
    assert report.sum_effective == 8
    assert report.check_overall_label == "mid_uncertain"
    assert "processing_traces_cannot_determine_ai" in report.check_notes


# --- W family ----------------------------------------------------------------


def test_w3_is_high_like_with_family_but_not_proof():
    report = synthesize([score_F(), ok("W", 3), score_C()])
    assert report.check_overall_label == "high"
    assert f"w_family:{FAMILY}" in report.check_notes
    data = report.as_dict()
    w_vote = next(vote for vote in data["votes"] if vote["id"] == "W")
    assert w_vote["family"] == FAMILY
    assert data["check_is_adjudication"] is False
    assert not contains_forbidden_claim(report_text(report))


# --- conflict ----------------------------------------------------------------


def test_conflict_lowers_confidence_not_label():
    plain = synthesize(all_ok(2, 2, 2, 2, 2))
    conflicted = synthesize([ok("F", 2), ok("W", 2), ok("S", 2), ok("C", 2), ok("M", 2, conflict=True)])
    assert conflicted.check_overall_label == plain.check_overall_label == "high"
    assert plain.confidence == "high"
    assert conflicted.confidence == "mid"
    assert "conflict_lowers_confidence" in conflicted.check_notes


def test_score_spread_counts_as_conflict():
    report = synthesize(all_ok(0, 0, 3, 0, 0))
    assert report.confidence == "mid"
    assert report.check_overall_label == "low"


def test_low_stability_forces_low_confidence():
    report = synthesize(all_ok(2, 2, 2, 2, 2), stability="low")
    assert report.confidence == "low"
    assert report.check_overall_label == "high"


# --- report schema -----------------------------------------------------------


def test_report_fields_and_cannot_do():
    report = synthesize(all_ok(1, 0, 1, 1, 0))
    data = report.as_dict()
    assert set(data) == CHECK_REPORT_KEYS
    assert "coverage" in CHECK_REPORT_KEYS
    assert data["coverage"] == {"measured": ["F", "W", "S", "C", "M"], "sufficient": True}
    assert [vote["id"] for vote in data["votes"]] == ["F", "W", "S", "C", "M"]
    for vote in data["votes"]:
        assert set(vote) >= {"id", "score", "reasons", "status"}
    for limit in ("no_legal_proof", "no_all_watermark_guarantee", "not_school_adjudication"):
        assert limit in data["cannot_do"]
    assert CANNOT_DO_PARTIAL not in data["cannot_do"]
    assert data["confidence"] in {"high", "mid", "low"}
    assert data["method_ids"][0] == "check_v2_synthesis_v0_1"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"id": "X", "score": 0, "status": "ok"},
        {"id": "S", "score": 4, "status": "ok"},
        {"id": "S", "score": -1, "status": "ok"},
        {"id": "S", "score": True, "status": "ok"},
        {"id": "S", "score": 1, "status": "bogus"},
        {"id": "S", "score": 2, "status": "stub"},
        {"id": "W", "score": 2, "status": "ok"},
        {"id": "S", "score": 1, "status": "ok", "family": FAMILY},
        {"id": "S", "score": 1, "status": "ok", "reasons": ("已證實係 AI",)},
        {"id": "M", "score": 3, "status": "ok", "reasons": ("Proven AI authorship",)},
    ],
)
def test_vote_validation_rejects(kwargs):
    with pytest.raises(VoteError):
        Vote(**kwargs)


def test_duplicate_votes_rejected():
    with pytest.raises(VoteError):
        synthesize([ok("S", 1), ok("S", 2)])


def test_unknown_stability_rejected():
    with pytest.raises(VoteError):
        synthesize([], stability="bogus")  # type: ignore[arg-type]


# --- wire (WI-002) -----------------------------------------------------------

UNIFORM_ESSAY = "\n\n".join(
    " ".join(
        f"Moreover, the study shows that result {p}{s} is important, and it is clear."
        for s in range(6)
    )
    for p in range(6)
)


def votes_by_id(votes: list[Vote]) -> dict[str, Vote]:
    return {vote.id: vote for vote in votes}


def lane_source(provider: str, status: str = "ok", probability: float | None = None) -> dict[str, object]:
    return {"provider": provider, "status": status, "ai_probability": probability, "percent_note": None}


def test_wire_s_matches_l0_fixture():
    result = score_text(UNIFORM_ESSAY)
    s_vote = votes_by_id(build_check_votes(UNIFORM_ESSAY))["S"]
    assert s_vote.status == "ok"
    assert s_vote.score == band_score(result.percent, S_BANDS)
    assert L0_METHOD_ID in s_vote.method_ids
    assert f"l0:percent={result.percent}" in s_vote.reasons
    assert result.confidence_label == "standard"


def test_wire_s_low_confidence_caps_at_one():
    short = "Moreover, it is clear. Moreover, it is clear. Moreover, it is clear."
    s_vote = votes_by_id(build_check_votes(short))["S"]
    assert s_vote.status == "ok"
    assert s_vote.score <= 1


def test_wire_s_missing_without_tokens():
    s_vote = votes_by_id(build_check_votes("   ...   "))["S"]
    assert s_vote.status == "missing"
    assert s_vote.score == 0


def test_wire_f_w_c_stay_stubs():
    by_id = votes_by_id(build_check_votes(UNIFORM_ESSAY))
    assert [by_id[vote_id].status for vote_id in ("F", "W", "C")] == ["stub", "stub", "stub"]


def test_wire_m_missing_when_lanes_off_hits_coverage_gate():
    by_id = votes_by_id(build_check_votes(UNIFORM_ESSAY))
    assert by_id["M"].status == "missing"
    report = run_check(UNIFORM_ESSAY)
    assert "M" in report["check_coverage"]["missing_votes"]
    assert report["coverage"] == {"measured": ["S"], "sufficient": False}
    assert report["check_overall_label"] == "insufficient_signals"


def test_wire_m_missing_when_lane_a_skipped_short():
    lane_a = {"status": "insufficient_evidence", "sources": [lane_source("gptzero", "skipped_short")]}
    m_vote = votes_by_id(build_check_votes(UNIFORM_ESSAY, lane_a_result=lane_a))["M"]
    assert m_vote.status == "missing"


def test_wire_m_error_when_selected_lane_failed():
    lane_a = {"status": "ok", "sources": [lane_source("gptzero", "fail_closed")]}
    m_vote = votes_by_id(build_check_votes(UNIFORM_ESSAY, lane_a_result=lane_a))["M"]
    assert m_vote.status == "error"


def test_wire_m_from_lane_a_and_lane_b():
    lane_a = {"status": "ok", "sources": [lane_source("gptzero", probability=0.9)]}
    lane_b = {"provider": "assist", "status": "ok", "ai_probability": None, "percent_note": 85}
    m_vote = votes_by_id(build_check_votes(UNIFORM_ESSAY, lane_a_result=lane_a, lane_b_sources=lane_b))["M"]
    assert m_vote.status == "ok"
    assert m_vote.score == 3
    assert m_vote.conflict is False
    assert set(m_vote.method_ids) == {"lane:gptzero", "lane:assist"}


def test_wire_m_disagreement_marks_conflict():
    lane_a = {"status": "ok", "sources": [lane_source("gptzero", probability=0.9), lane_source("copyleaks", probability=0.1)]}
    m_vote = votes_by_id(build_check_votes(UNIFORM_ESSAY, lane_a_result=lane_a))["M"]
    assert m_vote.conflict is True
    assert "m:sources_disagree" in m_vote.reasons


def test_wire_m_with_f_w_stubs_is_insufficient_signals():
    # ENGSPEC-013 §3.2 S+M-only ship line (which returned `low`) is superseded by DELTA-001 §1.2 (ES13D-IR-02).
    lane_a = {"status": "ok", "sources": [lane_source("gptzero", probability=0.99)]}
    report = run_check(UNIFORM_ESSAY, lane_a_result=lane_a)
    m_vote = next(vote for vote in report["votes"] if vote["id"] == "M")
    assert m_vote["score"] == 3
    assert report["check_overall_label"] == "insufficient_signals"
    assert report["coverage"] == {"measured": ["S", "M"], "sufficient": False}
    assert "m_capped_by_w_plus_f" in report["check_notes"]


# --- /api/v2/check route (WI-002) --------------------------------------------


def test_v2_check_route_registered_beside_score():
    paths = {getattr(route, "path", None) for route in create_app().routes}
    assert {"/api/v2/check", "/api/score"} <= paths


def test_v2_check_route_returns_check_report():
    response = TestClient(create_app()).post("/api/v2/check", json={"text": UNIFORM_ESSAY})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert set(data) == CHECK_REPORT_KEYS
    assert data["check_is_adjudication"] is False
    assert "headline_percent" not in data
    assert data["check_coverage"]["full_coverage"] is False
    assert not contains_forbidden_claim(json.dumps(data, ensure_ascii=False))


@pytest.mark.parametrize("payload", [{"text": ""}, {"text": "   \n\t "}, {}])
def test_v2_check_route_fails_closed_on_empty_text(payload):
    response = TestClient(create_app()).post("/api/v2/check", json=payload)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] in {"CHECK_TEXT_EMPTY", "INVALID_INPUT"}
