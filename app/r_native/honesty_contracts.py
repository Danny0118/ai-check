"""Paste-text honesty field contract (slice4).

Strips alias keys that would present a raw score as an AI percent,
probability, or band. Does not add product copy. ``headline_band`` stays
null; this module does not invent calibration cutpoints.
"""

from __future__ import annotations

import math

FORBIDDEN_ALIAS_KEYS = frozenset(
    {
        "ai_percent_from_raw",
        "ai_probability_from_raw",
        "probability",
        "percent",
        "band",
        "honesty_copy",
    }
)


def forbidden_alias_keys(row: dict[str, object]) -> list[str]:
    """Return alias keys present on one mapping. Does not recurse."""
    return sorted(key for key in row if key in FORBIDDEN_ALIAS_KEYS)


def _is_finite_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value))


def _strip_aliases(row: dict[str, object]) -> None:
    for key in forbidden_alias_keys(row):
        del row[key]


def apply_paste_honesty(body: dict[str, object]) -> dict[str, object]:
    """Force the slice4 null contract on a paste-text envelope.

    Scored ``lane_a.raw_score`` may stay a finite number. Every other
    probability, percent, and headline band on this envelope is null.
    Headline status stays HOLD while the band is null.
    """
    _strip_aliases(body)
    body["tip_fuse_applied"] = False
    body["applies_tip_h2_binoculars_whole_fail"] = False
    lane_a = body.get("lane_a")
    if isinstance(lane_a, dict):
        _strip_aliases(lane_a)
        if not _is_finite_number(lane_a.get("raw_score")):
            lane_a["raw_score"] = None
        lane_a["ai_percent"] = None
        lane_a["ai_probability"] = None
        lane_a["tip_fuse_applied"] = False
        lane_a["applies_tip_h2_binoculars_whole_fail"] = False
    headline = body.get("headline")
    if isinstance(headline, dict):
        _strip_aliases(headline)
        headline["headline_band"] = None
        headline["hk_zh_hant_cal"] = None
        headline["result_status"] = "HOLD"
        headline["ai_percent"] = None
        headline["ai_probability"] = None
        headline["claims_ai_probability"] = False
    return body
