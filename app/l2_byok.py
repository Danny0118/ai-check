"""Optional L2: the user’s key, the user’s provider, the user’s bill.

Fail closed when the key, opt-in, base URL, or model id is missing.
No outbound call is made in that case. Keys are never written to logs here.
"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import urlparse

from app.chunking import text_windows

from app.providers import (
    ChatCaller,
    chat_completions_url,
    explain_anthropic,
    explain_chat,
    explain_google,
    detect_anthropic,
    detect_chat,
    detect_google,
    score_anthropic,
    score_google,
    score_remote_windows,
)


class L2Closed(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def key_ready(api_key: str, base_url: str, model: str, opt_in: bool) -> bool:
    if not opt_in:
        return False
    if not api_key.strip() or not base_url.strip() or not model.strip():
        return False
    return _url_ok(base_url)


def _url_ok(base_url: str) -> bool:
    parsed = urlparse(base_url.strip())
    if parsed.username or parsed.password or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if parsed.scheme == "https":
        return True
    return parsed.scheme == "http" and host in {"127.0.0.1", "localhost", "::1"}


def method_id_for(base_url: str) -> str:
    host = (urlparse(base_url.strip()).hostname or "provider").lower()
    safe = "".join(ch if ch.isalnum() or ch in ".-" else "_" for ch in host)[:80]
    return f"byok:{safe}"


def assert_configured(api_key: str, base_url: str, model: str, opt_in: bool) -> None:
    if not opt_in:
        raise L2Closed("L2_OPT_IN_REQUIRED")
    if not api_key.strip():
        raise L2Closed("L2_FAIL_CLOSED")
    if not base_url.strip() or not model.strip() or not _url_ok(base_url):
        raise L2Closed("L2_FAIL_CLOSED")


def score_l2(
    essay: str,
    *,
    api_key: str,
    base_url: str,
    model: str,
    opt_in: bool,
    caller: ChatCaller,
) -> tuple[int, str, int]:
    assert_configured(api_key, base_url, model, opt_in)
    method = method_id_for(base_url)
    percent, chunks = score_remote_windows(
        essay,
        endpoint=base_url,
        model=model.strip(),
        caller=caller,
        headers={
            "Authorization": f"Bearer {api_key.strip()}",
            "Content-Type": "application/json",
        },
        unreachable_code="BYOK_PROVIDER_UNAVAILABLE",
    )
    return percent, method, chunks


OPENAI_DEFAULT_BASE = "https://api.openai.com/v1"
NVIDIA_BASE = "https://integrate.api.nvidia.com/v1"
NVIDIA_RPM = 40
_NVIDIA_WINDOW_SECONDS = 60.0
_nvidia_lock = threading.Lock()
_nvidia_hits: list[float] = []
_NVIDIA_MODEL_RE = re.compile(r"^[A-Za-z0-9._-]{1,80}/[A-Za-z0-9._:-]{1,80}$")


def _model_ok(model: str) -> bool:
    text = model.strip()
    if not text or len(text) > 160:
        return False
    if any(ch.isspace() for ch in text) or "/" in text or "\\" in text or "://" in text:
        return False
    return True


def _nvidia_model_ok(model: str) -> bool:
    return _NVIDIA_MODEL_RE.fullmatch(model.strip()) is not None


def reset_nvidia_slots() -> None:
    with _nvidia_lock:
        _nvidia_hits.clear()


def reserve_nvidia_slots(count: int, *, now: float | None = None) -> None:
    """Hold slots before any NVIDIA call. A full minute of 40 blocks the next send."""
    if count < 1:
        return
    moment = time.monotonic() if now is None else now
    with _nvidia_lock:
        cutoff = moment - _NVIDIA_WINDOW_SECONDS
        kept = [stamp for stamp in _nvidia_hits if stamp > cutoff]
        if len(kept) + count > NVIDIA_RPM:
            _nvidia_hits[:] = kept
            raise L2Closed("NVIDIA_RPM_LIMIT")
        kept.extend([moment] * count)
        _nvidia_hits[:] = kept


@dataclass(frozen=True)
class OpenAISpec:
    api_key: str = ""
    model: str = ""
    base_url: str = ""
    override_base_url: bool = False


@dataclass(frozen=True)
class KeyModelSpec:
    api_key: str = ""
    model: str = ""


@dataclass(frozen=True)
class ProviderSpec:
    openai: OpenAISpec = field(default_factory=OpenAISpec)
    anthropic: KeyModelSpec = field(default_factory=KeyModelSpec)
    google: KeyModelSpec = field(default_factory=KeyModelSpec)
    nvidia: KeyModelSpec = field(default_factory=KeyModelSpec)


@dataclass(frozen=True)
class ByokTarget:
    kind: str
    api_key: str
    base_url: str
    model: str
    secret: str = ""
    region: str = ""


def collect_targets(
    providers: ProviderSpec,
    *,
    legacy_key: str,
    legacy_url: str,
    legacy_model: str,
    legacy_opt: bool,
) -> list[ByokTarget]:
    targets: list[ByokTarget] = []
    openai = providers.openai
    if openai.api_key.strip() and _model_ok(openai.model):
        if openai.override_base_url:
            if _url_ok(openai.base_url):
                targets.append(ByokTarget("openai", openai.api_key.strip(), openai.base_url.strip(), openai.model.strip()))
        else:
            targets.append(ByokTarget("openai", openai.api_key.strip(), OPENAI_DEFAULT_BASE, openai.model.strip()))
    anthropic = providers.anthropic
    if anthropic.api_key.strip() and _model_ok(anthropic.model):
        targets.append(ByokTarget("anthropic", anthropic.api_key.strip(), "https://api.anthropic.com", anthropic.model.strip()))
    google = providers.google
    if google.api_key.strip() and _model_ok(google.model):
        targets.append(ByokTarget("google", google.api_key.strip(), "https://generativelanguage.googleapis.com", google.model.strip()))
    nvidia = providers.nvidia
    if nvidia.api_key.strip() and _nvidia_model_ok(nvidia.model):
        targets.append(ByokTarget("nvidia", nvidia.api_key.strip(), NVIDIA_BASE, nvidia.model.strip()))
    if legacy_opt and key_ready(legacy_key, legacy_url, legacy_model, True):
        targets.append(ByokTarget("openai", legacy_key.strip(), legacy_url.strip(), legacy_model.strip()))
    return targets


def providers_touched(
    providers: ProviderSpec,
    *,
    legacy_key: str,
    legacy_url: str,
    legacy_opt: bool,
) -> bool:
    openai = providers.openai
    return any(
        (
            openai.api_key.strip(),
            openai.model.strip(),
            openai.override_base_url and openai.base_url.strip(),
            providers.anthropic.api_key.strip(),
            providers.anthropic.model.strip(),
            providers.google.api_key.strip(),
            providers.google.model.strip(),
            providers.nvidia.api_key.strip(),
            providers.nvidia.model.strip(),
            legacy_opt and (legacy_key.strip() or legacy_url.strip()),
        )
    )


def score_target(essay: str, target: ByokTarget, caller: ChatCaller) -> tuple[int, str, int]:
    if target.kind == "openai":
        return score_l2(
            essay,
            api_key=target.api_key,
            base_url=target.base_url,
            model=target.model,
            opt_in=True,
            caller=caller,
        )
    if target.kind == "anthropic":
        percent, chunks = score_anthropic(essay, api_key=target.api_key, model=target.model, caller=caller)
        return percent, "byok:api.anthropic.com", chunks
    if target.kind == "google":
        percent, chunks = score_google(essay, api_key=target.api_key, model=target.model, caller=caller)
        return percent, "byok:generativelanguage.googleapis.com", chunks
    if target.kind == "nvidia":
        reserve_nvidia_slots(len(text_windows(essay, cap=4)))
        percent, chunks = score_remote_windows(
            essay,
            endpoint=target.base_url,
            model=target.model,
            caller=caller,
            headers={
                "Authorization": f"Bearer {target.api_key}",
                "Content-Type": "application/json",
            },
            unreachable_code="BYOK_PROVIDER_UNAVAILABLE",
            extra={"temperature": 0, "max_tokens": 800, "stream": False},
        )
        return percent, "byok:integrate.api.nvidia.com", chunks
    raise L2Closed("L2_FAIL_CLOSED")


def explain_target(essay: str, target: ByokTarget, caller: ChatCaller) -> tuple[list[str], str]:
    """One explanation call. The returned notes are not a percent and must not be averaged."""
    if target.kind == "openai":
        notes = explain_chat(
            url=chat_completions_url(target.base_url),
            headers={"Authorization": f"Bearer {target.api_key}", "Content-Type": "application/json"},
            model=target.model,
            essay=essay,
            caller=caller,
        )
        return notes, method_id_for(target.base_url)
    if target.kind == "anthropic":
        return explain_anthropic(essay, api_key=target.api_key, model=target.model, caller=caller), "byok:api.anthropic.com"
    if target.kind == "google":
        return (
            explain_google(essay, api_key=target.api_key, model=target.model, caller=caller),
            "byok:generativelanguage.googleapis.com",
        )
    if target.kind == "nvidia":
        reserve_nvidia_slots(1)
        notes = explain_chat(
            url=chat_completions_url(target.base_url),
            headers={"Authorization": f"Bearer {target.api_key}", "Content-Type": "application/json"},
            model=target.model,
            essay=essay,
            caller=caller,
            extra={"temperature": 0, "max_tokens": 800, "stream": False},
        )
        return notes, "byok:integrate.api.nvidia.com"
    raise L2Closed("L2_FAIL_CLOSED")


def detect_target(essay: str, target: ByokTarget, caller: ChatCaller) -> tuple[float | None, str]:
    """One detector call. A missing probability stays missing."""
    if target.kind == "openai":
        return detect_chat(
            url=chat_completions_url(target.base_url),
            headers={"Authorization": f"Bearer {target.api_key}", "Content-Type": "application/json"},
            model=target.model,
            essay=essay,
            caller=caller,
        )
    if target.kind == "anthropic":
        return detect_anthropic(essay, api_key=target.api_key, model=target.model, caller=caller)
    if target.kind == "google":
        return detect_google(essay, api_key=target.api_key, model=target.model, caller=caller)
    if target.kind == "nvidia":
        reserve_nvidia_slots(1)
        return detect_chat(
            url=chat_completions_url(target.base_url),
            headers={"Authorization": f"Bearer {target.api_key}", "Content-Type": "application/json"},
            model=target.model,
            essay=essay,
            caller=caller,
            extra={"temperature": 0, "max_tokens": 800, "stream": False},
        )
    raise L2Closed("L2_FAIL_CLOSED")
