"""ENGSPEC-017 WI-07: optional loopback L1 faithfulness judge. Rules path stays the default."""

from __future__ import annotations

import ast
import inspect
import json
from pathlib import Path
from typing import get_args

import pytest
from fastapi.testclient import TestClient

from app.fuse import Role, compute_headline
from app.l1_local import method_id_for
from app.main import L1_URL_PLACEHOLDER, build_headline_fields, create_app
from app.normalize import normalize_essay
from app.providers import ProviderError
from app.verify_v2 import UserSource, run_verify
from app.verify_v2.schemas import VERIFY_FETCH_MODE, VERIFY_L1_FAITHFULNESS_METHOD

CLAIM = "The bridge opened in 1998 in Hong Kong."
SAME = "Records show the bridge opened in 1998 in Hong Kong."
OTHER_YEAR = "The bridge opened in 2003 in Hong Kong."
DATE = "2024-01-02"
LOOP = "http://127.0.0.1:11434/v1"
MODEL = "llama3.1"
ROOT = Path(__file__).resolve().parents[1]


class ScriptedCaller:
    def __init__(self, content: str | None = None, exc: BaseException | None = None) -> None:
        self.content = content
        self.exc = exc
        self.calls: list[dict[str, object]] = []

    def post_json(
        self,
        url: str,
        headers: dict[str, str],
        payload: dict[str, object],
        timeout: float,
    ) -> dict[str, object]:
        self.calls.append({"url": url, "headers": headers, "payload": payload, "timeout": timeout})
        if self.exc is not None:
            raise self.exc
        return {"choices": [{"message": {"content": self.content or ""}}]}


def _labels(report: dict[str, object]) -> list[str]:
    claims = report["claims"]
    assert isinstance(claims, list)
    return [claim["label"] for claim in claims]


def _judge_json(statements: list[dict[str, object]]) -> str:
    return json.dumps({"statements": statements}, ensure_ascii=False)


def _ready(caller: ScriptedCaller, text: str, sources: list[UserSource], **kwargs: object) -> dict[str, object]:
    report = run_verify(
        text,
        sources,
        l1_endpoint=str(kwargs.pop("l1_endpoint", LOOP)),
        l1_model_name=str(kwargs.pop("l1_model_name", MODEL)),
        l1_api_key=str(kwargs.pop("l1_api_key", "")),
        caller=caller,
    )
    return report


def test_no_l1_stays_rules_path_and_exposes_insufficient() -> None:
    report = run_verify(CLAIM, [])
    assert report["verify_method_ids"] == ["verify_rules_v0_1", "no_model"]
    assert report["verify_judge"] == {"used": False, "method_id": None, "status": "off"}
    assert report["claims"][0]["label"] == "證據不足"
    assert "judge_status" not in report["claims"][0]
    assert VERIFY_L1_FAITHFULNESS_METHOD not in report["verify_method_ids"]
    assert "headline_percent" not in report
    assert report["verify_is_adjudication"] is False


def test_empty_endpoint_model_and_non_loopback_do_not_call_or_autofill() -> None:
    caller = ScriptedCaller(content=_judge_json([
        {"text": CLAIM, "label": "supported", "source_id": "s1", "citation": SAME},
    ]))
    sources = [UserSource("s1", "Tea prices rose in Kyoto last spring.", "official", DATE, "https://example.invalid/tea")]
    blocked = [
        {"l1_endpoint": "", "l1_model_name": MODEL},
        {"l1_endpoint": LOOP, "l1_model_name": "  "},
        {"l1_endpoint": "https://ollama.com/v1", "l1_model_name": MODEL, "l1_api_key": "cloud-key"},
        {"l1_endpoint": "https://api.openai.com/v1", "l1_model_name": MODEL, "l1_api_key": "sk-test"},
        {"l1_endpoint": "http://10.0.0.8:11434/v1", "l1_model_name": MODEL},
    ]
    for fields in blocked:
        report = run_verify(CLAIM, sources, caller=caller, **fields)
        assert report["verify_judge"]["status"] == "off"
        assert report["verify_judge"]["used"] is False
        assert report["verify_method_ids"] == ["verify_rules_v0_1", "no_model"]
        assert report["claims"][0]["label"] == "證據不足"
    assert caller.calls == []
    assert L1_URL_PLACEHOLDER == "http://127.0.0.1:11434/v1"


