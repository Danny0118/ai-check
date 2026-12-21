"""Self-hosted ai-check HTTP app. Default path never calls a paid API."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.check_v2.band_map import map_check_signal_percent
from app.chunking import token_count
from app.check_v2.schemas import CHECK_OUTPUT_LABELS
from app.check_v2.wire import run_check
from app.copy import (
    DISCLAIMER_VERSION,
    ESSAY_EMPTY_EN,
    ESSAY_EMPTY_ZH,
    ESSAY_FAIL_EN,
    ESSAY_FAIL_ZH,
    ESSAY_LARGE_EN,
    ESSAY_LARGE_ZH,
    ESSAY_LEGACY_DOC_EN,
    ESSAY_LEGACY_DOC_ZH,
    ESSAY_LEGACY_PPT_EN,
    ESSAY_LEGACY_PPT_ZH,
    ESSAY_TYPE_EN,
    ESSAY_TYPE_ZH,
    GATE_EN,
    GATE_ZH,
    L0_METHOD_ID,
    PDF_FAIL_EN,
    PDF_FAIL_ZH,
    REFUSAL_EN,
    REFUSAL_ZH,
)
from app.extract import ExtractError, extract_essay_file
from app.h_n_livedonly_mixprec import (
    livedonly_flag_enabled,
    mixprec_flag_enabled,
    resolve_sepflags_headline,
)
from app.h_n_nocuemid import (
    PLACED_HEADLINE,
    is_ratable_emission,
    nocuemid_flag_enabled,
    should_place_nocuemid,
)
from app.short_text_caution import (
    short_text_caution_fields,
    short_text_caution_flag_enabled,
)
from app.i18n import LANG_IDS, catalog, normalize_lang
from app.decision import decide
from app.evasion import is_evasion_request
from app.fuse import (
    FuseComponent,
    classify_selected_failures,
    usable_percent,
)
from app.r_native import guarded_compute_headline, is_r_native_enabled
from app.r_native.paste_text import run_paste_text
from app.l1_local import L1_URL_PLACEHOLDER, L1NotReady, is_loopback
from app.lane_a import LaneAError, LaneAInput, normalize_sources, run_lane_a
from app.lane_b import lane_b_off, lane_b_requested, run_lane_b
from app.l2_byok import (
    KeyModelSpec,
    L2Closed,
    OpenAISpec,
    ProviderSpec,
)
from app.ladder import LadderInput, run_ladder
from app.normalize import normalize_essay
from app.pages import render_about, render_index
from app.providers import (
    ChatCaller,
    HttpxCaller,
    ProviderError,
    reset_scoring_context,
    set_scoring_context,
    take_provider_tips,
    take_advice,
    take_check,
)
from app.quota_v2 import resolve_context
from app.ratability_floor import h_n_gate_enabled, meets_published_ratability_floor
from app.redact import install_log_filter, push_secrets, reset_secrets, scrub_obj
from app.rubric import extract_upload, requirements_ok
from app.tips import build_tips
from app.verify_v2 import UserSource, build_archive, run_verify
from app.verify_v2.schemas import normalize_kind

LOGGER = logging.getLogger("ai-check")
STATIC_DIR = Path(__file__).resolve().parent / "static"
NO_STORE = {"Cache-Control": "no-store"}
QUOTA_STATE_HEADER = "X-AI-Check-Quota-State"


def _numeric_or_none(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _external_probability(raw: dict[str, object]) -> float | None:
    """Prefer ai_probability (0–1). percent_note is 0–100 and must not be fed raw into lane_a/assist."""
    probability = _numeric_or_none(raw.get("ai_probability"))
    if probability is not None:
        return probability
    note = _numeric_or_none(raw.get("percent_note"))
    if note is None:
        return None
    return note / 100.0


def _component_snapshot(item: FuseComponent) -> dict[str, object]:
    return {
        "id": item.id,
        "role": item.role,
        "percent": usable_percent(item),
        "status": item.status,
        "selected": item.selected,
    }


def _lane_a_components(lane_a_result: dict[str, object]) -> list[FuseComponent]:
    sources = lane_a_result.get("sources")
    if not isinstance(sources, list):
        return []
    components: list[FuseComponent] = []
    for raw in sources:
        if not isinstance(raw, dict):
            continue
        provider = str(raw.get("provider") or "lane_a")
        components.append(
            FuseComponent(
                id=provider,
                role="lane_a",
                percent=_external_probability(raw),
                status=str(raw.get("status") or "ok"),
                selected=True,
            )
        )
    return components


def _assist_component(assist_reading: dict[str, object] | None, *, lane_b_on: bool) -> FuseComponent | None:
    if not lane_b_on:
        return None
    if isinstance(assist_reading, dict):
        return FuseComponent(
            id="assist",
            role="assist",
            percent=_external_probability(assist_reading),
            status=str(assist_reading.get("status") or "ok"),
            selected=True,
        )
    # Selected Lane B without a numeric assist reading → whole FAIL (ES7-IR-01).
    return FuseComponent(id="assist", role="assist", percent=None, status="error", selected=True)


def _check_v2_component(check_v2_report: dict[str, object] | None) -> FuseComponent | None:
    """Usable Check v2 report → `check_v2` external (ENGSPEC-015 §4.3).

    Check is always selected on the score path, so a missing or malformed report is an H2 whole FAIL.
    Any report without sufficient coverage (including `insufficient_signals`) stays out of E and is not a FAIL.
    """
    failed = FuseComponent(id="check_v2", role="check_v2", percent=None, status="error", selected=True)
    if not isinstance(check_v2_report, dict):
        return failed
    label = check_v2_report.get("check_overall_label")
    if not isinstance(label, str) or label not in CHECK_OUTPUT_LABELS:
        return failed
    coverage = check_v2_report.get("coverage")
    sufficient = isinstance(coverage, dict) and coverage.get("sufficient") is True
    signal_percent = map_check_signal_percent(label)
    if not sufficient or signal_percent is None:
        return None
    return FuseComponent(id="check_v2", role="check_v2", percent=float(signal_percent), status="ok", selected=True)


def build_headline_fields(
    l0_percent: float,
    lane_a_result: dict[str, object],
    assist_reading: dict[str, object] | None,
    *,
    lane_b_on: bool,
    check_v2_report: dict[str, object] | None,
) -> dict[str, object]:
    """Assemble headline_* / conflict / fail shape after lanes run (H1–H4, ES7-IR-01/02, ENGSPEC-015 §4.3)."""
    l0 = FuseComponent(id="l0", role="l0", percent=float(l0_percent), status="ok", selected=True)
    components: list[FuseComponent] = [l0, *_lane_a_components(lane_a_result)]
    assist = _assist_component(assist_reading, lane_b_on=lane_b_on)
    if assist is not None:
        components.append(assist)
    check_signal = _check_v2_component(check_v2_report)
    if check_signal is not None:
        components.append(check_signal)

    snapshots = [_component_snapshot(item) for item in components]
    failures = classify_selected_failures(components)
    if failures:
        return {
            "headline_mode": "fail",
            "headline_percent": None,
            "fuse_rule_id": None,
            "weights": {},
            "conflict": {"severe": False, "gap_pp": 0.0, "components": []},
            "headline_percent_weighted": None,
            "detection_status": "fail",
            "failures": failures,
            "headline_components": snapshots,
        }

    externals = [item for item in components if item.role != "l0"]
    fused = guarded_compute_headline(l0, externals)
    return {
        **fused,
        "detection_status": "ok",
        "failures": [],
        "headline_components": snapshots,
    }


# ENGSPEC-017 §6.1. Official / L0 / exact-substring painters stay as earlier WIs left them.
# WI-05 only refuses paint from Lane B, Check stubs F/W/C, Binoculars, and headline_mode=fail.
# These helpers do not call compute_headline and are not FuseComponents.
HIGHLIGHTS_SCHEMA = "ai-check-highlights-v0"
L0_SPAN_MIN_TOKENS = 40  # OQ-017-02
L0_SPAN_MIN_INTENSITY = 0.75  # OQ-017-03
_OFFICIAL_PAINT_CODES = frozenset({"highlighted", "span"})
_HEADLINE_FIELD_KEYS = (
    "headline_mode",
    "headline_percent",
    "fuse_rule_id",
    "weights",
    "conflict",
    "headline_percent_weighted",
    "detection_status",
    "failures",
    "headline_components",
)


def empty_highlights(replay_text: str, *, replay_origin: str = "paste") -> dict[str, object]:
    """Additive score block. `replay_text` must already be the post-normalize_essay scored string."""
    if replay_origin not in {"paste", "extract"}:
        raise ValueError("replay_origin must be paste or extract")
    return {
        "schema": HIGHLIGHTS_SCHEMA,
        "replay_text": replay_text,
        "replay_origin": replay_origin,
        "layout_may_differ": replay_origin == "extract",
        "sources": [],
    }


def attach_highlights(
    headline: dict[str, object],
    highlights: dict[str, object] | None,
) -> dict[str, object]:
    """Copy headline fields, then attach highlights. Does not recompute H1–H4."""
    payload = {key: headline[key] for key in _HEADLINE_FIELD_KEYS if key in headline}
    for key, value in headline.items():
        if key != "highlights":
            payload[key] = value
    if highlights is not None:
        payload["highlights"] = highlights
    return payload


def certify_span(replay_text: str, start: object, end: object, text: object) -> bool:
    """True only when `replay_text[start:end] == text` and the slice is non-empty."""
    if isinstance(start, bool) or isinstance(end, bool):
        return False
    if not isinstance(start, int) or not isinstance(end, int) or not isinstance(text, str):
        return False
    if start < 0 or end <= start or end > len(replay_text):
        return False
    return replay_text[start:end] == text


def exact_occurrences(replay_text: str, excerpt: str) -> list[tuple[int, int]]:
    """Every non-overlapping exact occurrence. Each span length is `len(excerpt)`; nothing is expanded."""
    if not isinstance(excerpt, str) or excerpt == "":
        return []
    spans: list[tuple[int, int]] = []
    cursor = 0
    while cursor <= len(replay_text):
        found = replay_text.find(excerpt, cursor)
        if found < 0:
            break
        end = found + len(excerpt)
        spans.append((found, end))
        cursor = end
    return spans


def _paint_span(text: str, start: int, end: int, reason: str, reason_code: str) -> dict[str, object]:
    return {"text": text, "start": start, "end": end, "reason": reason, "reason_code": reason_code}


def _highlight_source(
    source_id: str,
    paint_policy: str,
    *,
    status: str,
    spans: list[dict[str, object]],
    reasons: list[str],
    message_zh: str,
) -> dict[str, object]:
    return {
        "source_id": source_id,
        "paint_policy": paint_policy,
        "evidence_status": status,
        "spans": spans,
        "reasons": reasons,
        "message_zh": message_zh,
    }


def official_highlight_source(
    replay_text: str,
    source_id: str,
    findings: list[object],
) -> dict[str, object]:
    """Official GPTZero/Copyleaks contract (§3.3). Unlocatable findings are not painted.

    A supplied start/end is kept only when it certifies `text`. It is not repaired by search.
    `class_ai` / `class_human` and `document_level` are document fallbacks: no paint.
    Excerpt-only `highlighted` / `span` rows paint every exact occurrence of that excerpt.
    """
    spans: list[dict[str, object]] = []
    reasons: list[str] = []
    for item in findings:
        if not isinstance(item, dict) or item.get("suspicious") is not True:
            continue
        code = item.get("reason_code")
        if item.get("document_level") is True or code not in _OFFICIAL_PAINT_CODES:
            reasons.append("unlocatable")
            continue
        raw_text = item.get("text", item.get("excerpt"))
        reason = item.get("reason") if isinstance(item.get("reason"), str) else ""
        if not isinstance(raw_text, str) or raw_text == "":
            reasons.append("unlocatable")
            continue
        start = item.get("start")
        end = item.get("end")
        if start is not None or end is not None:
            if isinstance(code, str) and certify_span(replay_text, start, end, raw_text):
                spans.append(_paint_span(raw_text, start, end, reason, code))
            else:
                reasons.append("unlocatable")
            continue
        found = exact_occurrences(replay_text, raw_text)
        if not found or not isinstance(code, str):
            reasons.append("unlocatable")
            continue
        for found_start, found_end in found:
            if certify_span(replay_text, found_start, found_end, raw_text):
                spans.append(_paint_span(raw_text, found_start, found_end, reason, code))
    if spans:
        return _highlight_source(
            source_id,
            "official_spans",
            status="ok",
            spans=spans,
            reasons=reasons,
            message_zh="",
        )
    return _highlight_source(
        source_id,
        "official_spans",
        status="insufficient",
        spans=[],
        reasons=reasons or ["unlocatable"],
        message_zh="證據不足",
    )


_OFFICIAL_HIGHLIGHT_IDS = frozenset({"gptzero", "copyleaks"})
_OFFICIAL_REASON_KEYS = {"highlighted": "reason_highlighted", "span": "reason_span"}


def highlights_for_lane_a(
    replay_text: str,
    lane_a_result: dict[str, object],
    *,
    replay_origin: str = "paste",
    ui_lang: str | None = None,
) -> dict[str, object]:
    """Official locate-and-paint only. `replay_text` is the post-normalize_essay scored string.

    Other providers are omitted. Document score fields on `lane_a_result` are not read for math.
    """
    block = empty_highlights(replay_text, replay_origin=replay_origin)
    sources = lane_a_result.get("sources")
    if not isinstance(sources, list):
        return block
    pack = catalog(ui_lang)
    built: list[dict[str, object]] = []
    for item in sources:
        if not isinstance(item, dict):
            continue
        provider = item.get("provider")
        # Binoculars is document-level only (A17-09). Paragraphs and official_findings are not spans.
        if provider == "binoculars" or provider not in _OFFICIAL_HIGHLIGHT_IDS:
            continue
        raw_findings = item.get("official_findings")
        findings: list[object] = []
        if isinstance(raw_findings, list):
            for finding in raw_findings:
                if not isinstance(finding, dict):
                    findings.append(finding)
                    continue
                copied = dict(finding)
                code = copied.get("reason_code")
                key = _OFFICIAL_REASON_KEYS.get(code) if isinstance(code, str) else None
                if key and not isinstance(copied.get("reason"), str):
                    copied["reason"] = pack[key]
                findings.append(copied)
        built.append(official_highlight_source(replay_text, str(provider), findings))
    block["sources"] = built
    return block


_NONPAINT_SOURCE_IDS = frozenset({"binoculars", "lane_b", "assist", "check_v2", "F", "W", "C"})
_STUB_REASON = "stub:not_implemented"
_NONPAINT_REASON_CODES = frozenset({"stub", "lane_b", "assist", "advice", "homework", _STUB_REASON})


def _collected_strings(value: object, *, depth: int = 0) -> set[str]:
    if depth > 6:
        return set()
    if isinstance(value, str):
        text = value.strip()
        return {text} if text else set()
    if isinstance(value, dict):
        found: set[str] = set()
        for item in value.values():
            found |= _collected_strings(item, depth=depth + 1)
        return found
    if isinstance(value, list):
        found = set()
        for item in value:
            found |= _collected_strings(item, depth=depth + 1)
        return found
    return set()


def _nonpaint_banned_reasons(
    lane_b_notes: object,
    advice_texts: object,
    check_report: object,
) -> set[str]:
    """Lane B notes, homework advice, and F/W/C stub reasons are not why-AI paint copy."""
    banned = _collected_strings(lane_b_notes) | _collected_strings(advice_texts)
    banned.add(_STUB_REASON)
    if isinstance(check_report, dict):
        votes = check_report.get("votes")
        if isinstance(votes, list):
            for vote in votes:
                if not isinstance(vote, dict):
                    continue
                if vote.get("id") in {"F", "W", "C"} or vote.get("status") == "stub":
                    banned |= _collected_strings(vote.get("reasons"))
    return banned


def _reason_allowed(reason: object, banned: set[str]) -> bool:
    if not isinstance(reason, str):
        return False
    text = reason.strip()
    return bool(text) and text not in banned and _STUB_REASON not in text


def _span_is_nonpaint(span: object, banned: set[str]) -> bool:
    if not isinstance(span, dict):
        return True
    reason = span.get("reason")
    code = span.get("reason_code")
    text = span.get("text")
    if isinstance(reason, str) and (reason.strip() in banned or _STUB_REASON in reason):
        return True
    if isinstance(code, str) and code.strip() in _NONPAINT_REASON_CODES | banned:
        return True
    return text == _STUB_REASON


def guard_nonpaint_highlights(
    highlights: dict[str, object],
    *,
    headline_mode: str | None = None,
    lane_b_notes: object = None,
    advice_texts: object = None,
    check_report: object = None,
) -> dict[str, object]:
    """Drop Lane B / stub / Binoculars paint, and any fluorescent spans when headline_mode is fail.

    Does not read or write headline percent, fuse weights, or Check band math.
    On fail, Lane A source rows stay so existing excerpt lines can still disclose the API result.
    """
    sources = highlights.get("sources")
    if not isinstance(sources, list):
        return dict(highlights)
    banned = _nonpaint_banned_reasons(lane_b_notes, advice_texts, check_report)
    fail = headline_mode == "fail"
    guarded: list[dict[str, object]] = []
    for item in sources:
        if not isinstance(item, dict):
            continue
        source_id = str(item.get("source_id") or "")
        if source_id in _NONPAINT_SOURCE_IDS:
            continue
        row = dict(item)
        spans_in = row.get("spans")
        kept: list[dict[str, object]] = []
        if isinstance(spans_in, list) and not fail:
            for span in spans_in:
                if not _span_is_nonpaint(span, banned) and isinstance(span, dict):
                    kept.append(dict(span))
        row["spans"] = kept
        reasons = row.get("reasons")
        if isinstance(reasons, list):
            row["reasons"] = [reason for reason in reasons if _reason_allowed(reason, banned)]
        if fail and row.get("evidence_status") == "ok":
            row["evidence_status"] = "no_paint"
        elif not fail and not kept and row.get("evidence_status") == "ok":
            row["evidence_status"] = "no_paint"
            if not row.get("message_zh"):
                row["message_zh"] = "證據不足"
        guarded.append(row)
    out = dict(highlights)
    out["sources"] = guarded
    return out


def l0_span_gate_passes(text: object, intensity: object) -> bool:
    """OQ-017-02 and OQ-017-03. Both gates are required. No third threshold."""
    if isinstance(intensity, bool) or not isinstance(intensity, (int, float)):
        return False
    if not isinstance(text, str) or text == "":
        return False
    return token_count(text) >= L0_SPAN_MIN_TOKENS and float(intensity) >= L0_SPAN_MIN_INTENSITY


def l0_highlight_source(replay_text: str, chunks: list[object]) -> dict[str, object]:
    """Additional L0 paint contract. Does not read or replace score_text / headline p_L0."""
    spans: list[dict[str, object]] = []
    reasons: list[str] = []
    for chunk in chunks:
        if not isinstance(chunk, dict):
            reasons.append("證據不足")
            continue
        text = chunk.get("text")
        if not l0_span_gate_passes(text, chunk.get("intensity")) or not isinstance(text, str):
            reasons.append("證據不足")
            continue
        found = exact_occurrences(replay_text, text)
        if not found:
            reasons.append("證據不足")
            continue
        reason = chunk.get("reason") if isinstance(chunk.get("reason"), str) else ""
        for start, end in found:
            if certify_span(replay_text, start, end, text):
                spans.append(_paint_span(text, start, end, reason, "l0_conservative"))
    if spans:
        return _highlight_source(
            "local_heuristic_v0",
            "l0_conservative",
            status="ok",
            spans=spans,
            reasons=reasons,
            message_zh="",
        )
    return _highlight_source(
        "local_heuristic_v0",
        "l0_conservative",
        status="insufficient",
        spans=[],
        reasons=reasons or ["證據不足"],
        message_zh="證據不足",
    )


def connected_model_highlight_source(
    replay_text: str,
    source_id: str,
    excerpts: list[object],
) -> dict[str, object]:
    """§3.5 exact-substring gate. Model start/end are ignored. Any miss fails the whole source closed."""
    closed = _highlight_source(
        source_id,
        "exact_substring",
        status="fail_closed",
        spans=[],
        reasons=["non_substring"],
        message_zh="證據不足",
    )
    if not excerpts:
        return closed
    spans: list[dict[str, object]] = []
    for item in excerpts:
        if not isinstance(item, dict):
            return closed
        text = item.get("text")
        if not isinstance(text, str) or text == "" or text not in replay_text:
            return closed
        reason = item.get("reason") if isinstance(item.get("reason"), str) else ""
        found = exact_occurrences(replay_text, text)
        if not found:
            return closed
        for start, end in found:
            if not certify_span(replay_text, start, end, text):
                return closed
            spans.append(_paint_span(text, start, end, reason, "exact_substring"))
    return _highlight_source(
        source_id,
        "exact_substring",
        status="ok",
        spans=spans,
        reasons=[],
        message_zh="",
    )


def l1_endpoint_for_submit(raw: str) -> str:
    """OQ-017-01: an empty field stays empty. The placeholder is not written on submit.

    A user-typed value, including the documented loopback URL, is kept as entered.
    """
    if raw.strip() == "":
        return ""
    if raw == L1_URL_PLACEHOLDER:
        return L1_URL_PLACEHOLDER
    return raw


def require_loopback_l1(endpoint: str, model_name: str) -> None:
    """New highlight/judge methods only. Does not apply the detect/explain https+key exception.

    OQ-017-06: model name stays required. OQ-017-05: non-loopback is rejected.
    """
    if not model_name.strip():
        raise L1NotReady("L1_MODEL_MISSING")
    if not is_loopback(endpoint):
        raise L1NotReady("L1_ENDPOINT_NOT_LOOPBACK")


class L1In(BaseModel):
    model_path: str = Field(default="", max_length=1024)
    endpoint: str = Field(default="", max_length=300)
    model_name: str = Field(default="", max_length=120)
    api_key: str = Field(default="", max_length=500)


class L2In(BaseModel):
    api_key: str = Field(default="", max_length=500)
    base_url: str = Field(default="", max_length=300)
    model: str = Field(default="", max_length=120)
    opt_in: bool = False


class OpenAIIn(BaseModel):
    api_key: str = Field(default="", max_length=500)
    model: str = Field(default="", max_length=160)
    base_url: str = Field(default="", max_length=300)
    override_base_url: bool = False


class KeyModelIn(BaseModel):
    api_key: str = Field(default="", max_length=500)
    model: str = Field(default="", max_length=160)


class ProvidersIn(BaseModel):
    openai: OpenAIIn = Field(default_factory=OpenAIIn)
    anthropic: KeyModelIn = Field(default_factory=KeyModelIn)
    google: KeyModelIn = Field(default_factory=KeyModelIn)
    nvidia: KeyModelIn = Field(default_factory=KeyModelIn)


class LaneAIn(BaseModel):
    sources: list[Literal["gptzero", "copyleaks", "binoculars", "L1", "openai", "anthropic", "google", "nvidia"]] = Field(default_factory=list)
    min_chars: int = 255
    gptzero_api_key: str = Field(default="", max_length=500)
    copyleaks_email: str = Field(default="", max_length=200)
    copyleaks_api_key: str = Field(default="", max_length=500)
    binoculars_observer: str = Field(default="", max_length=1024)
    binoculars_performer: str = Field(default="", max_length=1024)
    model_api_key: str = Field(default="", max_length=500)
    model_name: str = Field(default="", max_length=160)
    model_endpoint: str = Field(default="", max_length=300)
    model_base_url: str = Field(default="", max_length=300)
    model_override: bool = False


class LaneBIn(BaseModel):
    enabled: bool = False


class ScoreIn(BaseModel):
    essay: str = Field(min_length=1, max_length=100_000)
    requirements_text: str = Field(default="", max_length=100_000)
    acknowledged: bool = False
    preference: Literal["auto", "L0", "L1", "L2", "openai", "anthropic", "google", "nvidia"] = "auto"
    ui_lang: str = Field(default="zh-Hant", max_length=20)
    user_request: str = Field(default="", max_length=2_000)
    l1: L1In = Field(default_factory=L1In)
    l2: L2In = Field(default_factory=L2In)
    providers: ProvidersIn = Field(default_factory=ProvidersIn)
    lane_a: LaneAIn = Field(default_factory=LaneAIn)
    lane_b: LaneBIn = Field(default_factory=LaneBIn)


class CheckIn(BaseModel):
    text: str = Field(min_length=1, max_length=100_000)


class VerifySourceIn(BaseModel):
    source_id: str = Field(min_length=1, max_length=64)
    text: str = Field(default="", max_length=100_000)
    kind: Literal[
        "official", "primary", "named_media", "community_post", "ai_answer", "unknown", "other", "named", "community"
    ] = "unknown"
    date: str = Field(default="", max_length=40)
    url: str = Field(default="", max_length=2_000)


class VerifyIn(BaseModel):
    text: str = Field(min_length=1, max_length=100_000)
    sources: list[VerifySourceIn] = Field(default_factory=list, max_length=20)
    l1: L1In = Field(default_factory=L1In)


def _provider_spec(body: ProvidersIn) -> ProviderSpec:
    return ProviderSpec(
        openai=OpenAISpec(body.openai.api_key, body.openai.model, body.openai.base_url, body.openai.override_base_url),
        anthropic=KeyModelSpec(body.anthropic.api_key, body.anthropic.model),
        google=KeyModelSpec(body.google.api_key, body.google.model),
        nvidia=KeyModelSpec(body.nvidia.api_key, body.nvidia.model),
    )


def _secret_values(body: ScoreIn) -> list[str]:
    raw = (
        body.l1.api_key,
        body.l2.api_key,
        body.providers.openai.api_key,
        body.providers.anthropic.api_key,
        body.providers.google.api_key,
        body.providers.nvidia.api_key,
        body.lane_a.gptzero_api_key,
        body.lane_a.copyleaks_api_key,
        body.lane_a.model_api_key,
    )
    return [value.strip() for value in raw if len(value.strip()) >= 8]


def _detail(code: str, zh: str, en: str) -> dict[str, str]:
    return {"code": code, "message_zh": zh, "message_en": en}


def _http(status: int, code: str, zh: str, en: str) -> HTTPException:
    return HTTPException(status_code=status, detail=_detail(code, zh, en))


def _v2_headers() -> dict[str, str]:
    # No account envelope exists on these routes yet, so every request is anonymous_local and ungated.
    return {**NO_STORE, QUOTA_STATE_HEADER: resolve_context().state.value}


def _essay_http(code: str) -> HTTPException:
    if code == "FILE_TOO_LARGE":
        return _http(413, code, ESSAY_LARGE_ZH, ESSAY_LARGE_EN)
    if code == "UNSUPPORTED_TYPE":
        return _http(415, code, ESSAY_TYPE_ZH, ESSAY_TYPE_EN)
    if code == "UNSUPPORTED_LEGACY_DOC":
        return _http(415, code, ESSAY_LEGACY_DOC_ZH, ESSAY_LEGACY_DOC_EN)
    if code == "UNSUPPORTED_LEGACY_PPT":
        return _http(415, code, ESSAY_LEGACY_PPT_ZH, ESSAY_LEGACY_PPT_EN)
    if code == "EXTRACT_EMPTY":
        return _http(422, code, ESSAY_EMPTY_ZH, ESSAY_EMPTY_EN)
    return _http(422, "EXTRACT_FAILED", ESSAY_FAIL_ZH, ESSAY_FAIL_EN)


def create_app(caller: ChatCaller | None = None) -> FastAPI:
    install_log_filter()
    app = FastAPI(title="ai-check", docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def privacy_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
    app.state.caller = caller or HttpxCaller()

    @app.exception_handler(RequestValidationError)
    async def invalid_input(_request: object, _exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": _detail("INVALID_INPUT", "輸入無效。", "The input is not valid.")},
            headers=NO_STORE,
        )

    def _ui_lang(request: Request) -> str:
        return normalize_lang(request.query_params.get("lang") or request.cookies.get("ai_check_lang"))

    def _page(request: Request, markup: str) -> HTMLResponse:
        response = HTMLResponse(markup)
        # Only a language id from the fixed LANG_IDS allowlist is written to the cookie.
        lang = _ui_lang(request)
        cookie_lang = lang if lang in LANG_IDS else "zh-Hant"
        response.set_cookie("ai_check_lang", cookie_lang, max_age=60 * 60 * 24 * 400, samesite="lax")
        return response

    def _model_requires_rules(body: ScoreIn) -> bool:
        return lane_b_requested(body.preference, body.lane_b.enabled)

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request) -> HTMLResponse:
        return _page(request, render_index(_ui_lang(request)))

    @app.get("/about", response_class=HTMLResponse)
    def about(request: Request) -> HTMLResponse:
        return _page(request, render_about(_ui_lang(request)))

    @app.get("/api/health")
    def health() -> dict[str, object]:
        return {
            "ok": True,
            "default_method_id": L0_METHOD_ID,
            "cost_mode": "ZERO_COST",
            "disclaimer_version": DISCLAIMER_VERSION,
        }

    @app.post("/api/essay/extract")
    async def extract_essay(file: UploadFile = File(...)) -> JSONResponse:
        name = file.filename or ""
        data = await file.read()
        try:
            text = extract_essay_file(name, data)
        except ExtractError as exc:
            LOGGER.info("essay extract closed code=%s", exc.code)
            raise _essay_http(exc.code) from exc
        stripped = text.strip()
        if not stripped:
            raise _http(422, "EXTRACT_EMPTY", ESSAY_EMPTY_ZH, ESSAY_EMPTY_EN)
        return JSONResponse({"text": stripped, "chars": len(stripped)}, headers=NO_STORE)

    @app.post("/api/requirements/extract")
    async def extract(file: UploadFile = File(...)) -> JSONResponse:
        name = file.filename or ""
        data = await file.read()
        try:
            text = extract_upload(name, data)
        except ValueError as exc:
            code = str(exc)
            if code == "FILE_TOO_LARGE":
                raise _http(413, code, "檔案超過 5MB。", "The file is over 5MB.") from exc
            if code == "UNSUPPORTED_TYPE":
                raise _http(415, code, "只接受 .txt、.md、.pdf。", "Only .txt, .md, and .pdf are accepted.") from exc
            raise _http(422, "PDF_EXTRACT_FAILED", PDF_FAIL_ZH, PDF_FAIL_EN) from exc
        stripped = text.strip()
        if name.lower().endswith(".pdf") and not stripped:
            raise _http(422, "PDF_EXTRACT_FAILED", PDF_FAIL_ZH, PDF_FAIL_EN)
        return JSONResponse(
            {"text": text, "chars": len(stripped), "ok": len(stripped) >= 40},
            headers=NO_STORE,
        )

    @app.post("/api/score")
    def score(body: ScoreIn) -> JSONResponse:
        if not body.acknowledged:
            raise _http(403, "ACK_REQUIRED", "請先確認你明白這不是校方結果。", "Acknowledge the notice before estimating.")
        if len(body.essay.strip()) < 20:
            raise _http(422, "ESSAY_TOO_SHORT", "請貼上文章草稿（至少 20 字）。", "Paste a draft of at least 20 characters.")
        if h_n_gate_enabled() and meets_published_ratability_floor(body.essay):
            raise _http(
                422,
                "ESSAY_UNRATABLE",
                "訊號不足，唔代表低風險",
                "Signals are insufficient; this does not mean low risk.",
            )
        try:
            selected_sources = normalize_sources(list(body.lane_a.sources))
        except LaneAError as exc:
            raise _http(422, exc.code, "專業偵測最多兩家。", "Lane A accepts at most two sources.") from exc
        if _model_requires_rules(body) and not requirements_ok(body.requirements_text):
            needed = catalog(body.ui_lang)["gate"]
            raise _http(422, "REQUIREMENTS_REQUIRED", needed, needed)
        secret_values = tuple(_secret_values(body))
        token = push_secrets(list(secret_values))
        essay = normalize_essay(body.essay)
        if is_r_native_enabled():
            try:
                envelope = run_paste_text(essay)
                return JSONResponse(scrub_obj(envelope, secret_values), headers=NO_STORE)
            finally:
                reset_secrets(token)
        submitted_l1_endpoint = l1_endpoint_for_submit(body.l1.endpoint)
        submitted_model_endpoint = l1_endpoint_for_submit(body.lane_a.model_endpoint)
        job = set_scoring_context(body.requirements_text, body.ui_lang)
        model_tips: list[dict[str, object]] = []
        advice: dict[str, object] | None = None
        assist_reading: dict[str, object] | None = None
        lane_b_result = lane_b_off()
        lane_a_result: dict[str, object] = {"status": "off", "sources": [], "fused_percent": None}
        try:
            outcome = run_ladder(
                LadderInput(essay=essay, preference="L0"),
                app.state.caller,
            )
            lane_b_result = run_lane_b(
                essay,
                preference=body.preference,
                enabled=body.lane_b.enabled,
                l1_model_path=body.l1.model_path,
                l1_endpoint=submitted_l1_endpoint,
                l1_model_name=body.l1.model_name,
                l1_api_key=body.l1.api_key,
                l2_api_key=body.l2.api_key,
                l2_base_url=body.l2.base_url,
                l2_model=body.l2.model,
                l2_opt_in=body.l2.opt_in,
                providers=_provider_spec(body.providers),
                caller=app.state.caller,
            )
            model_tips = take_provider_tips()
            advice = take_advice()
            assist_reading = take_check()
            lane_a_result = run_lane_a(
                essay,
                LaneAInput(
                    sources=selected_sources,
                    min_chars=body.lane_a.min_chars,
                    gptzero_api_key=body.lane_a.gptzero_api_key,
                    copyleaks_email=body.lane_a.copyleaks_email,
                    copyleaks_api_key=body.lane_a.copyleaks_api_key,
                    binoculars_observer=body.lane_a.binoculars_observer,
                    binoculars_performer=body.lane_a.binoculars_performer,
                    model_api_key=body.lane_a.model_api_key,
                    model_name=body.lane_a.model_name,
                    model_endpoint=submitted_model_endpoint,
                    model_base_url=body.lane_a.model_base_url,
                    model_override=body.lane_a.model_override,
                ),
                app.state.caller,
            )
        except L2Closed as exc:
            LOGGER.info("score closed code=%s", exc.code)
            if exc.code == "NVIDIA_RPM_LIMIT":
                raise _http(
                    429,
                    exc.code,
                    "已達到 NVIDIA 每分鐘 40 次的上限，這一次沒有再送出請求。",
                    "The NVIDIA limit of 40 requests per minute is already used, so this estimate was not sent.",
                ) from exc
            raise _http(
                422,
                exc.code,
                "沒有可用的金鑰或供應商設定，已停止，不會連線。",
                "No usable key or provider setting, so nothing was contacted.",
            ) from exc
        except L1NotReady as exc:
            LOGGER.info("score closed code=%s", exc.code)
            if exc.code == "L1_MODEL_MISSING":
                raise _http(
                    422,
                    exc.code,
                    "請填模型名稱。模型要你自己先下載好，這個程式不會下載。",
                    "Enter the model name. This app does not download one.",
                ) from exc
            if exc.code == "L1_CLOUD_KEY_MISSING":
                raise _http(
                    422,
                    exc.code,
                    "連到雲端才要填金鑰。本地位址不用金鑰。",
                    "A cloud address needs a key. A local address does not.",
                ) from exc
            raise _http(
                422,
                exc.code,
                "本地只接受 127.0.0.1、localhost 或 ::1。雲端請用 https 並填金鑰。",
                "Local addresses must be loopback. Cloud addresses must be https and include a key.",
            ) from exc
        except ProviderError as exc:
            LOGGER.info("score provider code=%s", exc.code)
            raise _http(
                502,
                exc.code,
                "這一層沒有返回可用結果。結果不會被假裝成另一層。",
                "This level did not return a usable result. It was not relabelled as another level.",
            ) from exc
        finally:
            take_provider_tips()
            take_advice()
            take_check()
            reset_scoring_context(job)
            reset_secrets(token)
        LOGGER.info("score method=%s level=%s", outcome.method_id, outcome.quality_level)
        if not isinstance(assist_reading, dict):
            assist_reading = None
        check_v2_report: dict[str, object] | None
        try:
            # Local only (ZERO_COST): M reuses the lane readings already fetched above.
            # outcome.l0_score is score_text(essay) from the ladder on this same essay; reuse it for S.
            check_v2_report = run_check(essay, lane_a_result, assist_reading, l0_score=outcome.l0_score)
        except Exception as exc:  # A hard Check error must surface as H2 whole FAIL, not a 500.
            LOGGER.warning("score check_v2 failed type=%s", type(exc).__name__)
            check_v2_report = None
        pack = catalog(body.ui_lang)
        refused = is_evasion_request(body.essay, body.user_request) or is_evasion_request(essay, body.user_request)
        if refused:
            tips: list[dict[str, object]] = []
            blocked = True
            reason = "REFUSED_EVASION"
            refusal = {"text": REFUSAL_ZH if normalize_lang(body.ui_lang) == "zh-Hant" else REFUSAL_EN, "text_zh": REFUSAL_ZH, "text_en": REFUSAL_EN}
            gate = {"message": refusal["text"], "message_zh": REFUSAL_ZH, "message_en": REFUSAL_EN}
        elif not requirements_ok(body.requirements_text):
            tips = []
            blocked = True
            reason = "REQUIREMENTS_MISSING"
            refusal = None
            gate = {"message": pack["gate"], "message_zh": GATE_ZH, "message_en": GATE_EN}
        else:
            if advice is None:
                tips = model_tips or [tip.as_dict() for tip in build_tips(body.requirements_text, essay, body.ui_lang)]
            else:
                tips = model_tips
            blocked = False
            reason = None
            refusal = None
            gate = None
        sources = lane_a_result.get("sources")
        compared: list[dict[str, object]] = []
        if isinstance(sources, list):
            compared.extend(item for item in sources if isinstance(item, dict))
        if assist_reading is not None:
            compared.append(assist_reading)
        detectors_on = lane_a_result.get("status") != "off" or assist_reading is not None
        detection = decide(compared, detectors_on=detectors_on)
        lane_b_export = lane_b_result.export()
        if assist_reading is not None:
            lane_b_export["check"] = assist_reading
        score_export = outcome.export()
        l0_percent = float(score_export["independent_ai_risk_percent"])
        headline = build_headline_fields(
            l0_percent,
            lane_a_result,
            assist_reading,
            lane_b_on=lane_b_result.status != "off",
            check_v2_report=check_v2_report,
        )
        path_b = getattr(outcome, "path_b", None)
        pre_headline = getattr(path_b, "p_headline", None) if path_b is not None else l0_percent
        if should_place_nocuemid(
            flag_on=nocuemid_flag_enabled(),
            ratable=is_ratable_emission(refusal, headline),
            cues_enabled=getattr(path_b, "cues_enabled", False) if path_b is not None else False,
            H=getattr(path_b, "H", None) if path_b is not None else None,
            L=getattr(path_b, "L", None) if path_b is not None else None,
            pre_headline=pre_headline,
        ):
            score_export["independent_ai_risk_percent"] = PLACED_HEADLINE
            headline = build_headline_fields(
                PLACED_HEADLINE,
                lane_a_result,
                assist_reading,
                lane_b_on=lane_b_result.status != "off",
                check_v2_report=check_v2_report,
            )
        emitted_base = headline.get("headline_percent")
        resolved = resolve_sepflags_headline(
            livedonly_flag_on=livedonly_flag_enabled(),
            mixprec_flag_on=mixprec_flag_enabled(),
            ratable=is_ratable_emission(refusal, headline),
            cues_enabled=getattr(path_b, "cues_enabled", False) if path_b is not None else False,
            H=getattr(path_b, "H", None) if path_b is not None else None,
            L=getattr(path_b, "L", None) if path_b is not None else None,
            cues_fired=getattr(path_b, "cues_fired", None) if path_b is not None else None,
            p_l0=getattr(path_b, "p_l0", None) if path_b is not None else None,
            emitted_base=emitted_base,
        )
        if resolved is not None:
            score_export["independent_ai_risk_percent"] = resolved
            headline = build_headline_fields(
                resolved,
                lane_a_result,
                assist_reading,
                lane_b_on=lane_b_result.status != "off",
                check_v2_report=check_v2_report,
            )
        caution_fields = short_text_caution_fields(
            flag_on=short_text_caution_flag_enabled(),
            ratable=is_ratable_emission(refusal, headline),
            essay=body.essay,
            ui_lang=body.ui_lang,
        )
        payload = {
            "score": score_export,
            "detection": detection,
            "lane_a": lane_a_result,
            "lane_b": lane_b_export,
            "advice": advice,
            "tips": tips,
            "tips_blocked": blocked,
            "tips_block_reason": reason,
            "refusal": refusal,
            "gate": gate,
            "check_v2": check_v2_report,
            **attach_highlights(
                headline,
                guard_nonpaint_highlights(
                    highlights_for_lane_a(essay, lane_a_result, ui_lang=body.ui_lang),
                    headline_mode=str(headline.get("headline_mode") or ""),
                    lane_b_notes=lane_b_export.get("notes"),
                    advice_texts={"advice": advice, "tips": tips},
                    check_report=check_v2_report,
                ),
            ),
            **caution_fields,
        }
        return JSONResponse(scrub_obj(payload, secret_values), headers=NO_STORE)

    @app.post("/api/v2/check")
    def check_v2(body: CheckIn) -> JSONResponse:
        # Text-only MVE: no lane runs here, so M is missing and only S is measured; the coverage gate
        # returns `insufficient_signals` (DELTA-001 §1.3), never `low`.
        text = normalize_essay(body.text)
        if not text.strip():
            raise _http(422, "CHECK_TEXT_EMPTY", "請貼上要檢查的文字。", "Paste the text to check.")
        return JSONResponse(run_check(text), headers=_v2_headers())

    def _verify(body: VerifyIn) -> dict[str, object]:
        text = normalize_essay(body.text)
        if not text.strip():
            raise _http(422, "VERIFY_TEXT_EMPTY", "請貼上要核對的文字。", "Paste the text to verify.")
        sources = [
            UserSource(item.source_id.strip(), item.text, normalize_kind(item.kind), item.date.strip(), item.url.strip())
            for item in body.sources
        ]
        try:
            return run_verify(
                text,
                sources,
                l1_endpoint=l1_endpoint_for_submit(body.l1.endpoint),
                l1_model_name=body.l1.model_name,
                l1_api_key=body.l1.api_key,
                caller=app.state.caller,
            )
        except ValueError as exc:
            raise _http(422, "VERIFY_SOURCE_ID_DUPLICATE", "來源編號不可重複。", "Source ids must be unique.") from exc

    @app.post("/api/v2/verify")
    def verify_v2(body: VerifyIn) -> JSONResponse:
        return JSONResponse(_verify(body), headers=_v2_headers())

    @app.post("/api/v2/verify/signature")
    def verify_signature_v2(body: VerifyIn) -> JSONResponse:
        # Hash the text as submitted so the user can match the export against the file they still hold.
        report = _verify(body)
        archive = build_archive(report, body.text)
        headers = {**_v2_headers(), "Content-Disposition": 'attachment; filename="ai-check-verify-archive.json"'}
        return JSONResponse({"verify_report": report, "verify_archive": archive}, headers=headers)

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()
