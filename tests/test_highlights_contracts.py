"""ENGSPEC-017 WI-01: highlight and verify_judge contracts. No paint UI."""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.fuse import compute_headline
from app.l1_local import L1NotReady, _ready
from app.main import (
    L0_SPAN_MIN_INTENSITY,
    L0_SPAN_MIN_TOKENS,
    L1_URL_PLACEHOLDER,
    attach_highlights,
    build_headline_fields,
    certify_span,
    connected_model_highlight_source,
    create_app,
    empty_highlights,
    exact_occurrences,
    l0_highlight_source,
    l0_span_gate_passes,
    l1_endpoint_for_submit,
    official_highlight_source,
    require_loopback_l1,
)
from app.normalize import normalize_essay
from app.verify_v2 import UserSource, run_verify
from app.verify_v2.schemas import VERIFY_FETCH_MODE, apply_judge_failure, verify_judge_off

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_DEPS = (
    "ragas",
    "deepeval",
    "nemoguardrails",
    "pydantic-ai",
    "pydantic_ai",
    "vllm",
    "litellm",
    "promptfoo",
    "garak",
    "haystack",
)
ESSAY = (
    "I kept the lab notebook open on the bench. The first reading was 12.4, "
    "then the heater clicked off, and the second reading fell to 9.1."
)


class _BoomCaller:
    def post_json(self, url: str, headers: dict[str, str], payload: dict[str, object], timeout: float) -> dict[str, object]:
        raise AssertionError(url)


def _words(count: int) -> str:
    return " ".join(f"w{index}" for index in range(count))


def test_certified_slice_equality_and_replay_baseline() -> None:
    raw = "A  B\r\n\r\nC\u00a0D"
    replay = normalize_essay(raw)
    assert replay == "A B\n\nC D"
    assert certify_span(replay, 0, 3, "A B")
    assert replay[0:3] == "A B"
    assert not certify_span(replay, 0, 4, "A  B")
    assert not certify_span(replay, 0, 3, "a b")
    assert not certify_span(replay, 0, 3, "")
    assert not certify_span(replay, True, 3, "A B")  # type: ignore[arg-type]
    block = empty_highlights(replay, replay_origin="extract")
    assert block["schema"] == "ai-check-highlights-v0"
    assert block["replay_text"] == replay
    assert block["replay_text"] != raw
    assert block["layout_may_differ"] is True
    assert block["sources"] == []


def test_official_unlocatable_does_not_paint() -> None:
    replay = "alpha beta alpha"
    collapsed = "alpha  beta"
    document = {
        "excerpt": replay[:180],
        "suspicious": True,
        "reason_code": "class_ai",
        "document_level": True,
    }
    bad_offsets = {
        "text": "alpha",
        "start": 0,
        "end": 4,
        "suspicious": True,
        "reason_code": "highlighted",
    }
    missing = {
        "excerpt": collapsed,
        "suspicious": True,
        "reason_code": "highlighted",
    }
    for finding in (document, bad_offsets, missing):
        source = official_highlight_source(replay, "gptzero", [finding])
        assert source["spans"] == []
        assert source["evidence_status"] == "insufficient"
        assert source["message_zh"] == "證據不足"
        assert source["paint_policy"] == "official_spans"

    human = {"excerpt": "alpha", "suspicious": False, "reason_code": "class_human"}
    assert official_highlight_source(replay, "copyleaks", [human])["spans"] == []


def test_official_certified_slice_and_every_exact_occurrence() -> None:
    replay = "alpha beta alpha"
    certified = official_highlight_source(
        replay,
        "gptzero",
        [{"text": "alpha", "start": 0, "end": 5, "suspicious": True, "reason_code": "highlighted", "reason": "該帳戶結果"}],
    )
    assert certified["evidence_status"] == "ok"
    assert certified["spans"] == [
        {"text": "alpha", "start": 0, "end": 5, "reason": "該帳戶結果", "reason_code": "highlighted"}
    ]
    assert replay[0:5] == certified["spans"][0]["text"]

    every = official_highlight_source(
        replay,
        "gptzero",
        [{"excerpt": "alpha", "suspicious": True, "reason_code": "highlighted"}],
    )
    assert [(span["start"], span["end"]) for span in every["spans"]] == [(0, 5), (11, 16)]
    for span in every["spans"]:
        assert replay[span["start"] : span["end"]] == span["text"] == "alpha"
        assert span["end"] - span["start"] == len("alpha")


