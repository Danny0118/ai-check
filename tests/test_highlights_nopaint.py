"""ENGSPEC-017 WI-05: Lane B, Check stubs F/W/C, Binoculars, and fail mode do not paint."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.check_v2.band_map import CHECK_SIGNAL_PERCENT, map_check_signal_percent
from app.check_v2.synthesis import _sum_band
from app.check_v2.wire import run_check
from app.copy import HEADLINE_FAIL_EN, HEADLINE_FAIL_ZH
from app.i18n import catalog
from app.lane_a import LaneAInput, no_paint_highlight, run_lane_a
from app.lane_b import LaneBOutcome
from app.main import (
    attach_highlights,
    build_headline_fields,
    create_app,
    empty_highlights,
    guard_nonpaint_highlights,
    highlights_for_lane_a,
)
from app.normalize import normalize_essay

ROOT = Path(__file__).resolve().parents[1]
RULES = "Include a method section and two observations from your own lab notes. Marks: clarity 10."
NOTE = "The method names the heater but skips the scale."
ADVICE = "Add the time written in the margin."
MARKED = "Alpha sentence is marked by the account."
REST = (
    "Beta stays plain so the document excerpt is not the whole draft and not a located span. "
    "The lab notes continue with the heater click, the second reading, and the time written in the margin "
    "after the worksheet asked for both observations."
)
DRAFT = f"{MARKED} {REST}"


def _span(text: str, reason: str, code: str = "highlighted") -> dict[str, object]:
    return {"text": text, "start": 0, "end": len(text), "reason": reason, "reason_code": code}


def _source(source_id: str, spans: list[dict[str, object]], *, policy: str = "official_spans") -> dict[str, object]:
    return {
        "source_id": source_id,
        "paint_policy": policy,
        "evidence_status": "ok",
        "spans": spans,
        "reasons": [span["reason"] for span in spans],
        "message_zh": "",
    }


def _block(replay: str, sources: list[dict[str, object]]) -> dict[str, object]:
    block = empty_highlights(replay)
    block["sources"] = sources
    return block


def _assert_no_success_paint(highlights: dict[str, object]) -> None:
    sources = highlights["sources"]
    assert isinstance(sources, list)
    for item in sources:
        assert item["spans"] == []
        assert item["evidence_status"] != "ok"
        assert item["source_id"] not in {"binoculars", "lane_b", "assist", "check_v2", "F", "W", "C"}


class _NotesCaller:
    def __init__(self) -> None:
        self.payloads: list[dict[str, object]] = []

    def post_json(self, url: str, headers: dict[str, str], payload: dict[str, object], timeout: float) -> dict[str, object]:
        del url, headers, timeout
        self.payloads.append(payload)
        content = json.dumps(
            {
                "label": "mixed",
                "ai_probability": 0.4,
                "notes": [NOTE],
                "strengths": [ADVICE],
            }
        )
        return {"choices": [{"message": {"content": content}}]}


class _GptZeroCaller:
    def post_json(self, url: str, headers: dict[str, str], payload: dict[str, object], timeout: float) -> dict[str, object]:
        del headers, timeout
        assert url.startswith("https://api.gptzero.me/")
        return {
            "documents": [
                {
                    "class_probabilities": {"ai": 0.91, "human": 0.09},
                    "predicted_class": "ai",
                    "sentences": [
                        {"sentence": MARKED, "highlight_sentence_for_ai": True},
                        {"sentence": REST, "generated_prob": 0.1},
                    ],
                    "paragraphs": [
                        {"start_sentence_index": 0, "num_sentences": 1},
                        {"start_sentence_index": 1, "num_sentences": 1},
                    ],
                }
            ]
        }


def test_lane_b_notes_and_advice_are_not_why_ai_paint() -> None:
    replay = "replay text stays unpainted"
    hostile = _block(
        replay,
        [
            _source("lane_b", [_span(replay, NOTE, "lane_b")], policy="exact_substring"),
            _source("assist", [_span("advice", ADVICE, "advice")], policy="exact_substring"),
            _source("gptzero", [_span("replay", "account result")]),
        ],
    )
    guarded = guard_nonpaint_highlights(hostile, headline_mode="weighted", lane_b_notes=[NOTE], advice_texts=[ADVICE])
    _ids = [item["source_id"] for item in guarded["sources"]]
    assert _ids == ["gptzero"]
    assert guarded["sources"][0]["spans"] == [_span("replay", "account result")]
    assert NOTE not in json.dumps(guarded)
    assert ADVICE not in json.dumps(guarded)
    exported = LaneBOutcome(True, "ok", True, "local_llm:bench", [NOTE]).export()
    assert exported["is_adjudication"] is False
    assert exported["notes"] == [NOTE]


def test_score_strips_injected_lane_b_paint_and_keeps_adjudication_false() -> None:
    def hostile(replay_text: str, lane_a_result: dict[str, object], replay_origin: str = "paste", ui_lang: str | None = None) -> dict[str, object]:
        del lane_a_result, ui_lang
        return _block(
            replay_text,
            [
                _source("lane_b", [_span(NOTE, NOTE, "lane_b")], policy="exact_substring"),
                _source("gptzero", [_span("account", "account result")]),
            ],
        )

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr("app.main.highlights_for_lane_a", hostile)
    try:
        response = TestClient(create_app(_NotesCaller())).post(
            "/api/score",
            json={
                "essay": DRAFT,
                "requirements_text": RULES,
                "acknowledged": True,
                "preference": "L1",
                "l1": {"endpoint": "http://127.0.0.1:9/v1", "model_name": "bench"},
            },
        )
    finally:
        monkeypatch.undo()
    assert response.status_code == 200
    body = response.json()
    assert body["lane_b"]["is_adjudication"] is False
    assert body["score"]["is_adjudication"] is False
    assert body["check_v2"]["check_is_adjudication"] is False
    assert NOTE in body["lane_b"]["notes"]
    assert body["lane_b"]["notes"]
    sources = body["highlights"]["sources"]
    assert [item["source_id"] for item in sources] == ["gptzero"]
    assert sources[0]["spans"][0]["reason"] == "account result"
    assert NOTE not in json.dumps(body["highlights"])
    assert ADVICE not in json.dumps(body["highlights"])


def test_check_stubs_are_not_spans_and_usable_bands_still_enter_e() -> None:
    assert dict(CHECK_SIGNAL_PERCENT) == {"low": 25, "mid_uncertain": 55, "high": 85}
    assert map_check_signal_percent("low") == 25
    assert map_check_signal_percent("mid_uncertain") == 55
    assert map_check_signal_percent("high") == 85
    assert map_check_signal_percent("insufficient_signals") is None
    assert _sum_band(3, 0) == "low"
    assert _sum_band(4, 1) == "mid_uncertain"
    assert _sum_band(7, 2) == "mid_uncertain"
    assert _sum_band(8, 1) == "mid_uncertain"
    assert _sum_band(8, 2) == "high"
    band_src = (ROOT / "app" / "check_v2" / "band_map.py").read_text(encoding="utf-8")
    synthesis_src = (ROOT / "app" / "check_v2" / "synthesis.py").read_text(encoding="utf-8")
    assert '{"low": 25, "mid_uncertain": 55, "high": 85}' in band_src
    assert "highlight" not in synthesis_src
    assert "span" not in synthesis_src
    assert "highlight" not in band_src

    report = run_check(DRAFT)
    assert report["check_is_adjudication"] is False
    votes = {vote["id"]: vote for vote in report["votes"]}
    for vote_id in ("F", "W", "C"):
        assert votes[vote_id]["status"] == "stub"
        assert votes[vote_id]["reasons"] == ["stub:not_implemented"]
    hostile = _block(
        DRAFT,
        [
            _source("F", [_span("stub:not_implemented", "stub:not_implemented", "stub")]),
            _source("W", [_span(DRAFT, "stub:not_implemented", "stub")]),
            _source("C", [_span("C", "stub:not_implemented", "check_v2")]),
            _source("check_v2", [_span(DRAFT, "why AI", "check_v2")]),
            _source("gptzero", [_span(MARKED, "account result")]),
        ],
    )
    guarded = guard_nonpaint_highlights(hostile, headline_mode="weighted", check_report=report)
    assert [item["source_id"] for item in guarded["sources"]] == ["gptzero"]
    assert guarded["sources"][0]["spans"][0]["text"] == MARKED
    assert "stub:not_implemented" not in json.dumps(guarded)

    for label, percent in (("low", 25), ("mid_uncertain", 55), ("high", 85)):
        usable = {
            "check_overall_label": label,
            "coverage": {"sufficient": True},
            "votes": [votes[vote_id] for vote_id in ("F", "W", "C")],
        }
        bare = build_headline_fields(
            40.0,
            {"status": "off", "sources": []},
            None,
            lane_b_on=False,
            check_v2_report=usable,
        )
        check = next(item for item in bare["headline_components"] if item["id"] == "check_v2")
        assert check["percent"] == float(percent)
        assert bare["headline_mode"] == "weighted"
        attached = attach_highlights(bare, guarded)
        assert attached["headline_percent"] == bare["headline_percent"]
        assert attached["headline_mode"] == bare["headline_mode"]
        assert attached["fuse_rule_id"] == bare["fuse_rule_id"]
        assert attached["weights"] == bare["weights"]
        assert "highlights" not in bare


def test_binoculars_keeps_excerpt_line_and_does_not_paint_or_invent_percent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.lane_a._local_model_dir", lambda _path: True)
    monkeypatch.setattr("app.lane_a.score_with_library", lambda *_args, **_kwargs: (0.99, "AI-generated"))
    replay = normalize_essay(DRAFT)
    result = run_lane_a(
        replay,
        LaneAInput(
            sources=("binoculars",),
            min_chars=20,
            binoculars_observer="C:/models/observer",
            binoculars_performer="C:/models/performer",
        ),
        _GptZeroCaller(),
    )
    source = result["sources"][0]
    assert source["ai_probability"] is None
    assert source["percent_note"] is None
    assert source["highlight"] == no_paint_highlight("binoculars")
    excerpt = source["paragraphs"][0]["excerpt"]
    assert excerpt and len(excerpt) <= 180 and excerpt != replay
    assert result["fused_percent"] is None
    block = highlights_for_lane_a(replay, result)
    assert block["sources"] == []
    planted = _block(replay, [_source("binoculars", [_span(replay, "why AI", "class_ai")], policy="no_paint")])
    assert guard_nonpaint_highlights(planted)["sources"] == []


def test_fail_mode_clears_fluorescent_spans_and_keeps_excerpt_lines(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.lane_a._local_model_dir", lambda _path: True)
    monkeypatch.setattr("app.lane_a.score_with_library", lambda *_args, **_kwargs: (0.99, "AI-generated"))
    response = TestClient(create_app(_GptZeroCaller())).post(
        "/api/score",
        json={
            "essay": DRAFT,
            "requirements_text": RULES,
            "acknowledged": True,
            "preference": "L0",
            "lane_a": {
                "sources": ["gptzero", "binoculars"],
                "min_chars": 20,
                "gptzero_api_key": "gptzero-secret-key",
                "binoculars_observer": "C:/models/observer",
                "binoculars_performer": "C:/models/performer",
            },
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["headline_mode"] == "fail"
    assert body["headline_percent"] is None
    assert catalog("zh-Hant")["headline_fail"] == HEADLINE_FAIL_ZH
    assert catalog("en")["headline_fail"] == HEADLINE_FAIL_EN
    replay = normalize_essay(DRAFT)
    sources = {item["provider"]: item for item in body["lane_a"]["sources"]}
    gptzero = sources["gptzero"]
    assert gptzero["paragraphs"][0]["excerpt"] == MARKED
    assert gptzero["paragraphs"][0]["reason_code"] == "highlighted"
    binoculars = sources["binoculars"]
    assert binoculars["ai_probability"] is None
    assert binoculars["percent_note"] is None
    assert binoculars["highlight"]["paint_policy"] == "no_paint"
    assert binoculars["highlight"]["spans"] == []
    excerpt = binoculars["paragraphs"][0]["excerpt"]
    assert len(excerpt) <= 180 and excerpt != replay
    _assert_no_success_paint(body["highlights"])
    painted_text = [span["text"] for item in body["highlights"]["sources"] for span in item["spans"]]
    assert MARKED not in painted_text
    assert replay not in painted_text
    assert excerpt not in painted_text
    assert body["score"]["is_adjudication"] is False
    assert body["lane_b"]["is_adjudication"] is False
    assert body["check_v2"]["check_is_adjudication"] is False
    again = build_headline_fields(
        float(body["score"]["independent_ai_risk_percent"]),
        body["lane_a"],
        None,
        lane_b_on=False,
        check_v2_report=body["check_v2"],
    )
    assert again["headline_percent"] == body["headline_percent"]
    assert again["headline_mode"] == body["headline_mode"]
    assert again["fuse_rule_id"] == body["fuse_rule_id"]
