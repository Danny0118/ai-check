"""Verify content-hash archive (ENGSPEC-013 §4.5, OQ-V2-03; DELTA-001 IR14-06): a local JSON export, no account,
no upload. Unkeyed SHA-256 only, so it shows the text is unchanged, not who made it; the module name is internal.

The archive carries the claim list with labels, the source digest, a sha256 of the checked text, and a UTC
timestamp. `manifest_sha256` covers every other field so an edited export no longer matches.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import datetime, timezone

ARCHIVE_SCHEMA = "ai-check-verify-archive-v0.1"
ARCHIVE_STORE = "local_file_export"
ARCHIVE_KEYS: frozenset[str] = frozenset(
    {
        "archive_schema",
        "archive_store",
        "account_required",
        "verify_schema",
        "claims",
        "source_digest",
        "content_sha256",
        "created_at",
        "manifest_sha256",
    }
)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical(payload: Mapping[str, object]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def manifest_digest(archive: Mapping[str, object]) -> str:
    return _sha256(_canonical({key: value for key, value in archive.items() if key != "manifest_sha256"}))


def build_archive(report: Mapping[str, object], content: str, *, now: datetime | None = None) -> dict[str, object]:
    claims = report.get("claims")
    sources = report.get("verify_sources")
    stamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    archive: dict[str, object] = {
        "archive_schema": ARCHIVE_SCHEMA,
        "archive_store": ARCHIVE_STORE,
        "account_required": False,
        "verify_schema": report.get("verify_schema"),
        "claims": [
            {"claim_id": claim.get("claim_id"), "text": claim.get("text"), "label": claim.get("label")}
            for claim in (claims if isinstance(claims, list) else [])
            if isinstance(claim, dict)
        ],
        "source_digest": list(sources) if isinstance(sources, list) else [],
        "content_sha256": _sha256(content),
        "created_at": stamp.isoformat(timespec="seconds"),
    }
    archive["manifest_sha256"] = manifest_digest(archive)
    return archive


def archive_matches(archive: Mapping[str, object], content: str) -> bool:
    return archive.get("content_sha256") == _sha256(content) and archive.get("manifest_sha256") == manifest_digest(archive)
