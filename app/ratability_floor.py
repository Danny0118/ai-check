"""Published ACC-TOK-001 ratability floor for student-visible scoring admission.

This is a product-local implementation of the published tokenizer meaning.
It does not import the audit fixture tokenizer, and it does not compute
F1-F6 or Path B scores. When the floor fires, the HTTP layer refuses
before ladder / score_text / Path B.

Flag AI_CHECK_H_N_GATE: 1/true/yes/on enables the extended refusal;
0/false/no/off disables it. Unset or empty defaults to enabled.
Flag off leaves only the existing 20-character ESSAY_TOO_SHORT check.
"""

from __future__ import annotations

import os
import unicodedata

FLAG_H_N_GATE = "AI_CHECK_H_N_GATE"
_TRUE = frozenset({"1", "true", "yes", "on"})
_FALSE = frozenset({"0", "false", "no", "off"})

TERMINATORS = frozenset(".?!。？！")
CJK_RANGES = (
    (0x3400, 0x4DBF),
    (0x4E00, 0x9FFF),
    (0xF900, 0xFAFF),
    (0x20000, 0x2A6DF),
    (0x2A700, 0x2B73F),
    (0x2B740, 0x2B81F),
    (0x2B820, 0x2CEAF),
    (0x30000, 0x3134F),
    (0x3040, 0x309F),
    (0x30A0, 0x30FF),
    (0xAC00, 0xD7AF),
)


def flag_enabled(name: str, default: bool = True) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    text = raw.strip().lower()
    if text == "":
        return default
    if text in _TRUE:
        return True
    if text in _FALSE:
        return False
    return default


def h_n_gate_enabled() -> bool:
    return flag_enabled(FLAG_H_N_GATE, default=True)


def is_cjk_character(ch: str) -> bool:
    code = ord(ch)
    return any(low <= code <= high for low, high in CJK_RANGES)


def is_tokenizer_whitespace(ch: str) -> bool:
    return ch in "\t\n\r\f\v" or unicodedata.category(ch) == "Zs"


def stripped_text(essay: str) -> str:
    return essay.strip()


def stripped_len(essay: str) -> int:
    return len(stripped_text(essay))


def char_count(essay: str) -> int:
    return len(essay)


def sentence_like_units(essay: str) -> int:
    text = stripped_text(essay)
    if not text:
        return 0
    if not any(ch in TERMINATORS for ch in text):
        return 1

    units: list[str] = []
    buf: list[str] = []
    index = 0
    length = len(text)
    while index < length:
        buf.append(text[index])
        if text[index] in TERMINATORS:
            index += 1
            while index < length and text[index] in TERMINATORS:
                buf.append(text[index])
                index += 1
            units.append("".join(buf))
            buf = []
            continue
        index += 1
    if buf:
        units.append("".join(buf))

    term_chars = "".join(TERMINATORS)
    count = 0
    for unit in units:
        if unit.rstrip(term_chars).strip() == "":
            continue
        count += 1
    return count


def tokens(essay: str) -> list[str]:
    text = stripped_text(essay)
    out: list[str] = []
    index = 0
    length = len(text)
    while index < length:
        ch = text[index]
        if is_tokenizer_whitespace(ch):
            index += 1
            continue
        if is_cjk_character(ch):
            out.append(ch)
            index += 1
            continue
        end = index + 1
        while end < length and not is_tokenizer_whitespace(text[end]) and not is_cjk_character(text[end]):
            end += 1
        out.append(text[index:end])
        index = end
    return out


def token_count(essay: str) -> int:
    return len(tokens(essay))


def is_empty_or_whitespace_only(essay: str) -> bool:
    return stripped_text(essay) == ""


def is_punctuation_only(essay: str) -> bool:
    text = stripped_text(essay)
    if not text:
        return False
    for ch in text:
        if is_tokenizer_whitespace(ch):
            continue
        if not unicodedata.category(ch).startswith("P"):
            return False
    return True


def is_single_token(essay: str) -> bool:
    return token_count(essay) == 1


def is_url_only(essay: str) -> bool:
    text = stripped_text(essay)
    if not text:
        return False
    if any(is_tokenizer_whitespace(ch) for ch in text):
        return False
    lower = text.lower()
    if lower.startswith("http://") or lower.startswith("https://") or lower.startswith("ftp://"):
        return True
    if lower.startswith("www.") and "." in text[4:]:
        return True
    return False


def is_non_prose_fragment(essay: str) -> bool:
    return (
        is_empty_or_whitespace_only(essay)
        or is_punctuation_only(essay)
        or is_single_token(essay)
        or is_url_only(essay)
    )


def meets_published_ratability_floor(essay: str) -> bool:
    """True if any published insufficient-ratability condition holds."""
    if is_non_prose_fragment(essay):
        return True
    if stripped_len(essay) < 20:
        return True
    if sentence_like_units(essay) < 3 and token_count(essay) < 80:
        return True
    return False
