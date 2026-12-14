"""R-Native Lane A local Fast-DetectGPT adapter.

Probe checks local sampling/scoring role dirs and optional upstream src.
No network, no Hub download, no cache fill. Missing weights fail closed
to the existing stub envelope with requested_adapter set. A raw score is
analytic sampling discrepancy / curvature, not an AI percent, and is not
written into tip fuse.
"""

from __future__ import annotations

import importlib.util
import math
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.r_native.lane_a_stub import run_lane_a_stub
from app.r_native.profile import PROFILE_ID

WEIGHTS_DIR_ENV = "AI_CHECK_R_NATIVE_FDGPT_WEIGHTS_DIR"
SRC_ENV = "AI_CHECK_R_NATIVE_FDGPT_SRC"
MODEL_PAIR_ENV = "AI_CHECK_R_NATIVE_FDGPT_MODEL_PAIR"
RUNTIME_ENV = "AI_CHECK_R_NATIVE_FDGPT_RUNTIME"
ADAPTER_SELECTOR_ENV = "AI_CHECK_R_NATIVE_LANE_A_ADAPTER"

LOCKED_MODEL_PAIR = "falcon-7b/falcon-7b-instruct"
SAMPLING_MODEL = "tiiuae/falcon-7b"
SAMPLING_REV = "ec89142b67d748a1865ea4451372db8313ada0d8"
SCORING_MODEL = "tiiuae/falcon-7b-instruct"
SCORING_REV = "8782b5c5d8c9290412416618f36a133653e85285"
UPSTREAM_SRC_TIP = "971b05202bac2bb504d60c0ac0812fea7a8f7c82"
WEIGHTS_PROVENANCE = "ntfs_hardlink_from_binoculars_same_revision"
METHOD_ID = "fast_detect_gpt_analytic_sampling_discrepancy"
ADAPTER_ID = "official_fastdetectgpt"
REQUESTED_ADAPTER = "official_fastdetectgpt"

_OFFLINE_ENV = (
    "HF_HUB_OFFLINE",
    "TRANSFORMERS_OFFLINE",
    "HF_DATASETS_OFFLINE",
)
_TOKENIZER_NAMES = (
    "tokenizer.json",
    "tokenizer.model",
    "vocab.json",
    "spiece.model",
    "tokenizer_config.json",
)
_WEIGHT_SHARD_NAMES = (
    "model-00001-of-00002.safetensors",
    "model-00002-of-00002.safetensors",
)
_WEIGHT_INDEX_NAME = "model.safetensors.index.json"


def _unavailable(reason: str) -> dict[str, object]:
    return {"available": False, "reason": reason}


def _list_dir(path: Path) -> list[Path]:
    return list(path.iterdir())


def _role_dir_ok(role_dir: Path) -> str:
    """Return empty string when ok, else an unavailable reason suffix."""
    try:
        if not role_dir.exists() or not role_dir.is_dir():
            return "missing_or_empty"
        entries = _list_dir(role_dir)
    except OSError:
        return "unreadable"
    if not entries:
        return "missing_or_empty"
    config = role_dir / "config.json"
    try:
        if not config.is_file():
            return "incomplete"
        has_tokenizer = any((role_dir / name).is_file() for name in _TOKENIZER_NAMES)
        if not has_tokenizer:
            return "incomplete"
        index = role_dir / _WEIGHT_INDEX_NAME
        if not index.is_file():
            return "incomplete"
        for shard in _WEIGHT_SHARD_NAMES:
            if not (role_dir / shard).is_file():
                return "incomplete"
    except OSError:
        return "unreadable"
    return ""


def _resolve_src(root: Path) -> Path | None:
    raw = os.environ.get(SRC_ENV)
    if raw is not None and str(raw).strip():
        return Path(str(raw).strip()).expanduser()
    return root / "src"


def _src_ok(src: Path) -> bool:
    try:
        criterion = src / "scripts" / "fast_detect_gpt.py"
        return src.is_dir() and criterion.is_file()
    except OSError:
        return False


