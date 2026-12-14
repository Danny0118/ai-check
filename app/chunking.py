"""Shared tokenisation and chunking.

Aggregation rule (all levels): split into windows of CHUNK_TOKENS with
OVERLAP_TOKENS, score each window, then take the length-weighted mean.
Remote levels (L1, L2) keep at most REMOTE_CHUNK_CAP windows (head, then tail)
so a long draft cannot fan out into an unbounded number of user-billed calls.
"""

from __future__ import annotations

import re

# ASCII words stay one token, including digits glued to letters ("mp3").
# A Latin word with accents is kept whole. Unspaced scripts are one character,
# except Hangul, which already uses spaces between words.
TOKEN_RE = re.compile(
    r"[A-Za-z0-9]*[A-Za-z\u00C0-\u024F\u1E00-\u1EFF][A-Za-z0-9\u00C0-\u024F\u1E00-\u1EFF]*"
    r"|[A-Za-z0-9]+"
    r"|[\u0400-\u052F]+"
    r"|[\u0370-\u03FF]+"
    r"|[\u0590-\u05FF]+"
    r"|[\u0600-\u06FF]+"
    r"|[\u0900-\u097F]+"
    r"|[\u0980-\u09FF]+"
    r"|[\u0E00-\u0E7F]"
    r"|[\u3040-\u30FF]"
    r"|[\u4E00-\u9FFF]"
    r"|[\uAC00-\uD7AF]+"
)
CHUNK_TOKENS = 500
OVERLAP_TOKENS = 40
REMOTE_CHUNK_CAP = 4

AGGREGATION_RULE = (
    "length_weighted_mean_of_chunks_v1; "
    "chunk_tokens=500; overlap_tokens=40; "
    "primary_level=highest_ready(L2>L1>L0); "
    "levels_are_not_averaged; "
    "remote_chunk_cap=4"
)


def tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text)


def token_count(text: str) -> int:
    return len(tokenize(text))


def token_spans(text: str) -> list[tuple[int, int]]:
    return [(match.start(), match.end()) for match in TOKEN_RE.finditer(text)]


def text_windows(text: str, *, cap: int | None) -> list[str]:
    """Slices of the original draft so punctuation survives scoring and remote calls."""
    spans = token_spans(text)
    ranges = chunk_ranges(len(spans), cap=cap)
    if not spans:
        return [text]
    windows: list[str] = []
    for start, end in ranges:
        if start >= end:
            windows.append("")
            continue
        windows.append(text[spans[start][0] : spans[end - 1][1]])
    return windows


def chunk_ranges(n_tokens: int, *, cap: int | None) -> list[tuple[int, int]]:
    """Return [start, end) token ranges. `cap` keeps a head/tail subset."""
    if n_tokens <= 0:
        return [(0, 0)]
    if n_tokens <= CHUNK_TOKENS:
        ranges = [(0, n_tokens)]
    else:
        ranges = []
        step = CHUNK_TOKENS - OVERLAP_TOKENS
        start = 0
        while start < n_tokens:
            end = min(n_tokens, start + CHUNK_TOKENS)
            ranges.append((start, end))
            if end == n_tokens:
                break
            start += step
    if cap is not None and len(ranges) > cap:
        head = cap // 2
        tail = cap - head
        ranges = ranges[:head] + ranges[-tail:]
    return ranges


def round_percent(value: float) -> float:
    """One decimal place. 100 stays 100 so a full reading is not shown as 100.0."""
    rounded = float(round(value, 1))
    if rounded >= 100:
        return 100.0
    if rounded <= 0:
        return 0.0
    return rounded


def weighted_mean(pairs: list[tuple[float, int]]) -> float:
    """Python 3 round-half-even, then one decimal. Weights are token counts."""
    total_w = sum(weight for _, weight in pairs)
    if total_w <= 0:
        return 0.0
    value = sum(percent * weight for percent, weight in pairs) / total_w
    return round_percent(value)
