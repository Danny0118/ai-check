"""Shared tokenisation and chunking.

Aggregation rule (all levels): split into windows of CHUNK_TOKENS with
OVERLAP_TOKENS, score each window, then take the length-weighted mean.
Remote levels (L1, L2) keep at most REMOTE_CHUNK_CAP windows (head, then tail)
so a long draft cannot fan out into an unbounded number of user-billed calls.
"""

from __future__ import annotations

# ASCII words stay one token, including digits glued to letters ("mp3").
# A Latin word with accents is kept whole. Unspaced scripts are one character,
# except Hangul, which already uses spaces between words.
#
# The scan below replaces an equivalent regular expression. It walks the text
# once, left to right, so its running time is linear in the input length.
_ASCII_ALNUM = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789")
_ASCII_LETTER = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")


def _is_latin_word_char(ch: str) -> bool:
    return ch in _ASCII_ALNUM or "\u00c0" <= ch <= "\u024f" or "\u1e00" <= ch <= "\u1eff"


# Scripts whose neighbouring letters form one token.
_WORD_SCRIPT_RANGES = (
    ("\u0400", "\u052f"),  # Cyrillic
    ("\u0370", "\u03ff"),  # Greek
    ("\u0590", "\u05ff"),  # Hebrew
    ("\u0600", "\u06ff"),  # Arabic
    ("\u0900", "\u097f"),  # Devanagari
    ("\u0980", "\u09ff"),  # Bengali
    ("\uac00", "\ud7af"),  # Hangul
)
# Scripts written without spaces: one character is one token.
_CHAR_SCRIPT_RANGES = (
    ("\u0e00", "\u0e7f"),  # Thai
    ("\u3040", "\u30ff"),  # Hiragana and Katakana
    ("\u4e00", "\u9fff"),  # CJK unified ideographs
)


def _word_script(ch: str) -> tuple[str, str] | None:
    for bounds in _WORD_SCRIPT_RANGES:
        if bounds[0] <= ch <= bounds[1]:
            return bounds
    return None


def _in_ranges(ch: str, ranges: tuple[tuple[str, str], ...]) -> bool:
    return any(low <= ch <= high for low, high in ranges)


def _token_spans(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if _is_latin_word_char(ch):
            j = i + 1
            while j < n and _is_latin_word_char(text[j]):
                j += 1
            # Digits alone, or a run holding at least one Latin letter, is one token.
            spans.append((i, j))
            i = j
        elif (script := _word_script(ch)) is not None:
            j = i + 1
            while j < n and script[0] <= text[j] <= script[1]:
                j += 1
            spans.append((i, j))
            i = j
        elif _in_ranges(ch, _CHAR_SCRIPT_RANGES):
            spans.append((i, i + 1))
            i += 1
        else:
            i += 1
    return spans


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
    return [text[a:b] for a, b in _token_spans(text)]


def token_count(text: str) -> int:
    return len(tokenize(text))


def token_spans(text: str) -> list[tuple[int, int]]:
    return _token_spans(text)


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
