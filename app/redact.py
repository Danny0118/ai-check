"""Best-effort secret scrubbing. Not PDPO-grade cryptography or storage."""

from __future__ import annotations

import contextvars
import logging
from typing import TypeVar

T = TypeVar("T")

_secrets: contextvars.ContextVar[tuple[str, ...]] = contextvars.ContextVar("ai_check_secrets", default=())


def push_secrets(values: list[str]) -> contextvars.Token[tuple[str, ...]]:
    cleaned = tuple(value for value in values if value and len(value.strip()) >= 4)
    return _secrets.set(cleaned)


def reset_secrets(token: contextvars.Token[tuple[str, ...]]) -> None:
    _secrets.reset(token)


def active_secrets() -> tuple[str, ...]:
    return _secrets.get()


def scrub_text(text: str, secrets: tuple[str, ...] | None = None) -> str:
    redacted = text
    for secret in secrets if secrets is not None else active_secrets():
        if secret:
            redacted = redacted.replace(secret, "[REDACTED]")
    return redacted


def scrub_obj(value: T, secrets: tuple[str, ...] | None = None) -> T:
    bag = secrets if secrets is not None else active_secrets()
    if isinstance(value, str):
        return scrub_text(value, bag)  # type: ignore[return-value]
    if isinstance(value, list):
        return [scrub_obj(item, bag) for item in value]  # type: ignore[return-value]
    if isinstance(value, dict):
        cleaned: dict[object, object] = {}
        for key, item in value.items():
            if str(key).lower() in {"api_key", "authorization", "api-key", "x-api-key"}:
                continue
            cleaned[scrub_text(str(key), bag) if isinstance(key, str) else key] = scrub_obj(item, bag)
        return cleaned  # type: ignore[return-value]
    return value


class SecretRedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        secrets = active_secrets()
        if not secrets:
            return True
        message = record.getMessage()
        redacted = scrub_text(message, secrets)
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True


def install_log_filter() -> None:
    names = ("", "uvicorn", "uvicorn.error", "uvicorn.access")
    for name in names:
        logger = logging.getLogger(name) if name else logging.getLogger()
        if not any(isinstance(item, SecretRedactFilter) for item in logger.filters):
            logger.addFilter(SecretRedactFilter())
        for handler in logger.handlers:
            if not any(isinstance(item, SecretRedactFilter) for item in handler.filters):
                handler.addFilter(SecretRedactFilter())