def test_url_fetched_stays_false_and_judge_does_not_request_the_url() -> None:
    url = "https://example.invalid/bridge"
    caller = ScriptedCaller(content=_judge_json([]))
    report = _ready(caller, CLAIM, [UserSource("s1", SAME, "official", DATE, url)])
    assert report["verify_fetch_mode"] == VERIFY_FETCH_MODE == "local_paste_only"
    assert report["verify_sources"][0]["url_fetched"] is False
    assert caller.calls[0]["url"] == "http://127.0.0.1:11434/v1/chat/completions"
    dumped = json.dumps(caller.calls)
    assert url not in dumped
    assert "ollama.com" not in dumped
    assert "api.openai.com" not in dumped


@pytest.mark.parametrize(
    "exc",
    [ProviderError("PROVIDER_UNREACHABLE"), TimeoutError("timeout"), OSError("unreachable")],
)
def test_unreachable_judge_does_not_upgrade_or_write_zero(exc: BaseException) -> None:
    sources = [UserSource("s1", "unrelated source text about tea", "official", DATE)]
    base = run_verify(CLAIM, sources)
    report = _ready(ScriptedCaller(exc=exc), CLAIM, sources)
    assert _labels(report) == _labels(base) == ["證據不足"]
    assert report["verify_judge"] == {"used": False, "method_id": None, "status": "fail_closed"}
    assert report["verify_method_ids"] == ["verify_rules_v0_1", "no_model"]
    assert report["claims"][0]["judge_status"] == "fail_closed"
    assert "連線失敗" in report["claims"][0]["judge_reasons"]
    assert report["claims"][0]["label"] != "有支援"
    assert report["claims"][0]["label"] not in (0, "0")
    dumped = json.dumps(report["claims"], ensure_ascii=False)
    assert '"label": 0' not in dumped
    assert '"label": "0"' not in dumped


def test_unparseable_and_zero_and_ungrounded_do_not_upgrade() -> None:
    sources = [UserSource("s1", SAME, "official", DATE)]
    insufficient_sources = [UserSource("s1", "Tea prices rose in Kyoto last spring.", "official", DATE)]
    base_support = run_verify(CLAIM, sources)
    assert base_support["claims"][0]["label"] == "有支援"
    bad_payloads = [
        "not-json",
        _judge_json([{"text": CLAIM, "label": 0, "source_id": "s1", "citation": SAME}]),
        _judge_json([{"text": CLAIM, "label": "0", "source_id": "s1", "citation": SAME}]),
        _judge_json([{"text": CLAIM, "label": "supported", "source_id": "s1", "citation": "not in the source"}]),
    ]
    for content in bad_payloads:
        kept = _ready(ScriptedCaller(content=content), CLAIM, sources)
        assert kept["claims"][0]["label"] == "有支援"
        assert kept["claims"][0]["label"] not in (0, "0")
        assert kept["verify_method_ids"] == ["verify_rules_v0_1", "no_model"]
        missed = _ready(ScriptedCaller(content=content), CLAIM, insufficient_sources)
        assert missed["claims"][0]["label"] == "證據不足"
        assert missed["verify_judge"]["status"] in ("fail_closed", "insufficient")
        assert VERIFY_L1_FAITHFULNESS_METHOD not in missed["verify_method_ids"]


def test_empty_statements_keep_rules_labels() -> None:
    text = f"{CLAIM} I think the bridge is beautiful. Maybe it opened early in Hong Kong."
    sources = [UserSource("s1", SAME, "official", DATE), UserSource("s2", OTHER_YEAR, "primary", DATE)]
    base = run_verify(text, sources)
    report = _ready(ScriptedCaller(content=_judge_json([])), text, sources)
    assert _labels(report) == _labels(base)
    assert "有爭議" in _labels(report)
    assert "非事實主張" in _labels(report)
    assert "ambiguous_stop" in _labels(report)
    assert report["verify_judge"]["status"] == "insufficient"
    assert report["verify_judge"]["used"] is False
    assert report["verify_method_ids"] == ["verify_rules_v0_1", "no_model"]


