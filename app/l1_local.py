"""Lane B local model: an OpenAI-compatible server the user already runs.

Ollama on this computer is http://127.0.0.1:11434/v1/chat/completions and needs no key.
Ollama Cloud is https://ollama.com/v1 and needs a Bearer key. This module never downloads a model.
"""

from __future__ import annotations

from urllib.parse import urlparse

from app.providers import (
    ChatCaller,
    HighlightModelReport,
    ProviderError,
    chat_completions_url,
    detect_chat,
    explain_chat,
    structured_highlight_chat,
)

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
# OQ-017-01 display text only. Submit keeps an empty field empty.
L1_URL_PLACEHOLDER = "http://127.0.0.1:11434/v1"


class L1NotReady(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def is_loopback(url: str) -> bool:
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    return parsed.scheme in {"http", "https"} and host in LOOPBACK_HOSTS


def method_id_for(model_name: str) -> str:
    safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in model_name.strip())[:80]
    return f"local_llm:{safe or 'model'}"


def _ready(endpoint: str, model_name: str, api_key: str) -> None:
    if not model_name.strip():
        raise L1NotReady("L1_MODEL_MISSING")
    parsed = urlparse(endpoint.strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or not host:
        raise L1NotReady("L1_ENDPOINT_NOT_LOOPBACK")
    if is_loopback(endpoint):
        return
    if parsed.scheme == "https" and api_key.strip():
        return
    if parsed.scheme == "https":
        raise L1NotReady("L1_CLOUD_KEY_MISSING")
    raise L1NotReady("L1_ENDPOINT_NOT_LOOPBACK")


def _headers(api_key: str) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    return headers


def explain_l1(
    essay: str,
    *,
    endpoint: str,
    model_name: str,
    api_key: str = "",
    caller: ChatCaller,
) -> tuple[list[str], str]:
    _ready(endpoint, model_name, api_key)
    notes = explain_chat(
        url=chat_completions_url(endpoint),
        headers=_headers(api_key),
        model=model_name.strip(),
        essay=essay,
        caller=caller,
    )
    return notes, method_id_for(model_name)


def detect_l1(
    essay: str,
    *,
    endpoint: str,
    model_name: str,
    api_key: str = "",
    caller: ChatCaller,
) -> tuple[float | None, str]:
    _ready(endpoint, model_name, api_key)
    return detect_chat(
        url=chat_completions_url(endpoint),
        headers=_headers(api_key),
        model=model_name.strip(),
        essay=essay,
        caller=caller,
    )


def highlight_l1(
    replay_text: str,
    *,
    endpoint: str,
    model_name: str,
    api_key: str = "",
    caller: ChatCaller,
) -> HighlightModelReport:
    """Loopback-only excerpt call. Does not use the detect/explain https+key exception.

    An empty endpoint is rejected. The Ollama placeholder is not substituted.
    """
    if not model_name.strip():
        raise L1NotReady("L1_MODEL_MISSING")
    if not is_loopback(endpoint):
        raise L1NotReady("L1_ENDPOINT_NOT_LOOPBACK")
    try:
        return structured_highlight_chat(
            url=chat_completions_url(endpoint),
            headers=_headers(api_key),
            model=model_name.strip(),
            replay_text=replay_text,
            caller=caller,
        )
    except OSError as exc:
        # TimeoutError is an OSError. Unreachable is not a painted pass and not a silent 0.
        raise ProviderError("PROVIDER_UNREACHABLE") from exc
