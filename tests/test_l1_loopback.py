"""WI-08: L1 placeholder is display-only; new highlight and judge calls stay loopback."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.l1_local import L1NotReady, _ready, detect_l1, explain_l1, highlight_l1, is_loopback
from app.lane_a import LaneAInput, run_lane_a
from app.main import L1_URL_PLACEHOLDER, create_app, l1_endpoint_for_submit, require_loopback_l1
from app.providers import ProviderError
from app.verify_v2 import UserSource, run_verify

ROOT = Path(__file__).resolve().parents[1]
ESSAY = (
    "I kept the lab notebook open on the bench. The first reading was 12.4, "
    "then the heater clicked off, and the second reading fell to 9.1."
)
RULES = "Include a method section and two observations from your own lab notes. Marks: clarity 10."
LOOP = "http://127.0.0.1:11434/v1"
MODEL = "llama3.1"
SECRET = "local-SECRET-key-88"
CLAIM = "The bridge opened in 1998 in Hong Kong."
SAME = "Records show the bridge opened in 1998 in Hong Kong."
DATE = "2024-01-02"
CLOUD = "https://ollama.com/v1"
NON_LOOPBACK = (
    CLOUD,
    "https://api.openai.com/v1",
    "http://10.0.0.8:11434/v1",
    "http://192.168.1.9/v1",
    "http://example.com/v1",
)


class RecordingCaller:
    def __init__(self, content: str = "{}", *, exc: BaseException | None = None, highlight_exc: BaseException | None = None) -> None:
        self.content = content
        self.exc = exc
        self.highlight_exc = highlight_exc
        self.urls: list[str] = []
        self.models: list[object] = []

    def post_json(
        self,
        url: str,
        headers: dict[str, str],
        payload: dict[str, object],
        timeout: float,
    ) -> dict[str, object]:
        del headers, timeout
        self.urls.append(url)
        self.models.append(payload.get("model"))
        if "exact substrings" in json.dumps(payload):
            if self.highlight_exc is not None:
                raise self.highlight_exc
        elif self.exc is not None:
            raise self.exc
        return {"choices": [{"message": {"content": self.content}}]}


def _score(caller: RecordingCaller, **extra: object) -> object:
    body: dict[str, object] = {
        "essay": ESSAY,
        "requirements_text": RULES,
        "acknowledged": True,
        "preference": "L0",
        "l1": {"endpoint": "", "model_name": "", "api_key": ""},
        "providers": {"openai": {"api_key": "sk-openai-SECRET-1234", "model": "gpt-4o-mini"}},
    }
    body.update(extra)
    return TestClient(create_app(caller)).post("/api/score", json=body)


def _lane(endpoint: str, model_name: str, api_key: str = "") -> dict[str, object]:
    return {
        "sources": ["L1"],
        "min_chars": 20,
        "model_endpoint": endpoint,
        "model_name": model_name,
        "model_api_key": api_key,
    }


def test_empty_url_stays_empty_and_placeholder_is_only_on_the_inputs() -> None:
    assert l1_endpoint_for_submit("") == ""
    assert l1_endpoint_for_submit("   ") == ""
    assert l1_endpoint_for_submit("") != L1_URL_PLACEHOLDER
    assert l1_endpoint_for_submit(L1_URL_PLACEHOLDER) == L1_URL_PLACEHOLDER
    assert L1_URL_PLACEHOLDER == "http://127.0.0.1:11434/v1"

    client = TestClient(create_app())
    for path in ("/", "/?lang=en"):
        html = client.get(path).text
        assert html.count('placeholder="http://127.0.0.1:11434/v1"') == 2
        assert 'value="http://127.0.0.1:11434/v1"' not in html
        for field_id in ("l1-endpoint", "lane-a-l1-endpoint"):
            tag = html.split(f'id="{field_id}"', 1)[1].split(">", 1)[0]
            assert 'placeholder="http://127.0.0.1:11434/v1"' in tag
            assert "value=" not in tag

    caller = RecordingCaller()
    missing_url = _score(
        caller,
        preference="L1",
        l1={"endpoint": "", "model_name": MODEL, "api_key": SECRET},
    )
    assert missing_url.status_code == 422
    assert missing_url.json()["detail"]["code"] == "L1_ENDPOINT_NOT_LOOPBACK"
    assert caller.urls == []
    assert L1_URL_PLACEHOLDER not in missing_url.text
    assert SECRET not in missing_url.text


def test_model_name_stays_required_and_name_placeholder_is_not_submitted() -> None:
    caller = RecordingCaller()
    with pytest.raises(L1NotReady) as missing:
        _ready(LOOP, "  ", "")
    assert missing.value.code == "L1_MODEL_MISSING"
    with pytest.raises(L1NotReady) as highlight_missing:
        highlight_l1(ESSAY, endpoint=LOOP, model_name="", caller=caller)
    assert highlight_missing.value.code == "L1_MODEL_MISSING"
    with pytest.raises(L1NotReady) as gate:
        require_loopback_l1(LOOP, "")
    assert gate.value.code == "L1_MODEL_MISSING"
    assert caller.urls == []

    response = _score(caller, preference="L1", l1={"endpoint": LOOP, "model_name": "", "api_key": ""})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "L1_MODEL_MISSING"
    assert caller.urls == []
    assert MODEL not in [str(model) for model in caller.models]

    quiet = RecordingCaller(content=json.dumps({
        "statements": [{"text": CLAIM, "label": "supported", "source_id": "s1", "citation": SAME}],
    }))
    report = run_verify(
        CLAIM,
        [UserSource("s1", "Tea prices rose in Kyoto last spring.", "official", DATE)],
        l1_endpoint=LOOP,
        l1_model_name="",
        caller=quiet,
    )
    assert quiet.urls == []
    assert report["verify_judge"]["used"] is False
    assert report["claims"][0]["label"] == "證據不足"
    assert "verify_l1_faithfulness_v0" not in report["verify_method_ids"]


def test_new_methods_reject_non_loopback_and_detect_explain_cloud_stays() -> None:
    caller = RecordingCaller(content=json.dumps({"label": "human", "ai_probability": 0.2, "notes": ["kept"]}))
    _ready(CLOUD, MODEL, "cloud-key")
    detect_l1(ESSAY, endpoint=CLOUD, model_name=MODEL, api_key="cloud-key", caller=caller)
    explain_l1(ESSAY, endpoint=CLOUD, model_name=MODEL, api_key="cloud-key", caller=caller)
    assert caller.urls == [f"{CLOUD}/chat/completions", f"{CLOUD}/chat/completions"]

    for endpoint in NON_LOOPBACK:
        assert is_loopback(endpoint) is False
        with pytest.raises(L1NotReady) as rejected:
            highlight_l1(ESSAY, endpoint=endpoint, model_name=MODEL, api_key="cloud-key", caller=caller)
        assert rejected.value.code == "L1_ENDPOINT_NOT_LOOPBACK"
        with pytest.raises(L1NotReady) as gated:
            require_loopback_l1(endpoint, MODEL)
        assert gated.value.code == "L1_ENDPOINT_NOT_LOOPBACK"
    assert len(caller.urls) == 2

    for endpoint in (LOOP, "http://localhost:11434/v1", "http://[::1]:11434/v1"):
        require_loopback_l1(endpoint, MODEL)

    lane = run_lane_a(
        ESSAY,
        LaneAInput(sources=("L1",), min_chars=20, model_endpoint=CLOUD, model_name=MODEL, model_api_key="cloud-key"),
        RecordingCaller(content=json.dumps({"label": "human", "ai_probability": 0.2})),
    )
    source = lane["sources"][0]
    assert source["status"] == "ok"
    assert source["ai_probability"] == 0.2
    assert source["highlight"]["evidence_status"] == "fail_closed"
    assert source["highlight"]["message_zh"] == "證據不足"
    assert source["highlight"]["reasons"] == ["L1_ENDPOINT_NOT_LOOPBACK"]
    assert source["highlight"]["spans"] == []

    score = _score(
        caller,
        preference="L1",
        l1={"endpoint": CLOUD, "model_name": MODEL, "api_key": "cloud-key-99"},
    )
    assert score.status_code == 200
    assert "https://api.openai.com" not in score.text
    assert all(url.startswith(CLOUD) for url in caller.urls[2:])
    highlights = score.json()["highlights"]["sources"]
    assert all(item.get("source_id") != "L0" for item in highlights)


def test_highlight_and_judge_failures_are_not_a_pass_or_a_silent_zero() -> None:
    detect = json.dumps({"label": "human", "ai_probability": 0.2})
    spec = LaneAInput(sources=("L1",), min_chars=20, model_endpoint=LOOP, model_name=MODEL)

    class BadHighlight(RecordingCaller):
        def post_json(self, url: str, headers: dict[str, str], payload: dict[str, object], timeout: float) -> dict[str, object]:
            self.urls.append(url)
            if "exact substrings" in json.dumps(payload):
                return {"choices": [{"message": {"content": "not json"}}]}
            return {"choices": [{"message": {"content": detect}}]}

    class MissingQuote(RecordingCaller):
        def post_json(self, url: str, headers: dict[str, str], payload: dict[str, object], timeout: float) -> dict[str, object]:
            self.urls.append(url)
            if "exact substrings" in json.dumps(payload):
                body = json.dumps({"label": "ai", "ai_probability": 0, "excerpts": [{"text": "not in the draft"}]})
                return {"choices": [{"message": {"content": body}}]}
            return {"choices": [{"message": {"content": detect}}]}

    for result in (
        run_lane_a(ESSAY, spec, RecordingCaller(content=detect, highlight_exc=ProviderError("PROVIDER_UNREACHABLE"))),
        run_lane_a(ESSAY, spec, RecordingCaller(content=detect, highlight_exc=TimeoutError("timeout"))),
        run_lane_a(ESSAY, spec, BadHighlight()),
        run_lane_a(ESSAY, spec, MissingQuote()),
    ):
        source = result["sources"][0]
        assert source["ai_probability"] == 0.2
        assert source["ai_probability"] != 0
        highlight = source["highlight"]
        assert highlight["evidence_status"] == "fail_closed"
        assert highlight["message_zh"] == "證據不足"
        assert highlight["spans"] == []
        assert highlight["reasons"]
        assert "有支援" not in highlight["reasons"]

    sources = [UserSource("s1", SAME, "official", DATE)]
    settled = run_verify(CLAIM, sources)
    assert settled["claims"][0]["label"] == "有支援"
    for exc in (ProviderError("PROVIDER_UNREACHABLE"), TimeoutError("timeout"), OSError("down")):
        failed = run_verify(CLAIM, sources, l1_endpoint=LOOP, l1_model_name=MODEL, caller=RecordingCaller(exc=exc))
        assert failed["claims"][0]["label"] == "有支援"
        assert failed["verify_judge"]["status"] == "fail_closed"
        assert failed["verify_judge"]["used"] is False
        assert "連線失敗" in failed["claims"][0]["judge_reasons"]
        assert "verify_l1_faithfulness_v0" not in failed["verify_method_ids"]
    garbled = run_verify(CLAIM, sources, l1_endpoint=LOOP, l1_model_name=MODEL, caller=RecordingCaller(content="not json"))
    assert garbled["claims"][0]["label"] == "有支援"
    assert garbled["verify_judge"]["used"] is False

    blocked = run_verify(
        CLAIM,
        [UserSource("s1", "Tea prices rose in Kyoto last spring.", "official", DATE)],
        l1_endpoint=CLOUD,
        l1_model_name=MODEL,
        l1_api_key="cloud-key",
        caller=RecordingCaller(content=json.dumps({
            "statements": [{"text": CLAIM, "label": "supported", "source_id": "s1", "citation": SAME}],
        })),
    )
    assert blocked["claims"][0]["label"] == "證據不足"
    assert blocked["verify_judge"]["used"] is False
    assert blocked["verify_sources"][0]["url_fetched"] is False


def test_app_does_not_spawn_a_server_download_weights_or_store_the_slot(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbid(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("model server or download was started")

    monkeypatch.setattr("subprocess.Popen", forbid)
    monkeypatch.setattr("subprocess.run", forbid)
    module = (ROOT / "app" / "l1_local.py").read_text(encoding="utf-8")
    assert "never downloads a model" in module
    for banned in ("subprocess", "urlretrieve", "urlopen", "ollama pull", "Popen"):
        assert banned not in module

    caller = RecordingCaller(content=json.dumps({
        "label": "unknown",
        "ai_probability": None,
        "excerpts": [{"text": "lab notebook", "reason": "kept"}],
    }))
    highlight_l1(ESSAY, endpoint=LOOP, model_name=MODEL, caller=caller)
    assert caller.urls == [f"{LOOP}/chat/completions"]

    client = TestClient(create_app(RecordingCaller(content="{}")))
    sent = client.post(
        "/api/score",
        json={
            "essay": ESSAY,
            "requirements_text": RULES,
            "acknowledged": True,
            "preference": "L1",
            "l1": {"endpoint": CLOUD, "model_name": MODEL, "api_key": SECRET},
        },
    )
    assert sent.status_code == 200
    assert sent.headers["cache-control"] == "no-store"
    assert SECRET not in sent.text
    page = client.get("/").text
    assert SECRET not in page
    assert f'value="{CLOUD}"' not in page
    assert "金鑰只留在這一頁" in page