def probe_local_availability() -> dict[str, object]:
    """Local facts only. No model load. No network."""
    raw = os.environ.get(WEIGHTS_DIR_ENV)
    if raw is None or not str(raw).strip():
        return _unavailable("fdgpt_weights_dir_unset")
    root = Path(str(raw).strip()).expanduser()
    try:
        if not root.exists() or not root.is_dir():
            return _unavailable("fdgpt_weights_dir_missing")
        _list_dir(root)
    except OSError:
        return _unavailable("fdgpt_weights_unreadable")

    pair_raw = os.environ.get(MODEL_PAIR_ENV)
    if pair_raw is not None and str(pair_raw).strip():
        if str(pair_raw).strip() != LOCKED_MODEL_PAIR:
            return _unavailable("model_pair_mismatch")

    sampling = root / "sampling"
    scoring = root / "scoring"
    sampling_state = _role_dir_ok(sampling)
    if sampling_state == "unreadable":
        return _unavailable("fdgpt_weights_unreadable")
    if sampling_state:
        return _unavailable("fdgpt_sampling_dir_missing_or_empty")
    scoring_state = _role_dir_ok(scoring)
    if scoring_state == "unreadable":
        return _unavailable("fdgpt_weights_unreadable")
    if scoring_state:
        return _unavailable("fdgpt_scoring_dir_missing_or_empty")

    src = _resolve_src(root)
    if src is None or not _src_ok(src):
        return _unavailable("fdgpt_src_missing")

    runtime_marker = os.environ.get(RUNTIME_ENV)
    runtime = (
        str(runtime_marker).strip()
        if runtime_marker is not None and str(runtime_marker).strip()
        else "local_import"
    )
    return {
        "available": True,
        "reason": "ok",
        "weights_dir": str(root),
        "sampling_path": str(sampling.resolve()),
        "scoring_path": str(scoring.resolve()),
        "upstream_src_path": str(src.resolve()),
        "runtime": runtime,
        "model_pair": LOCKED_MODEL_PAIR,
    }


@contextmanager
def _offline_loaders() -> Iterator[None]:
    saved = {key: os.environ.get(key) for key in _OFFLINE_ENV}
    try:
        for key in _OFFLINE_ENV:
            # set if unset; never unset an existing stricter value
            if saved[key] is None or str(saved[key]).strip() == "":
                os.environ[key] = "1"
            else:
                os.environ[key] = "1"
        yield
    finally:
        for key, old in saved.items():
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old


def _load_local_causal_lm(path: str):
    """Load tokenizer+model from an absolute role dir. local_files_only only."""
    if "local.tiiuae_" in path.replace("\\", "/"):
        raise RuntimeError("fdgpt_runtime_requires_remote")
    from transformers import AutoModelForCausalLM, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(path, local_files_only=True, padding_side="right")
    if tok.pad_token_id is None:
        tok.pad_token_id = tok.eos_token_id
    model = AutoModelForCausalLM.from_pretrained(
        path,
        local_files_only=True,
        torch_dtype="auto",
    )
    model.eval()
    return tok, model


def _import_criterion(src_path: str):
    """Import analytic discrepancy from local upstream src (not vendored)."""
    scripts = Path(src_path) / "scripts"
    module_path = scripts / "fast_detect_gpt.py"
    if not module_path.is_file():
        raise ImportError("fdgpt criterion missing")
    # Avoid executing upstream __main__; load as a named module from file.
    spec = importlib.util.spec_from_file_location(
        "ai_check_fdgpt_fast_detect_gpt",
        module_path,
    )
    if spec is None or spec.loader is None:
        raise ImportError("fdgpt criterion load failed")
    # Ensure scripts dir is importable for sibling model.py if criterion imports it.
    scripts_s = str(scripts)
    added = False
    if scripts_s not in sys.path:
        sys.path.insert(0, scripts_s)
        added = True
    try:
        mod = importlib.util.module_from_spec(spec)
        # Criterion imports torch at module level; may raise ImportError.
        spec.loader.exec_module(mod)
        fn = getattr(mod, "get_sampling_discrepancy_analytic", None)
        if fn is None:
            raise ImportError("get_sampling_discrepancy_analytic missing")
        return fn
    finally:
        if added:
            try:
                sys.path.remove(scripts_s)
            except ValueError:
                pass


def _compute_raw_score(
    text: str,
    sampling_path: str,
    scoring_path: str,
    *,
    upstream_src_path: str,
) -> float:
    """Local scorer seam. Unit tests replace this without shipping Falcon.

    Loads absolute role dirs with local_files_only=True under offline flags.
    Does not use upstream cache-dir local.tiiuae_* naming or HF-ID fallback.
    """
    import torch

    with _offline_loaders():
        criterion_fn = _import_criterion(upstream_src_path)
        scoring_tok, scoring_model = _load_local_causal_lm(scoring_path)
        if sampling_path == scoring_path:
            sampling_tok, sampling_model = scoring_tok, scoring_model
        else:
            sampling_tok, sampling_model = _load_local_causal_lm(sampling_path)
        tokenized = scoring_tok(
            text,
            return_tensors="pt",
            padding=True,
            return_token_type_ids=False,
        )
        labels = tokenized.input_ids[:, 1:]
        with torch.no_grad():
            logits_score = scoring_model(**tokenized).logits[:, :-1]
            if sampling_path == scoring_path:
                logits_ref = logits_score
            else:
                tokenized_s = sampling_tok(
                    text,
                    return_tensors="pt",
                    padding=True,
                    return_token_type_ids=False,
                )
                logits_ref = sampling_model(**tokenized_s).logits[:, :-1]
                # Align lengths if tokenizers diverge (fail closed on mismatch).
                if logits_ref.shape[1] != logits_score.shape[1]:
                    raise RuntimeError("tokenizer_parity_mismatch")
            value = criterion_fn(logits_ref, logits_score, labels)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RuntimeError("non_finite_score")
    out = float(value)
    if not math.isfinite(out):
        raise RuntimeError("non_finite_score")
    return out


