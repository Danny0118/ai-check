"""local_heuristic_v0 — open, on-box, ZERO_COST signal.

This is not a school detector, not a calibrated probability, and not an accuracy claim.
ES2-IR-02: the procedure is documented here and in the README. Quality is not a school match.

Features on each chunk are in [0, 1]. Higher means a more uniform or stock-phrase signal.
They are stylometric clues discussed in public writing about generated prose, not proof.

F1 sentence-length uniformity = clamp(1 - CV/0.85, 0, 1); missing CV → 0.5
F2 discourse-marker density = clamp((markers / sentences) / 0.35, 0, 1)
F3 paragraph-length uniformity = same mapping as F1 on paragraph token counts
F4 comma-rhythm uniformity = clamp(1 - CV(commas per sentence) / 1.0, 0, 1); missing → 0.5
F5 lexical band = 0.65 if TTR < 0.32 or (TTR > 0.72 and F1 > 0.55) else 0.28
F6 function-word stationarity = clamp(1 - (L1 distance of half-document rates) / 0.35, 0, 1)
    Words are chosen from the scripts actually present. If none of those words occur, F6 is 0.5.

percent = round(100 * (0.28*F1 + 0.22*F2 + 0.18*F3 + 0.14*F4 + 0.10*F5 + 0.08*F6), 1)

Confidence uses the whole draft, not a single chunk:
tokens < 80 or sentences < 3 → low, band 25
tokens < 200 → medium, band 15
else → standard, band 10

l0_conservative_spans is an additional paint signal on paragraph chunks
(and sentence chunks when the replay is a single paragraph). It does not
replace score_text, HeuristicScore.percent, or the headline p_L0.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from app.chunking import AGGREGATION_RULE, round_percent, text_windows, tokenize, token_count, token_spans, weighted_mean
from app.copy import L0_METHOD_ID
from app.l0_path_b import CuePathBDebug, apply_path_b
from app.lang_signals import COMMA_CHARS, MARKER_RE, function_words_for

METHOD_ID = L0_METHOD_ID

# Paint gates only (OQ-017-02 / OQ-017-03). Not inputs to score_text.
L0_SPAN_MIN_TOKENS = 40
L0_SPAN_MIN_INTENSITY = 0.75

# Latin endings still need whitespace, so "a.m." stays intact.
# CJK, Arabic, and Devanagari endings split even when no space follows.
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|(?<=[。！？\u061f\u06d4\u0964\u0965])\s*|\n+")

_W1, _W2, _W3, _W4, _W5, _W6 = 0.28, 0.22, 0.18, 0.14, 0.10, 0.08

_PARAGRAPH_SPLIT = re.compile(r"\n\s*\n")


@dataclass(frozen=True)
class HeuristicScore:
    percent: float
    confidence_label: str
    confidence_band: int
    chunk_count: int
    method_id: str = METHOD_ID
    aggregation_rule: str = AGGREGATION_RULE
    path_b: CuePathBDebug | None = None


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _cv(values: list[float]) -> float | None:
    if len(values) < 2:
        return None
    mean = sum(values) / len(values)
    if mean == 0:
        return 0.0
    variance = sum((item - mean) ** 2 for item in values) / len(values)
    return math.sqrt(variance) / mean


def _uniformity(values: list[float], scale: float) -> float:
    cv = _cv(values)
    if cv is None:
        return 0.5
    return _clamp01(1.0 - cv / scale)


def _sentences(text: str) -> list[str]:
    parts = [part.strip() for part in _SENT_SPLIT.split(text) if part.strip()]
    return parts or [text.strip()]


def _stripped_piece_ranges(text: str, splitter: re.Pattern[str]) -> list[tuple[int, int]]:
    """[start, end) ranges of the non-empty stripped pieces that `splitter.split(text)` would give."""
    pieces: list[tuple[int, int]] = []
    pos = 0
    for match in splitter.finditer(text):
        pieces.append((pos, match.start()))
        pos = match.end()
    pieces.append((pos, len(text)))
    ranges: list[tuple[int, int]] = []
    for start, end in pieces:
        while start < end and text[start].isspace():
            start += 1
        while end > start and text[end - 1].isspace():
            end -= 1
        if start < end:
            ranges.append((start, end))
    return ranges


def _paragraphs(text: str) -> list[str]:
    """Blank-line paragraphs, else the whole text. Shared with the span method."""
    paragraphs = [part.strip() for part in _PARAGRAPH_SPLIT.split(text) if part.strip()]
    if not paragraphs:
        paragraphs = [text]
    return paragraphs


def _paragraph_ranges(text: str) -> list[tuple[int, int]]:
    """Character ranges of `_paragraphs(text)` inside `text`."""
    return _stripped_piece_ranges(text, _PARAGRAPH_SPLIT) or [(0, len(text))]


def _tokens_inside(spans: list[tuple[int, int]], ranges: list[tuple[int, int]]) -> list[int]:
    """How many token spans lie inside each range. Callers only pass ranges that no token crosses."""
    return [sum(1 for start, end in spans if start >= low and end <= high) for low, high in ranges]


def _paragraph_lengths(text: str) -> list[float]:
    return [float(len(tokenize(part))) for part in _paragraphs(text)]


def _marker_count(text: str) -> int:
    return len(MARKER_RE.findall(text))


def _ttr(tokens: list[str]) -> float:
    if not tokens:
        return 0.0
    return len({token.lower() for token in tokens}) / len(tokens)


def _function_stationarity(tokens: list[str]) -> float:
    if len(tokens) < 8:
        return 0.5
    words = function_words_for(tokens)
    if not words:
        return 0.5
    mid = len(tokens) // 2
    halves = (tokens[:mid], tokens[mid:])
    rates: list[dict[str, float]] = []
    seen = 0
    for half in halves:
        counts = {word: 0 for word in words}
        for token in half:
            key = token.lower()
            if key in counts:
                counts[key] += 1
                seen += 1
        total = float(len(half))
        rates.append({word: counts[word] / total for word in words})
    if seen == 0:
        return 0.5
    distance = sum(abs(rates[0][word] - rates[1][word]) for word in words)
    return _clamp01(1.0 - distance / 0.35)


def score_window(text: str) -> float:
    spans = token_spans(text)
    sentences = _sentences(text)
    # Sentences are still tokenized one by one: a sentence end such as the Arabic question mark
    # U+061F is also a letter of its script, so one token can cross a sentence boundary.
    lengths = [float(len(tokenize(sentence))) for sentence in sentences]
    f1 = _uniformity(lengths, 0.85)
    f2 = _clamp01((_marker_count(text) / max(1, len(sentences))) / 0.35)
    # Blank lines never fall inside a token, so paragraph token counts come from the window spans.
    f3 = _uniformity([float(count) for count in _tokens_inside(spans, _paragraph_ranges(text))], 0.85)
    comma_counts = [float(sum(sentence.count(mark) for mark in COMMA_CHARS)) for sentence in sentences]
    f4 = _uniformity(comma_counts, 1.0)
    tokens = [text[start:end] for start, end in spans]
    ttr = _ttr(tokens)
    if ttr < 0.32 or (ttr > 0.72 and f1 > 0.55):
        f5 = 0.65
    else:
        f5 = 0.28
    f6 = _function_stationarity(tokens)
    return _W1 * f1 + _W2 * f2 + _W3 * f3 + _W4 * f4 + _W5 * f5 + _W6 * f6


def confidence_for(text: str) -> tuple[str, int]:
    tokens = tokenize(text)
    sentences = _sentences(text)
    if len(tokens) < 80 or len(sentences) < 3:
        return "low", 25
    if len(tokens) < 200:
        return "medium", 15
    return "standard", 10


def score_text(text: str) -> HeuristicScore:
    windows = text_windows(text, cap=None)
    if not tokenize(text):
        label, band = confidence_for(text)
        debug = apply_path_b(text, 0.0)
        return HeuristicScore(
            percent=debug.p_headline,
            confidence_label=label,
            confidence_band=band,
            chunk_count=1,
            path_b=debug,
        )
    pairs: list[tuple[float, int]] = []
    for window in windows:
        raw = score_window(window)
        pairs.append((round_percent(100 * raw), max(1, token_count(window))))
    label, band = confidence_for(text)
    p_l0 = weighted_mean(pairs)
    debug = apply_path_b(text, p_l0)
    return HeuristicScore(
        percent=debug.p_headline,
        confidence_label=label,
        confidence_band=band,
        chunk_count=len(pairs),
        path_b=debug,
    )


@dataclass(frozen=True)
class L0ChunkSignal:
    """One paragraph or sentence chunk. `intensity` is `score_window` on that chunk only."""

    text: str
    intensity: float
    token_count: int
    paint: bool


@dataclass(frozen=True)
class L0ConservativeSpans:
    """Paint result for the additional L0 method. Headline windows are not spans."""

    chunks: tuple[L0ChunkSignal, ...]
    spans: tuple[dict[str, object], ...]
    reasons: tuple[str, ...]
    evidence_status: str
    message_zh: str


def _span_candidates(text: str) -> list[str]:
    """Paragraph chunks. A single paragraph also adds `_sentences` of that paragraph.

    Identical strings are kept once so each exact occurrence is painted once.
    Document 500/40 windows are not candidates.
    """
    paragraphs = _paragraphs(text)
    chunks = list(paragraphs)
    if len(paragraphs) == 1:
        chunks.extend(_sentences(paragraphs[0]))
    unique: list[str] = []
    seen: set[str] = set()
    for chunk in chunks:
        if chunk in seen:
            continue
        seen.add(chunk)
        unique.append(chunk)
    return unique


def l0_chunk_passes(text: object, intensity: object) -> bool:
    """OQ-017-02 and OQ-017-03. Both gates are required. No third threshold."""
    if isinstance(intensity, bool) or not isinstance(intensity, (int, float)):
        return False
    if not isinstance(text, str) or text == "":
        return False
    return token_count(text) >= L0_SPAN_MIN_TOKENS and float(intensity) >= L0_SPAN_MIN_INTENSITY


def _exact_occurrences(replay_text: str, excerpt: str) -> list[tuple[int, int]]:
    """Every non-overlapping exact occurrence. Span length is `len(excerpt)`."""
    if excerpt == "":
        return []
    found: list[tuple[int, int]] = []
    cursor = 0
    while cursor <= len(replay_text):
        start = replay_text.find(excerpt, cursor)
        if start < 0:
            break
        end = start + len(excerpt)
        found.append((start, end))
        cursor = end
    return found


def l0_conservative_spans(replay_text: str) -> L0ConservativeSpans:
    """Additional conservative L0 span method on scored `replay_text`.

    Intensity is `score_window` (F1–F6) on that chunk only. Paint only when the
    chunk has at least 40 tokens and intensity at least 0.75. Otherwise the
    chunk is 證據不足 and is left out of `spans`. Each painted string is located
    at every exact occurrence, with `end - start == len(text)`.
    """
    signals: list[L0ChunkSignal] = []
    for text in _span_candidates(replay_text):
        intensity = score_window(text)
        signals.append(
            L0ChunkSignal(
                text=text,
                intensity=intensity,
                token_count=token_count(text),
                paint=l0_chunk_passes(text, intensity),
            )
        )

    spans: list[dict[str, object]] = []
    reasons: list[str] = []
    for chunk in signals:
        if not chunk.paint:
            reasons.append("證據不足")
            continue
        occurrences = _exact_occurrences(replay_text, chunk.text)
        if not occurrences:
            reasons.append("證據不足")
            continue
        for start, end in occurrences:
            if replay_text[start:end] != chunk.text:
                reasons.append("證據不足")
                continue
            spans.append(
                {
                    "text": chunk.text,
                    "start": start,
                    "end": end,
                    "reason": "",
                    "reason_code": "l0_conservative",
                }
            )

    if spans:
        status = "ok"
        message = ""
    else:
        status = "insufficient"
        message = "證據不足"
        if not reasons:
            reasons.append("證據不足")
    return L0ConservativeSpans(
        chunks=tuple(signals),
        spans=tuple(spans),
        reasons=tuple(reasons),
        evidence_status=status,
        message_zh=message,
    )
