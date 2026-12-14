"""Lane A: up to two detector sources, shown separately.

The headline percent stays in L0. This module never averages sources into one score.
GPTZero and Copyleaks receive the draft. Binoculars is the official local Python
library and the user's already-downloaded weights. This app does not download them.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.chunking import round_percent
from app.l1_local import L1NotReady, detect_l1, highlight_l1
from app.l2_byok import L2Closed, OPENAI_DEFAULT_BASE, ByokTarget, detect_target, reserve_nvidia_slots
from app.providers import (
    ChatCaller,
    HighlightModelReport,
    ProviderError,
    chat_completions_url,
    paint_exact_substrings,
    structured_highlight_anthropic,
    structured_highlight_chat,
    structured_highlight_google,
)

DEFAULT_MIN_CHARS = 255
MAX_SOURCES = 2
DISAGREE_POINTS = 30
# Copyleaks documents 255–100000 characters for writer-detector check.
# The same gate is applied to every Lane A source. It is not a universal accuracy claim.
THRESHOLD_SCOPE = (
    "Default 255 characters is the minimum documented for the Copyleaks writer-detector check. "
    "It is not a universal accuracy threshold. GPTZero and a local Binoculars endpoint use this same gate."
)
SOURCE_IDS = ("gptzero", "copyleaks", "binoculars", "L1", "openai", "anthropic", "google", "nvidia")
GPTZERO_URL = "https://api.gptzero.me/v2/predict/text"
COPYLEAKS_LOGIN_URL = "https://id.copyleaks.com/v3/account/login/api"
COPYLEAKS_CHECK = "https://api.copyleaks.com/v2/writer-detector/{scan_id}/check"
COPYLEAKS_TOKEN_SECONDS = 48 * 60 * 60
_copyleaks_tokens: dict[tuple[str, str], tuple[float, str]] = {}


class LaneAError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class LaneAInput:
    sources: tuple[str, ...] = ()
    min_chars: int = DEFAULT_MIN_CHARS
    gptzero_api_key: str = ""
    copyleaks_email: str = ""
    copyleaks_api_key: str = ""
    binoculars_observer: str = ""
    binoculars_performer: str = ""
    model_api_key: str = ""
    model_name: str = ""
    model_endpoint: str = ""
    model_base_url: str = ""
    model_override: bool = False


def reset_copyleaks_tokens() -> None:
    _copyleaks_tokens.clear()


def clamp_min_chars(value: int) -> int:
    return max(20, min(5000, value))


def normalize_sources(sources: list[str]) -> tuple[str, ...]:
    cleaned: list[str] = []
    for item in sources:
        if item not in SOURCE_IDS or item in cleaned:
            continue
        cleaned.append(item)
    if len(cleaned) > MAX_SOURCES:
        raise LaneAError("LANE_A_TOO_MANY")
    return tuple(cleaned)


def _excerpt(text: str, start: int, length: int) -> str:
    if start < 0 or length <= 0 or start >= len(text):
        return ""
    return " ".join(text[start : start + length].split())[:180]


def _finding(excerpt: str, suspicious: bool, reason_code: str) -> dict[str, object]:
    return {
        "excerpt": excerpt[:180],
        "suspicious": suspicious,
        "reason_code": reason_code,
    }


def _empty_source(provider: str, status: str, code: str = "") -> dict[str, object]:
    return {
        "provider": provider,
        "status": status,
        "code": code,
        "ai_probability": None,
        "label": "unknown",
        "paragraphs": [],
        "percent_note": None,
    }


def _pack(
    status: str,
    sources: list[dict[str, object]],
    min_chars: int,
) -> dict[str, object]:
    return {
        "status": status,
        "min_chars": min_chars,
        "threshold_scope": THRESHOLD_SCOPE,
        "sources": sources,
        "fused_percent": None,
    }


def _percent_gap(sources: list[dict[str, object]]) -> bool:
    notes = [
        item["percent_note"]
        for item in sources
        if item.get("status") == "ok" and isinstance(item.get("percent_note"), (int, float)) and not isinstance(item.get("percent_note"), bool)
    ]
    return len(notes) >= 2 and abs(float(notes[0]) - float(notes[1])) >= DISAGREE_POINTS


def _majority_gap(sources: list[dict[str, object]]) -> bool:
    flags: list[bool] = []
    for item in sources:
        if item.get("status") != "ok":
            continue
        paragraphs = item.get("paragraphs")
        if not isinstance(paragraphs, list) or not paragraphs:
            continue
        suspicious = sum(1 for paragraph in paragraphs if isinstance(paragraph, dict) and paragraph.get("suspicious") is True)
        flags.append(suspicious * 2 >= len(paragraphs) and suspicious > 0)
    return len(flags) >= 2 and flags[0] is not flags[1]


def _lane_status(sources: list[dict[str, object]]) -> str:
    if _percent_gap(sources) or _majority_gap(sources):
        return "uncertain"
    if sources and all(item.get("status") != "ok" for item in sources):
        return "error"
    return "ok"


def _probability(document: dict[str, object]) -> float | None:
    probs = document.get("class_probabilities")
    if isinstance(probs, dict) and isinstance(probs.get("ai"), (int, float)) and not isinstance(probs.get("ai"), bool):
        value = float(probs["ai"])
        if 0.0 <= value <= 1.0:
            return value
    return None


def _gptzero_label(document: dict[str, object]) -> str:
    label = str(document.get("predicted_class") or document.get("document_classification") or "").lower()
    if label in {"ai", "ai_only"}:
        return "ai"
    if label in {"human", "human_only"}:
        return "human"
    if label in {"mixed"}:
        return "mixed"
    return "unknown"


def _gptzero_percent(document: dict[str, object]) -> float | None:
    probs = document.get("class_probabilities")
    if isinstance(probs, dict) and isinstance(probs.get("ai"), (int, float)) and not isinstance(probs.get("ai"), bool):
        return round_percent(100 * float(probs["ai"]))
    raw = document.get("completely_generated_prob")
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return round_percent(100 * float(raw))
    return None


def _gptzero_rows(document: dict[str, object]) -> list[tuple[str, bool, str]]:
    """Paragraph rows already produced at the tip: disclosure excerpt, suspicious, flagged sentence.

    The flagged sentence is the official marked text. The disclosure excerpt may fall back to
    another sentence in the block; that fallback is not a paint target.
    """
    sentences = document.get("sentences")
    blocks = document.get("paragraphs")
    sentence_rows = sentences if isinstance(sentences, list) else []
    flags: list[bool] = []
    texts: list[str] = []
    for sentence in sentence_rows:
        if not isinstance(sentence, dict):
            flags.append(False)
            texts.append("")
            continue
        prob = sentence.get("generated_prob")
        high = isinstance(prob, (int, float)) and not isinstance(prob, bool) and float(prob) >= 0.5
        flags.append(sentence.get("highlight_sentence_for_ai") is True or high)
        raw = sentence.get("sentence")
        texts.append(raw if isinstance(raw, str) else "")
    if not isinstance(blocks, list) or not sentence_rows:
        return []
    rows: list[tuple[str, bool, str]] = []
    for block in blocks:
        if not isinstance(block, dict):
            continue
        start = block.get("start_sentence_index")
        count = block.get("num_sentences")
        if not isinstance(start, int) or not isinstance(count, int) or count <= 0:
            continue
        chosen = texts[start : start + count]
        marked = flags[start : start + count]
        suspicious = any(marked)
        flagged = next((text for text, flag in zip(chosen, marked) if flag and text), "")
        excerpt = flagged or next((text for text in chosen if text), "")
        rows.append((excerpt, suspicious, flagged))
    return rows


def _gptzero_paragraphs(essay: str, document: dict[str, object]) -> list[dict[str, object]]:
    rows = _gptzero_rows(document)
    if rows:
        return [
            _finding(excerpt, suspicious, "highlighted" if suspicious else "class_human")
            for excerpt, suspicious, _flagged in rows[:12]
        ]
    label = str(document.get("predicted_class") or document.get("document_classification") or "").lower()
    suspicious = label in {"ai", "mixed", "ai_only"}
    excerpt = " ".join(essay.split())[:180]
    return [_finding(excerpt, suspicious, "class_ai" if suspicious else "class_human")]


def _gptzero_official_findings(essay: str, document: dict[str, object]) -> list[dict[str, object]]:
    """Locate official marked sentences on `essay`. No character offsets and no extra sentences."""
    rows = _gptzero_rows(document)
    if not rows:
        label = str(document.get("predicted_class") or document.get("document_classification") or "").lower()
        suspicious = label in {"ai", "mixed", "ai_only"}
        return [
            {
                "suspicious": suspicious,
                "reason_code": "class_ai" if suspicious else "class_human",
                "document_level": True,
                "excerpt": " ".join(essay.split())[:180],
            }
        ]
    findings: list[dict[str, object]] = []
    seen: set[str] = set()
    for _excerpt, suspicious, flagged in rows[:12]:
        if not suspicious:
            continue
        text = flagged
        if text and text not in essay:
            stored = text[:180]
            if stored and stored in essay and stored != text:
                text = stored
        if text and text in seen:
            continue
        if text:
            seen.add(text)
        findings.append(
            {
                "text": text,
                "suspicious": True,
                "reason_code": "highlighted",
            }
        )
    return findings


def _call_gptzero(essay: str, api_key: str, caller: ChatCaller) -> dict[str, object]:
    if not api_key.strip():
        return _empty_source("gptzero", "fail_closed", "GPTZERO_KEY_MISSING")
    data = caller.post_json(
        GPTZERO_URL,
        {"x-api-key": api_key.strip(), "Accept": "application/json", "Content-Type": "application/json"},
        {"document": essay},
        45.0,
    )
    documents = data.get("documents")
    if not isinstance(documents, list) or not documents or not isinstance(documents[0], dict):
        raise ProviderError("PROVIDER_BAD_JSON")
    document = documents[0]
    return {
        "provider": "gptzero",
        "status": "ok",
        "code": "",
        "ai_probability": _probability(document),
        "label": _gptzero_label(document),
        "paragraphs": _gptzero_paragraphs(essay, document),
        "percent_note": _gptzero_percent(document),
        "official_findings": _gptzero_official_findings(essay, document),
    }


def _copyleaks_probability(data: dict[str, object]) -> float | None:
    summary = data.get("summary")
    if not isinstance(summary, dict):
        return None
    ai = summary.get("ai")
    human = summary.get("human")
    if not isinstance(ai, int) or not isinstance(human, int) or ai + human <= 0:
        return None
    return ai / (ai + human)


def _copyleaks_label(data: dict[str, object]) -> str:
    results = data.get("results")
    if not isinstance(results, list):
        return "unknown"
    classes = [item.get("classification") for item in results if isinstance(item, dict)]
    if not classes:
        return "unknown"
    if all(item == 2 for item in classes):
        return "ai"
    if all(item == 1 for item in classes):
        return "human"
    if 1 in classes and 2 in classes:
        return "mixed"
    return "unknown"


def _copyleaks_percent(data: dict[str, object]) -> float | None:
    summary = data.get("summary")
    if not isinstance(summary, dict):
        return None
    ai = summary.get("ai")
    human = summary.get("human")
    if not isinstance(ai, int) or not isinstance(human, int) or ai + human <= 0:
        return None
    return round_percent(100 * ai / (ai + human))


def _copyleaks_span_rows(essay: str, data: dict[str, object]) -> list[tuple[int, int, str]]:
    """Official classification==2 char intervals the tip already turns into excerpts."""
    rows: list[tuple[int, int, str]] = []
    results = data.get("results")
    if not isinstance(results, list):
        return rows
    for result in results:
        if not isinstance(result, dict) or result.get("classification") != 2:
            continue
        matches = result.get("matches")
        if not isinstance(matches, list):
            continue
        for match in matches:
            if not isinstance(match, dict):
                continue
            text_map = match.get("text")
            chars = text_map.get("chars") if isinstance(text_map, dict) else None
            if not isinstance(chars, dict):
                continue
            starts = chars.get("starts")
            lengths = chars.get("lengths")
            if not isinstance(starts, list) or not isinstance(lengths, list):
                continue
            for start, length in zip(starts, lengths):
                if not isinstance(start, int) or not isinstance(length, int):
                    continue
                excerpt = _excerpt(essay, start, length)
                if excerpt:
                    rows.append((start, length, excerpt))
    return rows


def _copyleaks_paragraphs(essay: str, data: dict[str, object]) -> list[dict[str, object]]:
    rows = _copyleaks_span_rows(essay, data)
    if rows:
        return [_finding(excerpt, True, "span") for _start, _length, excerpt in rows[:12]]
    excerpt = " ".join(essay.split())[:180]
    return [_finding(excerpt, False, "class_human")]


def _copyleaks_official_findings(essay: str, data: dict[str, object]) -> list[dict[str, object]]:
    """Certified raw slices of official offsets. Collapsed excerpts are not searched."""
    rows = _copyleaks_span_rows(essay, data)
    if not rows:
        return [
            {
                "suspicious": False,
                "reason_code": "class_human",
                "document_level": True,
                "excerpt": " ".join(essay.split())[:180],
            }
        ]
    findings: list[dict[str, object]] = []
    seen: set[tuple[object, object, str]] = set()
    for start, length, _excerpt in rows[:12]:
        end = start + length
        in_range = (
            not isinstance(start, bool)
            and not isinstance(length, bool)
            and start >= 0
            and length > 0
            and end <= len(essay)
        )
        text = essay[start:end] if in_range else ""
        key = (start, end, text)
        if key in seen:
            continue
        seen.add(key)
        findings.append(
            {
                "text": text,
                "start": start,
                "end": end,
                "suspicious": True,
                "reason_code": "span",
            }
        )
    return findings


def _copyleaks_token(email: str, api_key: str, caller: ChatCaller) -> str:
    now = time.time()
    cached = _copyleaks_tokens.get((email, api_key))
    if cached and cached[0] > now:
        return cached[1]
    login = caller.post_json(
        COPYLEAKS_LOGIN_URL,
        {"Content-Type": "application/json"},
        {"email": email, "key": api_key},
        45.0,
    )
    token = login.get("access_token")
    if not isinstance(token, str) or not token.strip():
        raise ProviderError("PROVIDER_BAD_JSON")
    _copyleaks_tokens[(email, api_key)] = (now + COPYLEAKS_TOKEN_SECONDS, token.strip())
    return token.strip()


def _call_copyleaks(essay: str, email: str, api_key: str, caller: ChatCaller) -> dict[str, object]:
    if not email.strip() or "@" not in email or not api_key.strip():
        return _empty_source("copyleaks", "fail_closed", "COPYLEAKS_KEY_MISSING")
    token = _copyleaks_token(email.strip(), api_key.strip(), caller)
    scan_id = uuid.uuid4().hex
    data = caller.post_json(
        COPYLEAKS_CHECK.format(scan_id=scan_id),
        {"Authorization": f"Bearer {token.strip()}", "Content-Type": "application/json"},
        {"text": essay, "explain": True, "sandbox": False},
        45.0,
    )
    return {
        "provider": "copyleaks",
        "status": "ok",
        "code": "",
        "ai_probability": _copyleaks_probability(data),
        "label": _copyleaks_label(data),
        "paragraphs": _copyleaks_paragraphs(essay, data),
        "percent_note": _copyleaks_percent(data),
        "official_findings": _copyleaks_official_findings(essay, data),
    }


def _local_model_dir(path: str) -> bool:
    if not path.strip():
        return False
    folder = Path(path.strip()).expanduser()
    try:
        return folder.is_dir() and any(folder.iterdir())
    except OSError:
        return False


def score_with_library(essay: str, observer: str, performer: str) -> tuple[float, str]:
    """Official ahans30 Binoculars. Paths must already be on disk; this does not download weights."""
    from binoculars import Binoculars

    tool = Binoculars(
        observer_name_or_path=str(Path(observer.strip()).expanduser()),
        performer_name_or_path=str(Path(performer.strip()).expanduser()),
    )
    raw = tool.compute_score(essay)
    score = float(raw[0] if isinstance(raw, list) else raw)
    label = tool.predict(essay)
    if isinstance(label, list):
        label = label[0]
    return score, str(label)


def no_paint_highlight(source_id: str) -> dict[str, object]:
    """§3.2 no_paint block. Spans stay empty; this helper does not invent reasons."""
    return {
        "source_id": source_id,
        "paint_policy": "no_paint",
        "evidence_status": "no_paint",
        "spans": [],
        "reasons": [],
        "message_zh": "",
    }


def _call_binoculars(essay: str, observer: str, performer: str) -> dict[str, object]:
    """Document-level 180-char excerpt only. No spans and no binoculars→percent (009 CX4 / A17-09)."""
    if not _local_model_dir(observer) or not _local_model_dir(performer):
        row = _empty_source("binoculars", "fail_closed", "BINOCULARS_WEIGHTS_MISSING")
    else:
        try:
            scored = score_with_library(essay, observer, performer)
        except ImportError:
            row = _empty_source("binoculars", "fail_closed", "BINOCULARS_LIBRARY_MISSING")
        except Exception:
            row = _empty_source("binoculars", "error", "BINOCULARS_FAILED")
        else:
            label = scored[1]  # scored[0] is not a percent and is not stored (009 CX4)
            suspicious = "AI-generated" in label
            excerpt = " ".join(essay.split())[:180]
            row = {
                "provider": "binoculars",
                "status": "ok",
                "code": "",
                "ai_probability": None,
                "label": "ai" if suspicious else "human",
                "paragraphs": [_finding(excerpt, suspicious, "class_ai" if suspicious else "class_human")],
                "percent_note": None,
            }
    row["highlight"] = no_paint_highlight("binoculars")
    return row


def _closed_highlight(provider: str, reason: str) -> dict[str, object]:
    return {
        "source_id": provider,
        "paint_policy": "exact_substring",
        "evidence_status": "fail_closed",
        "spans": [],
        "reasons": [reason],
        "message_zh": "證據不足",
    }


def _closed_connected(provider: str, code: str) -> dict[str, object]:
    row = _empty_source(provider, "fail_closed", code)
    row["highlight"] = _closed_highlight(provider, code or "non_substring")
    return row


def _fetch_highlight_report(
    essay: str,
    provider: str,
    spec: LaneAInput,
    caller: ChatCaller,
) -> HighlightModelReport:
    """Same hosts as the document detect call. L1 uses the loopback-only gate."""
    if provider == "L1":
        return highlight_l1(
            essay,
            endpoint=spec.model_endpoint,
            model_name=spec.model_name,
            api_key=spec.model_api_key,
            caller=caller,
        )
    if not spec.model_api_key.strip() or not spec.model_name.strip():
        raise ProviderError("MODEL_KEY_MISSING")
    key = spec.model_api_key.strip()
    model = spec.model_name.strip()
    if provider == "openai":
        base = spec.model_base_url.strip() if spec.model_override else OPENAI_DEFAULT_BASE
        return structured_highlight_chat(
            url=chat_completions_url(base),
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            model=model,
            replay_text=essay,
            caller=caller,
        )
    if provider == "anthropic":
        return structured_highlight_anthropic(essay, api_key=key, model=model, caller=caller)
    if provider == "google":
        return structured_highlight_google(essay, api_key=key, model=model, caller=caller)
    if provider == "nvidia":
        reserve_nvidia_slots(1)
        return structured_highlight_chat(
            url=chat_completions_url(""),
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            model=model,
            replay_text=essay,
            caller=caller,
            extra={"temperature": 0, "stream": False},
        )
    raise ProviderError("PROVIDER_BAD_JSON")


def _highlight_for_connected(
    essay: str,
    provider: str,
    spec: LaneAInput,
    caller: ChatCaller,
) -> dict[str, object]:
    """Citation gate only. A failure here does not change the document score."""
    try:
        report = _fetch_highlight_report(essay, provider, spec, caller)
    except (L1NotReady, L2Closed, ProviderError) as exc:
        return _closed_highlight(provider, exc.code)
    return paint_exact_substrings(essay, provider, report.excerpts)


def _call_connected_model(essay: str, provider: str, spec: LaneAInput, caller: ChatCaller) -> dict[str, object]:
    try:
        if provider == "L1":
            probability, label = detect_l1(
                essay,
                endpoint=spec.model_endpoint,
                model_name=spec.model_name,
                api_key=spec.model_api_key,
                caller=caller,
            )
        else:
            if not spec.model_api_key.strip() or not spec.model_name.strip():
                return _closed_connected(provider, "MODEL_KEY_MISSING")
            base = ""
            if provider == "openai":
                base = spec.model_base_url.strip() if spec.model_override else OPENAI_DEFAULT_BASE
            probability, label = detect_target(
                essay,
                ByokTarget(provider, spec.model_api_key.strip(), base, spec.model_name.strip()),
                caller,
            )
    except L1NotReady as exc:
        return _closed_connected(provider, exc.code)
    except L2Closed as exc:
        return _closed_connected(provider, exc.code)
    percent_note = round_percent(probability * 100) if probability is not None else None
    return {
        "provider": provider,
        "status": "ok",
        "code": "",
        "ai_probability": probability,
        "label": label,
        "paragraphs": [],
        "percent_note": percent_note,
        "highlight": _highlight_for_connected(essay, provider, spec, caller),
    }


def _one(essay: str, provider: str, spec: LaneAInput, caller: ChatCaller) -> dict[str, object]:
    try:
        if provider == "gptzero":
            return _call_gptzero(essay, spec.gptzero_api_key, caller)
        if provider == "copyleaks":
            return _call_copyleaks(essay, spec.copyleaks_email, spec.copyleaks_api_key, caller)
        if provider in {"L1", "openai", "anthropic", "google", "nvidia"}:
            return _call_connected_model(essay, provider, spec, caller)
        return _call_binoculars(essay, spec.binoculars_observer, spec.binoculars_performer)
    except ProviderError as exc:
        return _empty_source(provider, "error", exc.code)


def run_lane_a(essay: str, spec: LaneAInput, caller: ChatCaller) -> dict[str, object]:
    min_chars = clamp_min_chars(spec.min_chars)
    if not spec.sources:
        return _pack("off", [], min_chars)
    if len(essay.strip()) < min_chars:
        skipped = [_empty_source(provider, "skipped_short", "LANE_A_SHORT") for provider in spec.sources]
        return _pack("insufficient_evidence", skipped, min_chars)
    sources = [_one(essay, provider, spec, caller) for provider in spec.sources]
    return _pack(_lane_status(sources), sources, min_chars)