def _fail_closed(text: str, reason: str) -> dict[str, object]:
    row = run_lane_a_stub(text)
    row["unavailable_reason"] = reason
    row["requested_adapter"] = REQUESTED_ADAPTER
    row["tip_fuse_applied"] = False
    row["ai_probability"] = None
    row["score_direction"] = None
    return row


def _unscored() -> dict[str, object]:
    return {
        "adapter": ADAPTER_ID,
        "status": "FAIL/HOLD",
        "result_status": "HOLD",
        "raw_score": None,
        "score_direction": "higher-is-more-AI-like",
        "ai_percent": None,
        "ai_probability": None,
        "network": False,
        "weight_io": False,
        "applies_tip_h2_binoculars_whole_fail": False,
        "tip_fuse_applied": False,
        "requested_adapter": REQUESTED_ADAPTER,
    }


def run_lane_a_fdgpt(text: str) -> dict[str, object]:
    """Score paste text with local Fast-DetectGPT, or fail closed."""
    if not isinstance(text, str):
        raise TypeError("paste text required")
    probe = probe_local_availability()
    if probe.get("available") is not True:
        reason = probe.get("reason")
        if not isinstance(reason, str) or not reason:
            reason = "fdgpt_weights_dir_unset"
        return _fail_closed(text, reason)
    sampling_path = probe.get("sampling_path")
    scoring_path = probe.get("scoring_path")
    weights_dir = probe.get("weights_dir")
    upstream_src_path = probe.get("upstream_src_path")
    runtime = probe.get("runtime")
    if (
        not isinstance(sampling_path, str)
        or not isinstance(scoring_path, str)
        or not isinstance(upstream_src_path, str)
    ):
        return _fail_closed(text, "fdgpt_sampling_dir_missing_or_empty")
    # Guard: never accept local.tiiuae_* cache-style paths as the role dirs.
    for path in (sampling_path, scoring_path):
        norm = path.replace("\\", "/")
        if "local.tiiuae_" in norm:
            return _fail_closed(text, "fdgpt_runtime_requires_remote")
    try:
        raw_score = _compute_raw_score(
            text,
            sampling_path,
            scoring_path,
            upstream_src_path=upstream_src_path,
        )
    except ImportError:
        return _fail_closed(text, "fdgpt_runtime_import_error")
    except Exception:
        return _unscored()
    if not isinstance(raw_score, float) or not math.isfinite(raw_score):
        return _unscored()
    offline_env = {key: "1" for key in _OFFLINE_ENV}
    provenance: dict[str, object] = {
        "adapter_id": ADAPTER_ID,
        "method": METHOD_ID,
        "model_pair": LOCKED_MODEL_PAIR,
        "sampling_model": SAMPLING_MODEL,
        "sampling_rev": SAMPLING_REV,
        "scoring_model": SCORING_MODEL,
        "scoring_rev": SCORING_REV,
        "sampling_path": sampling_path,
        "scoring_path": scoring_path,
        "weights_dir": weights_dir if isinstance(weights_dir, str) else "",
        "weights_provenance": WEIGHTS_PROVENANCE,
        "upstream_src_path": upstream_src_path,
        "upstream_src_tip": UPSTREAM_SRC_TIP,
        "runtime": runtime if isinstance(runtime, str) else "local_import",
        "load_mode": "local_files_only",
        "offline_env": offline_env,
        "weight_io": True,
        "network": False,
        "profile_id": PROFILE_ID,
    }
    return {
        "adapter": ADAPTER_ID,
        "status": "OK",
        "result_status": "OK",
        "raw_score": raw_score,
        "score_direction": "higher-is-more-AI-like",
        "provenance": provenance,
        "ai_percent": None,
        "ai_probability": None,
        "network": False,
        "weight_io": True,
        "applies_tip_h2_binoculars_whole_fail": False,
        "tip_fuse_applied": False,
    }
