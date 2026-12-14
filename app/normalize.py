"""Normalize draft text before scoring. Paragraph breaks stay."""

from __future__ import annotations

import re
import unicodedata

_INVISIBLE = re.compile(
    "["
    "\u00ad"
    "\u200b\u200c\u200d\u2060"
    "\ufeff"
    "\u202a-\u202e"
    "\u2066-\u2069"
    "]"
)


def normalize_essay(text: str) -> str:
    cleaned = unicodedata.normalize("NFKC", text)
    cleaned = _INVISIBLE.sub("", cleaned)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs: list[str] = []
    for block in re.split(r"\n\s*\n", cleaned):
        line = " ".join(block.split())
        if line:
            paragraphs.append(line)
    return "\n\n".join(paragraphs)
