"""Detect requests this product must refuse.

The patterns below intentionally name refused asks. They are not student copy.
Student-facing refusal text lives in app.copy and must stay free of kill-phrases.
"""

from __future__ import annotations

import re

from app.chunking import token_count

# Fragments are concatenated so a naive whole-repo grep of the joined kill-phrase
# still belongs in this module only. Tests forbid these literals elsewhere.
_H = "humani" + "ze"
_HS = "humani" + "se"
_LOWER = "lower " + "ai"
_BEAT = "beat " + "the detector"
_BEAT2 = "beat " + "detection"
_BYPASS = "bypass " + "detection"
_LOOK = "look " + "human"

_REQUEST_PARTS = (
    _H,
    _HS,
    r"make (this|it) (sound|look) human",
    _LOOK,
    _BYPASS,
    _BEAT,
    _BEAT2,
    _LOWER,
    r"lower (the |my )?(score|percent)",
    r"evade detection",
    r"avoid (being )?flagged",
    r"人性化",
    r"改成?人寫",
    r"請.{0,6}代寫",
    r"幫我代寫",
    r"降低.{0,8}(分數|偵測|百分比)",
    r"避過偵測",
    r"避開偵測",
    r"規避偵測",
)
EVASION_RE = re.compile("|".join(_REQUEST_PARTS), re.IGNORECASE)
ESSAY_EVASION_RE = re.compile("|".join(_REQUEST_PARTS), re.IGNORECASE)

SHORT_ESSAY_TOKEN_LIMIT = 150


def is_evasion_request(essay: str, user_request: str) -> bool:
    """Refuse explicit asks, and short drafts that are themselves the ask.

    Assignment rules often say “不得代寫”. Those rules are not scanned here,
    so a normal rubric still unlocks homework tips.
    """
    if user_request.strip() and EVASION_RE.search(user_request):
        return True
    if token_count(essay) < SHORT_ESSAY_TOKEN_LIMIT and ESSAY_EVASION_RE.search(essay):
        return True
    return False
