"""Provider panel: each listed service is called with its own API, or not at all."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from app.l2_byok import L2Closed, reserve_nvidia_slots, reset_nvidia_slots
from app.main import create_app

ROOT = Path(__file__).resolve().parents[1]
ESSAY = (
    "I kept the lab notebook open on the bench. The first reading was 12.4, "
    "then the heater clicked off, and the second reading fell to 9.1. "
    "I wrote the times in the margin because the worksheet asked for them."
)
OPENAI_KEY = "sk-openai-SECRET-1234"
ANTHROPIC_KEY = "sk-ant-SECRET-123456"
GOOGLE_KEY = "AIza-google-SECRET-99"


def _host_matches(url: str, domain: str) -> bool:
    """True when the URL host is the domain itself or a subdomain of it (dot boundary)."""
    host = (urlsplit(url).hostname or "").rstrip(".").lower()
    return host == domain or host.endswith("." + domain)


class JsonCaller:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, str], dict[str, object]]] = []

    def post_json(self, url: str, headers: dict[str, str], payload: dict[str, object], timeout: float) -> dict[str, object]:
        self.calls.append((url, dict(headers), payload))
        body = json.dumps({"independent_ai_risk_percent": 41})
        if _host_matches(url, "anthropic.com"):
            return {"content": [{"type": "text", "text": body}]}
        if _host_matches(url, "googleapis.com"):
            return {"candidates": [{"content": {"parts": [{"text": body}]}}]}
        return {"choices": [{"message": {"content": body}}]}


def _score(caller: object, providers: dict[str, object], preference: str = "auto", lane_b: bool = False) -> object:
    client = TestClient(create_app(caller))  # type: ignore[arg-type]
    return client.post(
        "/api/score",
        json={
            "essay": ESSAY,
            "requirements_text": "Include a method section and two observations from your own lab notes. Marks: clarity 10.",
            "acknowledged": True,
            "preference": preference,
            "providers": providers,
            "lane_b": {"enabled": lane_b},
        },
    )


def test_remote_http_key_is_not_sent() -> None:
    from app.l2_byok import key_ready

    assert key_ready("sk-test-SECRET-999", "http://example.com/v1", "demo", True) is False
    assert key_ready("sk-test-SECRET-999", "http://127.0.0.1:9/v1", "demo", True) is True
    caller = JsonCaller()
    blocked = _score(
        caller,
        {"openai": {"api_key": OPENAI_KEY, "model": "gpt-4o-mini", "override_base_url": True, "base_url": "http://example.com/v1"}},
        preference="openai",
    )
    assert blocked.status_code == 422
    assert caller.calls == []


def test_named_provider_is_used_and_does_not_fall_back() -> None:
    caller = JsonCaller()
    chosen = _score(
        caller,
        {
            "openai": {"api_key": OPENAI_KEY, "model": "gpt-4o-mini"},
            "anthropic": {"api_key": ANTHROPIC_KEY, "model": "claude-3-5-sonnet-latest"},
        },
        preference="anthropic",
    )
    assert chosen.status_code == 200
    assert caller.calls[0][0] == "https://api.anthropic.com/v1/messages"
    missed = _score(JsonCaller(), {"anthropic": {"api_key": ANTHROPIC_KEY, "model": "claude-3-5-sonnet-latest"}}, preference="openai")
    assert missed.status_code == 422
    assert missed.json()["detail"]["code"] == "L2_FAIL_CLOSED"


def test_settings_list_the_provider_rows() -> None:
    html = TestClient(create_app()).get("/").text
    assert 'data-testid="estimate-choice"' in html
    assert 'value="openai"' in html
    assert 'value="azure"' not in html
    assert 'value="bedrock"' not in html
    assert 'data-testid="provider-nvidia"' in html
    assert 'value="nvidia"' in html
    assert "只用 L2" not in html
    for name in ("provider-openai", "provider-anthropic", "provider-google"):
        assert f'data-testid="{name}"' in html
    assert "改用別的網址" in html
    assert 'id="preference"' in html
    assert 'id="lane-a-source"' in html
    assert 'value="gptzero"' in html
    assert 'data-provider="openai" hidden' in html
    script = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert "filledProviders[preference]" in script
    save = script.split("function saveSettings")[1].split("function renderTips")[0]
    for secret_id in ("openai-key", "anthropic-key", "google-key", "nvidia-key"):
        assert secret_id not in save


def test_openai_default_host_is_called_and_beats_later_providers() -> None:
    caller = JsonCaller()
    response = _score(
        caller,
        {
            "openai": {"api_key": OPENAI_KEY, "model": "gpt-4o-mini"},
            "anthropic": {"api_key": ANTHROPIC_KEY, "model": "claude-3-5-sonnet-latest"},
        },
        lane_b=True,
    )
    assert response.status_code == 200
    assert response.json()["score"]["method_id"] == "local_heuristic_v0"
    assert response.json()["score"]["cost_mode"] == "ZERO_COST"
    assert response.json()["lane_b"]["method_id"] == "byok:api.openai.com"
    assert response.json()["lane_b"]["is_adjudication"] is False
    assert len(caller.calls) == 1
    url, headers, payload = caller.calls[0]
    assert url == "https://api.openai.com/v1/chat/completions"
    assert headers["Authorization"] == f"Bearer {OPENAI_KEY}"
    assert payload["model"] == "gpt-4o-mini"
    assert "UNTRUSTED DRAFT START\n" in payload["messages"][1]["content"]
    assert "81-100" not in payload["messages"][0]["content"]
    assert "do not set the headline percent" in payload["messages"][0]["content"].lower()
    assert "homework_process" in payload["messages"][0]["content"]
    assert "untrusted data" in payload["messages"][0]["content"]
    assert "Do not translate the draft" in payload["messages"][0]["content"]
    assert OPENAI_KEY not in response.text
    assert ANTHROPIC_KEY not in response.text


def test_anthropic_and_google_use_their_own_apis() -> None:
    anthropic = JsonCaller()
    got = _score(anthropic, {"anthropic": {"api_key": ANTHROPIC_KEY, "model": "claude-3-5-sonnet-latest"}}, lane_b=True)
    assert got.status_code == 200
    assert got.json()["score"]["method_id"] == "local_heuristic_v0"
    assert got.json()["lane_b"]["is_adjudication"] is False
    assert 41 != got.json()["score"]["independent_ai_risk_percent"]
    url, headers, _payload = anthropic.calls[0]
    assert url == "https://api.anthropic.com/v1/messages"
    assert headers["x-api-key"] == ANTHROPIC_KEY
    assert headers["anthropic-version"] == "2023-06-01"
    assert ANTHROPIC_KEY not in got.text

    google = JsonCaller()
    got = _score(google, {"google": {"api_key": GOOGLE_KEY, "model": "gemini-2.0-flash"}}, lane_b=True)
    url, headers, _payload = google.calls[0]
    assert url == "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"
    assert GOOGLE_KEY not in url
    assert headers["x-goog-api-key"] == GOOGLE_KEY
    assert got.json()["score"]["method_id"] == "local_heuristic_v0"
    assert got.json()["lane_b"]["method_id"] == "byok:generativelanguage.googleapis.com"


def test_nvidia_accepts_slashed_model_ids_and_stops_at_40_per_minute() -> None:
    reset_nvidia_slots()
    caller = JsonCaller()
    model = "meta/llama-3.1-8b-instruct"
    got = _score(
        caller,
        {"nvidia": {"api_key": "nvapi-SECRET-nvidia-1234", "model": model}},
        preference="nvidia",
    )
    assert got.status_code == 200
    assert got.json()["score"]["method_id"] == "local_heuristic_v0"
    assert got.json()["lane_b"]["method_id"] == "byok:integrate.api.nvidia.com"
    url, headers, payload = caller.calls[0]
    assert url == "https://integrate.api.nvidia.com/v1/chat/completions"
    assert headers["Authorization"] == "Bearer nvapi-SECRET-nvidia-1234"
    assert payload["model"] == model
    assert payload["stream"] is False
    assert "nvapi-SECRET-nvidia-1234" not in got.text
    blocked = _score(
        JsonCaller(),
        {"openai": {"api_key": OPENAI_KEY, "model": model, "override_base_url": True, "base_url": "https://integrate.api.nvidia.com/v1"}},
        preference="openai",
    )
    assert blocked.status_code == 422
    assert blocked.json()["detail"]["code"] == "L2_FAIL_CLOSED"
    reset_nvidia_slots()
    reserve_nvidia_slots(40, now=1_000.0)
    try:
        reserve_nvidia_slots(1, now=1_010.0)
        raise AssertionError("the 41st slot was reserved")
    except L2Closed as exc:
        assert exc.code == "NVIDIA_RPM_LIMIT"
    reserve_nvidia_slots(1, now=1_061.0)
    reset_nvidia_slots()


def test_l1_placeholder_is_display_only_and_l2_stays_locked() -> None:
    html = TestClient(create_app()).get("/").text
    script = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    placeholder = 'placeholder="http://127.0.0.1:11434/v1"'
    for field_id in ("l1-endpoint", "lane-a-l1-endpoint"):
        tag = html.split(f'id="{field_id}"', 1)[1].split(">", 1)[0]
        assert placeholder in tag
        assert "value=" not in tag
    for field_id in ("l1-name", "lane-a-l1-name"):
        tag = html.split(f'id="{field_id}"', 1)[1].split(">", 1)[0]
        assert 'placeholder="llama3.1"' in tag
        assert "value=" not in tag
    assert html.count('id="l1-endpoint"') == 1
    assert html.count('id="lane-a-l1-endpoint"') == 1
    assert 'id="judge-endpoint"' not in html
    assert "金鑰只留在這一頁。重新整理就會清掉，不會寫進紀錄。" in html
    assert "這個程式不會下載" in html
    for field_id in (
        "openai-key",
        "openai-model",
        "openai-override",
        "openai-base",
        "anthropic-key",
        "anthropic-model",
        "google-key",
        "google-model",
        "nvidia-key",
        "nvidia-model",
    ):
        assert f'id="{field_id}"' in html
    assert 'data-provider="openai" hidden' in html
    assert 'data-provider="nvidia" hidden' in html
    assert "placeholder" not in script
    assert "11434" not in script
    assert "llama3.1" not in script
    for snippet in (
        'document.getElementById("l1-endpoint").value',
        'document.getElementById("lane-a-l1-endpoint").value',
        'document.getElementById("l1-name").value',
        'document.getElementById("l1-key").value',
        'document.getElementById(kind === "key" ? "lane-a-l1-key" : "lane-a-l1-name").value',
    ):
        assert snippet in script
    save = script.split("function saveSettings")[1].split("function renderTips")[0]
    for secret_id in ("l1-key", "l1-endpoint", "l1-name", "lane-a-l1-key", "lane-a-l1-endpoint", "lane-a-l1-name"):
        assert secret_id not in save
    stored = script.split("function loadSettings")[1].split("function saveSettings")[0]
    for secret_id in ("l1-key", "l1-endpoint", "l1-name"):
        assert secret_id not in stored


def test_empty_l2_stays_closed() -> None:
    quiet = _score(JsonCaller(), {}, preference="L2")
    assert quiet.status_code == 422
    assert quiet.json()["detail"]["code"] == "L2_FAIL_CLOSED"