def test_settled_rules_labels_retained_when_judge_fails() -> None:
    disputed = [UserSource("s1", SAME, "official", DATE), UserSource("s2", OTHER_YEAR, "primary", DATE)]
    cases = [
        (CLAIM, [UserSource("s1", SAME, "official", DATE)], "有支援"),
        (CLAIM, [UserSource("s1", OTHER_YEAR, "named_media", DATE)], "有反證"),
        (CLAIM, disputed, "有爭議"),
        ("I think the bridge is beautiful.", [UserSource("s1", SAME, "official", DATE)], "非事實主張"),
        ("Maybe the bridge opened early in Hong Kong.", [UserSource("s1", SAME, "official", DATE)], "ambiguous_stop"),
    ]
    proposal = _judge_json([
        {"text": CLAIM, "label": "supported", "source_id": "s1", "citation": "not-a-substring"},
    ])
    for text, sources, label in cases:
        report = _ready(ScriptedCaller(content=proposal), text, sources)
        assert report["claims"][0]["label"] == label
        assert report["claims"][0]["label"] not in (0, "0")


def test_rules_path_still_matches_raw_source_text() -> None:
    raw = "The bridge opened in 1998 in Hong\u00adKong."
    assert "HongKong" in normalize_essay(raw)
    assert normalize_essay(raw) != raw
    sources = [UserSource("s1", raw, "official", DATE)]
    base = run_verify(CLAIM, sources)
    failed = _ready(ScriptedCaller(exc=TimeoutError("timeout")), CLAIM, sources)
    assert base["claims"][0]["label"] == "有支援"
    assert failed["claims"][0]["label"] == "有支援"
    assert failed["claims"][0]["supports"][0]["mapping"].startswith("The bridge opened in 1998 in Hong")


def test_failed_decomposition_does_not_invent_or_silent_pass() -> None:
    text = "The Eiffel Tower opened in 1889 and is 330 metres tall."
    sources = [UserSource("s1", "The Eiffel Tower opened in 1889. It is 330 metres tall.", "official", DATE)]
    invented = _judge_json([
        {"text": "The Eiffel Tower is in Paris.", "label": "supported", "source_id": "s1", "citation": "The Eiffel Tower opened in 1889"},
    ])
    partial = _judge_json([
        {"text": "The Eiffel Tower opened in 1889", "label": "supported", "source_id": "s1", "citation": "The Eiffel Tower opened in 1889"},
    ])
    for content in (invented, partial):
        report = _ready(ScriptedCaller(content=content), text, sources)
        assert [claim["text"] for claim in report["claims"]] == [text]
        assert report["claims"][0]["label"] == "證據不足"
        assert VERIFY_L1_FAITHFULNESS_METHOD not in report["verify_method_ids"]


def test_grounded_judge_can_support_a_rules_miss_using_normalized_source() -> None:
    raw = "博物館\u00ad在1998年開放。"
    citation = "博物館在1998年開放。"
    assert citation in normalize_essay(raw)
    assert citation not in raw
    claim = "The museum opened in 1998."
    sources = [UserSource("s1", raw, "official", DATE, "https://example.invalid/museum")]
    assert run_verify(claim, sources)["claims"][0]["label"] == "證據不足"
    caller = ScriptedCaller(content=_judge_json([
        {"text": claim, "label": "supported", "source_id": "s1", "citation": citation, "reasons": ["0"]},
    ]))
    report = _ready(caller, claim, sources)
    judged = report["claims"][0]
    assert judged["label"] == "有支援"
    assert judged["claim_confidence"] in ("low", "mid")
    assert judged["claim_confidence"] != "high"
    assert judged["judge_status"] == "ok"
    assert "0" not in judged["judge_reasons"]
    assert report["verify_judge"] == {"used": True, "method_id": VERIFY_L1_FAITHFULNESS_METHOD, "status": "ok"}
    assert report["verify_method_ids"] == [
        "verify_rules_v0_1",
        VERIFY_L1_FAITHFULNESS_METHOD,
        method_id_for(MODEL),
    ]
    assert report["verify_sources"][0]["url_fetched"] is False
    assert "headline_percent" not in report


def test_raw_only_citation_is_ungrounded() -> None:
    raw = "博物館\u00ad在1998年開放。"
    claim = "The museum opened in 1998."
    sources = [UserSource("s1", raw, "official", DATE)]
    report = _ready(ScriptedCaller(content=_judge_json([
        {"text": claim, "label": "supported", "source_id": "s1", "citation": raw},
    ])), claim, sources)
    assert report["claims"][0]["label"] == "證據不足"
    assert report["verify_judge"]["status"] == "fail_closed"
    assert report["verify_judge"]["used"] is False


