"""R-Native Lane A local Binoculars adapter (D-BINO).

The probe checks a local weights directory and imports a local package.
It does not contact a network and it does not load model weights.
Missing weights or runtime fail closed to the stub envelope.
A raw score is not an AI percent and is not written into tip fuse.
"""

from __future__ import annotations

import hashlib
import importlib
import math
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.r_native.lane_a_stub import run_lane_a_stub
from app.r_native.profile import PROFILE_ID

WEIGHTS_DIR_ENV = "AI_CHECK_R_NATIVE_BINO_WEIGHTS_DIR"
RUNTIME_ENV = "AI_CHECK_R_NATIVE_BINO_RUNTIME"
_DEFAULT_RUNTIME_PACKAGE = "binoculars"
_PACKAGE_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")
_OFFLINE_ENV = (
    "HF_HUB_OFFLINE",
    "TRANSFORMERS_OFFLINE",
    "HF_DATASETS_OFFLINE",
)
_OBSERVER_NAMES = ("observer", "observer_name_or_path")
_PERFORMER_NAMES = ("performer", "performer_name_or_path")


def _unavailable(reason: str) -> dict[str, object]:
    return {"available": False, "reason": reason}


def _runtime_package_name() -> str | None:
    raw = os.environ.get(RUNTIME_ENV)
    if raw is None or not raw.strip():
        return _DEFAULT_RUNTIME_PACKAGE
    name = raw.strip()
    if _PACKAGE_NAME.fullmatch(name) is None:
        return None
    return name


def _import_named_runtime(package_name: str) -> None:
    """Import a local package name. Callers pass an identifier, not a URL."""
    importlib.import_module(package_name)


def _list_dir(path: Path) -> list[Path]:
    return list(path.iterdir())


def _resolve_role(root: Path, names: tuple[str, ...]) -> tuple[str, Path | None]:
    unreadable = False
    for name in names:
        child = root / name
        try:
            if not child.exists() or not child.is_dir():
                continue
            entries = _list_dir(child)
        except OSError:
            unreadable = True
            continue
        if entries:
            return "ok", child
    if unreadable:
        return "unreadable", None
    return "incomplete", None


def probe_local_availability() -> dict[str, object]:
    """Local facts only. Unset weights skip the filesystem and the import."""
    raw = os.environ.get(WEIGHTS_DIR_ENV)
    if raw is None or not str(raw).strip():
        return _unavailable("weights_dir_unset")
    root = Path(str(raw).strip()).expanduser()
    try:
        if not root.exists() or not root.is_dir():
            return _unavailable("weights_dir_missing")
        _list_dir(root)
    except OSError:
        return _unavailable("weights_unreadable")
    observer_state, observer = _resolve_role(root, _OBSERVER_NAMES)
    performer_state, performer = _resolve_role(root, _PERFORMER_NAMES)
    if observer_state == "unreadable" or performer_state == "unreadable":
        return _unavailable("weights_unreadable")
    if (
        observer_state != "ok"
        or performer_state != "ok"
        or observer is None
        or performer is None
    ):
        return _unavailable("weights_incomplete")
    package_name = _runtime_package_name()
    if package_name is None:
        return _unavailable("runtime_import_error")
    try:
        _import_named_runtime(package_name)
    except ModuleNotFoundError:
        return _unavailable("runtime_missing")
    except ImportError:
        return _unavailable("runtime_import_error")
    except Exception:
        return _unavailable("runtime_import_error")
    return {
        "available": True,
        "reason": "ok",
        "weights_dir": str(root),
        "observer_path": str(observer),
        "performer_path": str(performer),
        "runtime": package_name,
    }


def _manifest_sha256(observer: Path, performer: Path) -> str:
    """SHA-256 of role, relative name, and byte size. File bytes are not read."""
    lines: list[str] = []
    for role, root in (("observer", observer), ("performer", performer)):
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            dirnames.sort()
            folder = Path(dirpath)
            for name in sorted(filenames):
                file_path = folder / name
                try:
                    size = file_path.stat().st_size
                except OSError:
                    continue
                relative = file_path.relative_to(root).as_posix()
                lines.append(f"{role}\t{relative}\t{size}")
    payload = "\n".join(lines).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


@contextmanager
def _offline_loaders() -> Iterator[None]:
    saved = {key: os.environ.get(key) for key in _OFFLINE_ENV}
    try:
        for key in _OFFLINE_ENV:
            os.environ[key] = "1"
        yield
    finally:
        for key, old in saved.items():
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old


def _compute_raw_score(text: str, observer: str, performer: str) -> tuple[float, str]:
    """Local scorer seam. Tests replace this without shipping weights."""
    from app.lane_a import score_with_library

    with _offline_loaders():
        return score_with_library(text, observer, performer)


def _fail_closed(text: str, reason: str) -> dict[str, object]:
    row = run_lane_a_stub(text)
    row["unavailable_reason"] = reason
    row["tip_fuse_applied"] = False
    row["ai_probability"] = None
    row["score_direction"] = None
    return row


def _unscored() -> dict[str, object]:
    return {
        "adapter": "official_binoculars",
        "status": "FAIL/HOLD",
        "result_status": "HOLD",
        "raw_score": None,
        "score_direction": "UNKNOWN",
        "ai_percent": None,
        "ai_probability": None,
        "network": False,
        "weight_io": False,
        "applies_tip_h2_binoculars_whole_fail": False,
        "tip_fuse_applied": False,
    }


def _finite_score(scored: object) -> float | None:
    if not isinstance(scored, tuple) or len(scored) < 1:
        return None
    raw = scored[0]
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    value = float(raw)
    if not math.isfinite(value):
        return None
    return value


def run_lane_a(text: str) -> dict[str, object]:
    """Score paste text from local weights, or fail closed."""
    if not isinstance(text, str):
        raise TypeError("paste text required")
    probe = probe_local_availability()
    if probe.get("available") is not True:
        reason = probe.get("reason")
        if not isinstance(reason, str) or not reason:
            reason = "weights_dir_unset"
        return _fail_closed(text, reason)
    observer_path = probe.get("observer_path")
    performer_path = probe.get("performer_path")
    weights_dir = probe.get("weights_dir")
    runtime = probe.get("runtime")
    if not isinstance(observer_path, str) or not isinstance(performer_path, str):
        return _fail_closed(text, "weights_incomplete")
    try:
        scored = _compute_raw_score(text, observer_path, performer_path)
    except ImportError:
        return _fail_closed(text, "runtime_import_error")
    except Exception:
        return _unscored()
    raw_score = _finite_score(scored)
    if raw_score is None:
        return _unscored()
    provenance: dict[str, object] = {
        "observer_path": observer_path,
        "performer_path": performer_path,
        "weights_dir": weights_dir if isinstance(weights_dir, str) else "",
        "load_mode": "local_files_only",
        "profile_id": PROFILE_ID,
        "runtime": runtime if isinstance(runtime, str) else _DEFAULT_RUNTIME_PACKAGE,
    }
    try:
        provenance["manifest_sha256"] = _manifest_sha256(
            Path(observer_path),
            Path(performer_path),
        )
    except OSError:
        pass
    return {
        "adapter": "official_binoculars",
        "status": "OK",
        "result_status": "OK",
        "raw_score": raw_score,
        "score_direction": "UNKNOWN",
        "provenance": provenance,
        "ai_percent": None,
        "ai_probability": None,
        "network": False,
        "weight_io": True,
        "applies_tip_h2_binoculars_whole_fail": False,
        "tip_fuse_applied": False,
    }
