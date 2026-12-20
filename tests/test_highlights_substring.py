"""WI-04: connected-model excerpts paint only exact substrings of scored replay_text."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from app.l1_local import L1NotReady, _ready, detect_l1, explain_l1, highlight_l1
from app.l2_byok import reset_nvidia_slots
from app.lane_a import LaneAInput, run_lane_a
from app.main import build_headline_fields
from app.providers import (
    ProviderError,
    _exact_occurrences,
    _optional_unit_probability,
    highlight_user_message,
    paint_exact_substrings,
    parse_highlight_report,
)

ROOT = Path(__file__).resolve().parents[1]
ESSAY = "one two one padding."
FORBIDDEN = ("deepeval", "pydantic_ai", "pydantic-ai", "ragas", "nemoguardrails")
ALLOWED = (
    ROOT / "requirements.txt",
    ROOT / "app" / "providers.py",
    ROOT / "app" / "lane_a.py",
    ROOT / "app" / "l1_local.py",
)


def _highlight_payload(payload: dict[str, object]) -> bool:
    return "exact substrings" in json.dumps(payload)


def _user_text(payload: dict[str, object]) -> str:
    messages = payload.get("messages")
    if isinstance(messages, list) and messages:
        for item in messages:
            if isinstance(item, dict) and item.get("role") == "user" and isinstance(item.get("content"), str):
                return item["content"]
    contents = payload.get("contents")
    if isinstance(contents, list) and contents and isinstance(contents[0], dict):
        parts = contents[0].get("parts")
        if isinstance(parts, list) and parts and isinstance(parts[0], dict):
            text = parts[0].get("text")
            if isinstance(text, str):
                return text
    return ""


def _host_matches(url: str, domain: str) -> bool:
    """True when the URL host is the domain itself or a subdomain of it (dot boundary)."""
    host = (urlsplit(url).hostname or "").rstrip(".").lower()
    return host == domain or host.endswith("." + domain)


class SplitCaller:
    def __init__(self, highlight: dict[str, object] | None = None, *, highlight_raw: str | None = None) -> None:
        self.urls: list[str] = []
        self.payloads: list[dict[str, object]] = []
        self.highlight = highlight
        self.highlight_raw = highlight_raw
        self.fail_highlight = False

    def post_json(
        self,
        url: str,
        headers: dict[str, str],
        payload: dict[str, object],
        timeout: float,
    ) -> dict[str, object]:
        del headers, timeout
        self.urls.append(url)
        self.payloads.append(payload)
        if _highlight_payload(payload):
            if self.fail_highlight:
                raise ProviderError("PROVIDER_UNREACHABLE")
            content = self.highlight_raw if self.highlight_raw is not None else json.dumps(self.highlight or {})
        else:
            content = json.dumps({"label": "human", "ai_probability": 0.2})
        if _host_matches(url, "generativelanguage.googleapis.com"):
            return {"candidates": [{"content": {"parts": [{"text": content}]}}]}
        if urlsplit(url).scheme == "https" and _host_matches(url, "api.anthropic.com"):
            return {"content": [{"text": content}]}
        return {"choices": [{"message": {"content": content}}]}


def _spec(provider: str, **kwargs: object) -> LaneAInput:
    data: dict[str, object] = {
        "sources": (provider,),
        "min_chars": 20,
        "model_api_key": "test-key",
        "model_name": "demo-model",
    }
    data.update(kwargs)
    return LaneAInput(**data)  # type: ignore[arg-type]


def _spans(replay: str, source_id: str, excerpts: list[object]) -> dict[str, object]:
    return paint_exact_substrings(replay, source_id, excerpts)


def test_offset_only_and_non_substrings_never_paint() -> None:
    offset_only = _spans(ESSAY, "L1", [{"start": 0, "end": 3}])
    assert offset_only["spans"] == []
    assert offset_only["evidence_status"] == "fail_closed"
    assert offset_only["message_zh"] == "證據不足"

    folded = _spans(ESSAY, "google", [{"text": "One"}])
    collapsed = _spans("one  two padding!!!!", "nvidia", [{"text": "one two"}])
    empty = _spans(ESSAY, "openai", [])
    missing = _spans(ESSAY, "anthropic", [{"text": "not in the draft", "start": 0, "end": 3}])
    mixed = _spans(ESSAY, "L1", [{"text": "one", "reason": "kept"}, {"text": "One"}])
    for source in (folded, collapsed, empty, missing, mixed):
        assert source["spans"] == []
        assert source["evidence_status"] == "fail_closed"
        assert source["message_zh"] == "證據不足"


def test_exact_substring_paints_every_occurrence_without_expanding() -> None:
    painted = _spans(
        ESSAY,
        "anthropic",
        [{"text": "one", "reason": "repeat", "start": 99, "end": 100, "offset": 5}],
    )
    assert painted["evidence_status"] == "ok"
    assert [(span["start"], span["end"]) for span in painted["spans"]] == [(0, 3), (8, 11)]
    for span in painted["spans"]:
        assert ESSAY[span["start"] : span["end"]] == "one"
        assert span["end"] - span["start"] == len("one")
        assert span["reason"] == "repeat"
        assert span["reason_code"] == "exact_substring"
    assert painted["spans"][0]["start"] != 99

    shifted = _spans(ESSAY, "L1", [{"text": "two", "start": 0, "end": 3}])
    assert [(span["start"], span["end"], span["text"]) for span in shifted["spans"]] == [(4, 7, "two")]
    assert ESSAY[0:3] == "one"

    phrase = _spans(ESSAY, "openai", [{"text": "two one"}])
    assert [(span["start"], span["end"]) for span in phrase["spans"]] == [(4, 11)]
    assert phrase["spans"][0]["end"] - phrase["spans"][0]["start"] == len("two one")


def test_parser_ignores_offsets_and_does_not_invent_probability() -> None:
    report = parse_highlight_report(
        json.dumps(
            {
                "label": "ai",
                "excerpts": [{"text": "one", "reason": "r", "start": 99, "end": 100}],
                "reasons": ["document note"],
            }
        )
    )
    assert report.ai_probability is None
    assert report.excerpts[0].text == "one"
    assert not hasattr(report.excerpts[0], "start")
    probability_source = inspect.getsource(_optional_unit_probability)
    assert "return 0.5" not in probability_source
    assert "return 0" not in probability_source
    assert _optional_unit_probability(None) is None
    assert _optional_unit_probability("0.5") is None
    with pytest.raises(ProviderError) as bad:
        parse_highlight_report("not json")
    assert bad.value.code == "PROVIDER_BAD_JSON"


def test_locate_does_not_collapse_or_casefold() -> None:
    source = inspect.getsource(paint_exact_substrings) + inspect.getsource(_exact_occurrences)
    assert "casefold" not in source
    assert ".lower(" not in source
    assert ".split(" not in source
    assert "normalize_essay" not in source
    raw = "one  two padding!!!!"
    message = highlight_user_message(raw)
    assert raw in message
    assert _exact_occurrences(raw, "one  two") == [(0, 8)]
    assert _exact_occurrences(raw, "one two") == []


def test_connected_models_paint_quotes_and_keep_document_score() -> None:
    highlight = {
        "label": "ai",
        "ai_probability": 0.9,
        "excerpts": [{"text": "one", "reason": "repeat", "start": 99, "end": 100}],
        "reasons": ["not a span"],
    }
    cases = (
        ("L1", {"model_endpoint": "http://127.0.0.1:11434/v1", "model_api_key": ""}, "http://127.0.0.1:11434/v1/chat/completions"),
        ("openai", {}, "https://api.openai.com/v1/chat/completions"),
        ("anthropic", {}, "https://api.anthropic.com/v1/messages"),
        ("google", {"model_name": "gemini-test"}, "https://generativelanguage.googleapis.com/v1beta/models/gemini-test:generateContent"),
        ("nvidia", {}, "/v1/chat/completions"),
    )
    for provider, extra, url in cases:
        reset_nvidia_slots()
        caller = SplitCaller(highlight)
        result = run_lane_a(ESSAY, _spec(provider, **extra), caller)
        source = result["sources"][0]
        assert caller.urls == [url, url]
        assert source["status"] == "ok"
        assert source["ai_probability"] == 0.2
        assert source["label"] == "human"
        assert source["percent_note"] == 20.0
        assert source["paragraphs"] == []
        assert result["fused_percent"] is None
        painted = source["highlight"]
        assert painted["evidence_status"] == "ok"
        assert painted["paint_policy"] == "exact_substring"
        assert [(span["start"], span["end"]) for span in painted["spans"]] == [(0, 3), (8, 11)]
        assert all(span["text"] == "one" for span in painted["spans"])
        assert "ai_probability" not in painted
        highlight_payload = caller.payloads[1]
        assert ESSAY in _user_text(highlight_payload)
        stripped = {
            **result,
            "sources": [{key: value for key, value in item.items() if key != "highlight"} for item in result["sources"]],
        }
        check = {"check_overall_label": "insufficient_signals", "coverage": {"sufficient": False}}
        headline = build_headline_fields(10.0, result, None, lane_b_on=False, check_v2_report=check)
        plain = build_headline_fields(10.0, stripped, None, lane_b_on=False, check_v2_report=check)
        lane = [item for item in headline["headline_components"] if item["role"] == "lane_a"]
        assert lane[0]["percent"] == 20.0
        assert headline == plain
        assert headline["headline_percent"] == 19
        assert headline["headline_mode"] == "weighted"


def test_highlight_failure_does_not_zero_or_replace_document_score() -> None:
    caller = SplitCaller(highlight_raw="not json")
    result = run_lane_a(ESSAY, _spec("openai"), caller)
    source = result["sources"][0]
    assert source["status"] == "ok"
    assert source["ai_probability"] == 0.2
    assert source["highlight"]["spans"] == []
    assert source["highlight"]["evidence_status"] == "fail_closed"
    assert source["highlight"]["message_zh"] == "證據不足"
    assert source["highlight"]["reasons"] == ["PROVIDER_BAD_JSON"]

    down = SplitCaller()
    down.fail_highlight = True
    failed = run_lane_a(ESSAY, _spec("openai"), down)["sources"][0]
    assert failed["ai_probability"] == 0.2
    assert failed["status"] == "ok"
    assert failed["highlight"]["spans"] == []
    assert failed["highlight"]["reasons"] == ["PROVIDER_UNREACHABLE"]


def test_l1_highlight_is_loopback_only_and_does_not_autofill() -> None:
    assert "_ready(" in inspect.getsource(detect_l1)
    assert "_ready(" in inspect.getsource(explain_l1)
    assert "_ready(" not in inspect.getsource(highlight_l1)
    assert 'parsed.scheme == "https" and api_key.strip()' in inspect.getsource(_ready)

    silent = SplitCaller()
    with pytest.raises(L1NotReady) as missing:
        highlight_l1(ESSAY, endpoint="", model_name="llama3.1", caller=silent)
    assert missing.value.code == "L1_ENDPOINT_NOT_LOOPBACK"
    assert silent.urls == []

    for endpoint in ("https://ollama.com/v1", "http://10.0.0.8:11434/v1", "http://192.168.1.9/v1"):
        with pytest.raises(L1NotReady) as rejected:
            highlight_l1(ESSAY, endpoint=endpoint, model_name="llama3.1", api_key="cloud-key", caller=silent)
        assert rejected.value.code == "L1_ENDPOINT_NOT_LOOPBACK"
    assert silent.urls == []

    _ready("https://ollama.com/v1", "llama3.1", "cloud-key")
    cloud = SplitCaller({"label": "unknown", "ai_probability": 0.9, "excerpts": [{"text": "one"}]})
    spec = LaneAInput(
        sources=("L1",),
        min_chars=20,
        model_endpoint="https://ollama.com/v1",
        model_name="llama3.1",
        model_api_key="cloud-key",
    )
    result = run_lane_a(ESSAY, spec, cloud)
    source = result["sources"][0]
    assert cloud.urls == ["https://ollama.com/v1/chat/completions"]
    assert source["status"] == "ok"
    assert source["ai_probability"] == 0.2
    assert source["highlight"]["spans"] == []
    assert source["highlight"]["evidence_status"] == "fail_closed"
    assert source["highlight"]["reasons"] == ["L1_ENDPOINT_NOT_LOOPBACK"]
    assert spec.model_endpoint == "https://ollama.com/v1"

    empty = LaneAInput(sources=("L1",), min_chars=20, model_endpoint="", model_name="llama3.1")
    refused = SplitCaller()
    closed = run_lane_a(ESSAY, empty, refused)
    assert refused.urls == []
    assert empty.model_endpoint == ""
    assert closed["sources"][0]["ai_probability"] is None
    assert closed["sources"][0]["code"] == "L1_ENDPOINT_NOT_LOOPBACK"
    assert closed["sources"][0]["highlight"]["spans"] == []

    loop = SplitCaller({"label": "unknown", "ai_probability": None, "excerpts": [{"text": "one"}]})
    highlight_l1(ESSAY, endpoint="http://[::1]:11434/v1", model_name="llama3.1", caller=loop)
    assert loop.urls == ["http://[::1]:11434/v1/chat/completions"]


def test_no_new_forbidden_dependencies() -> None:
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    for name in FORBIDDEN:
        assert name not in requirements
    for path in ALLOWED[1:]:
        imports = [
            line.strip().lower()
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip().startswith(("import ", "from "))
        ]
        blob = "\n".join(imports)
        for name in FORBIDDEN:
            assert name not in blob
