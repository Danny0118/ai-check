"""Default-on short-text low-confidence caution for student-visible scores.

Flag AI_CHECK_SHORT_TEXT_CAUTION: unset / 1/true/yes/on enables the primary caution;
0/false/no/off disables it. Product default is on (presentation/honesty ship default).

When the flag is on, the upload is ratable (HTTP 200, refusal null, finite
headline_percent), and admission length n_chars < 200, the student UI shows
the locked primary short-text caution at equal visual weight beside the still-
visible headline percent. Standing disclaimer remains unchanged.

n_chars reuses the ESSAY_TOO_SHORT admission length: len(essay.strip()) via
ratability_floor.stripped_len. SHORT_TEXT_CAUTION_MAX_CHARS = 200 is a priori;
it is not fitted from F_ACC-001 or residual lengths.
"""

from __future__ import annotations

from app.copy import (
    SHORT_TEXT_CAUTION_PRIMARY_EN,
    SHORT_TEXT_CAUTION_PRIMARY_ZH,
    SHORT_TEXT_CAUTION_SUPPORTING_EN,
    SHORT_TEXT_CAUTION_SUPPORTING_ZH,
)
from app.i18n import normalize_lang
from app.l0_path_b import flag_enabled
from app.ratability_floor import stripped_len

FLAG_SHORT_TEXT_CAUTION = "AI_CHECK_SHORT_TEXT_CAUTION"
SHORT_TEXT_CAUTION_MAX_CHARS = 200


def short_text_caution_flag_enabled(default: bool = True) -> bool:
    """Product default on: unset / empty leaves the caution visible; 0/false/no/off disables."""
    return flag_enabled(FLAG_SHORT_TEXT_CAUTION, default=default)


def admission_char_count(essay: str) -> int:
    """Same Unicode code-point length as ESSAY_TOO_SHORT admission."""
    return stripped_len(essay)


def should_show_short_text_caution(*, flag_on: bool, ratable: bool, n_chars: int) -> bool:
    return bool(flag_on) and bool(ratable) and int(n_chars) < SHORT_TEXT_CAUTION_MAX_CHARS


def short_text_caution_copy(ui_lang: str | None) -> dict[str, str]:
    """Locked primary + supporting lines for the primary cluster."""
    if normalize_lang(ui_lang) == "zh-Hant":
        return {
            "primary": SHORT_TEXT_CAUTION_PRIMARY_ZH,
            "supporting": SHORT_TEXT_CAUTION_SUPPORTING_ZH,
        }
    return {
        "primary": SHORT_TEXT_CAUTION_PRIMARY_EN,
        "supporting": SHORT_TEXT_CAUTION_SUPPORTING_EN,
    }


def short_text_caution_fields(
    *,
    flag_on: bool,
    ratable: bool,
    essay: str,
    ui_lang: str | None,
) -> dict[str, object]:
    """Payload fields for /api/score. Always includes the boolean for tests."""
    n_chars = admission_char_count(essay)
    show = should_show_short_text_caution(flag_on=flag_on, ratable=ratable, n_chars=n_chars)
    if not show:
        return {
            "short_text_caution": False,
            "short_text_caution_primary": None,
            "short_text_caution_supporting": None,
            "short_text_caution_n_chars": n_chars,
        }
    copy = short_text_caution_copy(ui_lang)
    return {
        "short_text_caution": True,
        "short_text_caution_primary": copy["primary"],
        "short_text_caution_supporting": copy["supporting"],
        "short_text_caution_n_chars": n_chars,
    }