def test_l0_gates_are_locked_40_and_0_75() -> None:
    assert L0_SPAN_MIN_TOKENS == 40
    assert L0_SPAN_MIN_INTENSITY == 0.75
    short = _words(39)
    long = _words(40)
    assert not l0_span_gate_passes(short, 1.0)
    assert not l0_span_gate_passes(long, 0.749)
    assert not l0_span_gate_passes(long, True)
    assert l0_span_gate_passes(long, 0.75)

    replay = f"{long}\n\n{long}"
    blocked = l0_highlight_source(replay, [{"text": short, "intensity": 0.99}, {"text": long, "intensity": 0.749}])
    assert blocked["spans"] == []
    assert blocked["evidence_status"] == "insufficient"
    assert blocked["message_zh"] == "證據不足"

    painted = l0_highlight_source(replay, [{"text": long, "intensity": 0.75, "reason": "chunk"}])
    assert painted["evidence_status"] == "ok"
    assert len(painted["spans"]) == 2
    for span in painted["spans"]:
        assert replay[span["start"] : span["end"]] == long
        assert span["end"] - span["start"] == len(long)
        assert span["reason_code"] == "l0_conservative"


def test_exact_substring_ignores_offsets_and_rejects_offset_only() -> None:
    replay = "one two one"
    offset_only = connected_model_highlight_source(replay, "L1", [{"start": 0, "end": 3}])
    assert offset_only["spans"] == []
    assert offset_only["evidence_status"] == "fail_closed"
    assert offset_only["message_zh"] == "證據不足"

    mismatched = connected_model_highlight_source(
        replay,
        "openai",
        [{"text": "one two", "start": 0, "end": 7}],
    )
    assert mismatched["evidence_status"] == "ok"
    assert mismatched["spans"][0]["start"] == 0
    wrong_region = connected_model_highlight_source(
        replay,
        "L1",
        [{"text": "two", "start": 0, "end": 3, "reason": "ignored offsets"}],
    )
    assert [(span["start"], span["end"], span["text"]) for span in wrong_region["spans"]] == [(4, 7, "two")]
    assert replay[0:3] == "one"
    assert replay[4:7] == "two"

    repeated = connected_model_highlight_source(replay, "anthropic", [{"text": "one", "start": 99, "end": 100}])
    assert [(span["start"], span["end"]) for span in repeated["spans"]] == [(0, 3), (8, 11)]
    for span in repeated["spans"]:
        assert replay[span["start"] : span["end"]] == "one"
        assert span["end"] - span["start"] == 3

    folded = connected_model_highlight_source(replay, "google", [{"text": "One"}])
    collapsed = connected_model_highlight_source("one  two", "nvidia", [{"text": "one two"}])
    empty = connected_model_highlight_source(replay, "L1", [])
    for source in (folded, collapsed, empty):
        assert source["spans"] == []
        assert source["evidence_status"] == "fail_closed"
    assert exact_occurrences(replay, "one") == [(0, 3), (8, 11)]


def test_new_l1_methods_reject_non_loopback_and_do_not_autofill() -> None:
    assert l1_endpoint_for_submit("") == ""
    assert l1_endpoint_for_submit("") != L1_URL_PLACEHOLDER
    assert L1_URL_PLACEHOLDER == "http://127.0.0.1:11434/v1"
    require_loopback_l1("http://127.0.0.1:11434/v1", "llama3.1")
    require_loopback_l1("http://localhost:11434/v1", "llama3.1")
    require_loopback_l1("http://[::1]:11434/v1", "llama3.1")

    with pytest.raises(L1NotReady) as missing_model:
        require_loopback_l1("http://127.0.0.1:11434/v1", "  ")
    assert missing_model.value.code == "L1_MODEL_MISSING"

    for endpoint in ("", "https://ollama.com/v1", "http://10.0.0.8:11434/v1", "http://192.168.1.9/v1"):
        with pytest.raises(L1NotReady) as rejected:
            require_loopback_l1(endpoint, "llama3.1")
        assert rejected.value.code == "L1_ENDPOINT_NOT_LOOPBACK"

    _ready("https://ollama.com/v1", "llama3.1", "cloud-key")
    with pytest.raises(L1NotReady) as cloud:
        require_loopback_l1("https://ollama.com/v1", "llama3.1")
    assert cloud.value.code == "L1_ENDPOINT_NOT_LOOPBACK"