def test_negation_and_undated_source_do_not_upgrade() -> None:
    raw = "博物館在1998年開放。"
    claim = "The museum opened in 1998."
    undated = _ready(ScriptedCaller(content=_judge_json([
        {"text": claim, "label": "supported", "source_id": "s1", "citation": raw},
    ])), claim, [UserSource("s1", raw, "official", "")])
    assert undated["claims"][0]["label"] == "證據不足"
    negated = "The bridge did not open in 1998 in Hong Kong."
    kept = _ready(ScriptedCaller(content=_judge_json([
        {"text": negated, "label": "supported", "source_id": "s1", "citation": SAME},
    ])), negated, [UserSource("s1", SAME, "official", DATE)])
    assert kept["claims"][0]["label"] == "證據不足"
    assert kept["claims"][0]["reasons"] == ["claim_negation_not_assessed"]


def test_covering_split_keeps_exact_substrings() -> None:
    text = "The Eiffel Tower opened in 1889 and is 330 metres tall."
    source = "The Eiffel Tower opened in 1889. It is 330 metres tall."
    report = _ready(ScriptedCaller(content=_judge_json([
        {"text": "The Eiffel Tower opened in 1889", "label": "supported", "source_id": "s1", "citation": "The Eiffel Tower opened in 1889"},
        {"text": "is 330 metres tall", "label": "supported", "source_id": "s1", "citation": "It is 330 metres tall."},
    ])), text, [UserSource("s1", source, "official", DATE)])
    texts = [claim["text"] for claim in report["claims"]]
    assert texts == ["The Eiffel Tower opened in 1889", "is 330 metres tall"]
    assert all(part in normalize_essay(text) for part in texts)
    assert all(claim["label"] in ("有支援", "證據不足", "有反證", "有爭議") for claim in report["claims"])
    assert all(claim["claim_confidence"] != "high" for claim in report["claims"])
    assert report["verify_judge"]["status"] == "ok"
    assert report["verify_method_ids"][0] == "verify_rules_v0_1"


def test_verify_fields_do_not_change_headline_or_join_e() -> None:
    report = run_verify(CLAIM, [UserSource("s1", SAME, "official", DATE, "https://example.invalid/x")])
    for key in ("headline_percent", "headline_percent_weighted", "headline_mode", "fuse_rule_id"):
        assert key not in report
    assert report["verify_is_adjudication"] is False
    assert "verify" not in get_args(Role)
    fuse_source = inspect.getsource(compute_headline)
    headline_source = inspect.getsource(build_headline_fields)
    assert "verify_judge" not in fuse_source
    assert "verify_method_ids" not in fuse_source
    assert "run_verify" not in headline_source
    before = build_headline_fields(70.0, {"status": "off", "sources": []}, None, lane_b_on=False, check_v2_report=None)
    after = build_headline_fields(70.0, {"status": "off", "sources": []}, None, lane_b_on=False, check_v2_report=None)
    assert before == after
    assert "verify" not in json.dumps(before)


def test_api_threads_optional_l1_and_mocks_http() -> None:
    raw = "博物館在1998年開放。"
    claim = "The museum opened in 1998."
    caller = ScriptedCaller(content=_judge_json([
        {"text": claim, "label": "supported", "source_id": "s1", "citation": raw},
    ]))
    client = TestClient(create_app(caller))
    response = client.post(
        "/api/v2/verify",
        json={
            "text": claim,
            "sources": [{"source_id": "s1", "text": raw, "kind": "official", "date": DATE, "url": "https://example.invalid/m"}],
            "l1": {"endpoint": LOOP, "model_name": MODEL, "api_key": "local-secret-key"},
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["claims"][0]["label"] == "有支援"
    assert body["verify_sources"][0]["url_fetched"] is False
    assert body["verify_fetch_mode"] == "local_paste_only"
    assert "local-secret-key" not in response.text
    assert caller.calls[0]["url"].startswith("http://127.0.0.1:")
    absent = client.post("/api/v2/verify", json={"text": claim, "sources": [{"source_id": "s1", "text": "other"}]})
    assert absent.status_code == 200
    assert absent.json()["verify_judge"]["status"] == "off"
    assert absent.json()["claims"][0]["label"] == "證據不足"


def test_no_forbidden_verifier_imports() -> None:
    forbidden = ("ragas", "deepeval", "nemoguardrails", "pydantic_ai", "vllm", "litellm", "promptfoo", "garak")
    for relative in ("app/verify_v2/pipeline.py", "app/verify_v2/schemas.py", "app/main.py"):
        tree = ast.parse((ROOT / relative).read_text(encoding="utf-8"))
        modules: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.extend(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules.append(node.module.split(".")[0])
        assert not set(modules) & set(forbidden)