def test_verify_url_fetched_stays_false_and_judge_is_off() -> None:
    report = run_verify(
        "The bridge opened in 1998 in Hong Kong.",
        [UserSource("s1", "Records show the bridge opened in 1998 in Hong Kong.", "official", "2024-01-02", "https://example.invalid/bridge")],
    )
    assert report["verify_fetch_mode"] == VERIFY_FETCH_MODE == "local_paste_only"
    assert report["verify_sources"][0]["url"] == "https://example.invalid/bridge"
    assert report["verify_sources"][0]["url_fetched"] is False
    assert report["verify_judge"] == verify_judge_off()
    assert report["verify_judge"]["used"] is False
    assert report["verify_judge"]["status"] == "off"
    assert report["verify_method_ids"] == ["verify_rules_v0_1", "no_model"]
    client = TestClient(create_app())
    response = client.post(
        "/api/v2/verify",
        json={"text": "The bridge opened in 1998 in Hong Kong.", "sources": [{"source_id": "s1", "text": "other", "url": "https://example.invalid/x"}]},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["verify_sources"][0]["url_fetched"] is False
    assert body["verify_judge"]["used"] is False


def test_judge_failure_does_not_upgrade_support_or_write_zero() -> None:
    assert apply_judge_failure("證據不足", "有支援") == "證據不足"
    assert apply_judge_failure("證據不足", 0) == "證據不足"
    assert apply_judge_failure("證據不足", "0") != "0"
    assert apply_judge_failure("", 0) == "證據不足"
    assert apply_judge_failure("有支援", 0) == "有支援"
    assert apply_judge_failure("有支援", "證據不足") == "有支援"
    assert apply_judge_failure("有反證", "有支援") == "有反證"
    assert apply_judge_failure("有爭議", None) == "有爭議"
    assert apply_judge_failure("非事實主張", "有支援") == "非事實主張"
    assert apply_judge_failure("ambiguous_stop", 0) == "ambiguous_stop"
    for proposal in (0, "0", 0.0, "有支援", None):
        settled = apply_judge_failure("證據不足", proposal)
        assert settled == "證據不足"
        assert settled not in (0, "0")
        assert not isinstance(settled, (int, float))


def test_fuse_invariance_when_highlights_empty_or_absent() -> None:
    lane = {"status": "ok", "sources": [{"provider": "gptzero", "ai_probability": 0.8, "status": "ok"}]}
    check = {"check_overall_label": "low", "coverage": {"sufficient": True}}
    bare = build_headline_fields(70.0, lane, None, lane_b_on=False, check_v2_report=check)
    again = build_headline_fields(70.0, lane, None, lane_b_on=False, check_v2_report=check)
    assert again == bare
    assert bare["headline_mode"] == "pro_override"
    assert isinstance(bare["headline_percent"], int)
    assert "highlights" not in bare
    assert "highlights" not in inspect.signature(build_headline_fields).parameters
    assert "highlights" not in inspect.getsource(build_headline_fields)
    assert "highlights" not in inspect.getsource(compute_headline)

    empty = empty_highlights("scored replay")
    absent = attach_highlights(bare, None)
    attached = attach_highlights(bare, empty)
    painted = attach_highlights(
        bare,
        {
            **empty,
            "sources": [
                {
                    "source_id": "gptzero",
                    "paint_policy": "official_spans",
                    "evidence_status": "ok",
                    "spans": [{"text": "scored", "start": 0, "end": 6, "reason": "", "reason_code": "highlighted"}],
                    "reasons": [],
                    "message_zh": "",
                }
            ],
        },
    )
    for key in (
        "headline_mode",
        "headline_percent",
        "headline_percent_weighted",
        "fuse_rule_id",
        "weights",
        "conflict",
        "detection_status",
        "failures",
    ):
        assert absent[key] == attached[key] == painted[key] == bare[key]
    assert "highlights" not in absent
    assert attached["highlights"]["sources"] == []
    assert painted["headline_percent"] == attached["headline_percent"]


def test_score_response_attaches_empty_highlights_without_paint() -> None:
    client = TestClient(create_app(_BoomCaller()))
    response = client.post("/api/score", json={"essay": ESSAY, "acknowledged": True, "preference": "auto"})
    assert response.status_code == 200
    body = response.json()
    replay = normalize_essay(ESSAY)
    assert body["highlights"]["schema"] == "ai-check-highlights-v0"
    assert body["highlights"]["replay_text"] == replay
    assert body["highlights"]["replay_origin"] == "paste"
    assert body["highlights"]["sources"] == []
    assert body["headline_mode"] == "l0_only"
    assert body["headline_percent"] == body["score"]["independent_ai_risk_percent"]


def test_no_forbidden_highlight_dependencies() -> None:
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    for name in FORBIDDEN_DEPS:
        assert name not in requirements
    main_source = (ROOT / "app" / "main.py").read_text(encoding="utf-8").lower()
    for name in FORBIDDEN_DEPS:
        assert f"import {name}" not in main_source
        assert f"from {name}" not in main_source
