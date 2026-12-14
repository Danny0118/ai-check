"""H-N-NOCUEMID mid-band placement for ratable no-cue headlines.

Flag AI_CHECK_H_N_NOCUEMID: unset / 1/true/yes/on enables placement;
0/false/no/off disables it. Product default is on.
Placement runs after admission, cue detection, and aggregation. It does not
feed 40 back into cues or AGG, and it does not move the 40/70 band edges.
"""

from __future__ import annotations

import math
import os

FLAG_H_N_NOCUEMID = "AI_CHECK_H_N_NOCUEMID"
PLACED_HEADLINE = 40.0
_TRUE = frozenset({"1", "true", "yes", "on"})
_FALSE = frozenset({"0", "false", "no", "off"})


def nocuemid_flag_enabled(default: bool = True) -> bool:
    raw_flag = os.environ.get(FLAG_H_N_NOCUEMID)
    if raw_flag is None:
        return default
    text_flag = raw_flag.strip().lower()
    if text_flag == "":
        return default
    if text_flag in _TRUE:
        return True
    if text_flag in _FALSE:
        return False
    return default


def is_finite_percent(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value))


def is_ratable_emission(refusal: object, headline: object) -> bool:
    """Ratable means a successful numeric student-visible headline.

    HTTP 200 is the caller's responsibility. Refusal must be null, and
    headline_percent must be a finite number (not bool / NaN / Inf / missing).
    """
    if refusal is not None:
        return False
    if not isinstance(headline, dict):
        return False
    return is_finite_percent(headline.get("headline_percent"))


def _is_zero_count(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, int):
        return False
    return value == 0


def should_place_nocuemid(
    *,
    flag_on: bool,
    ratable: bool,
    cues_enabled: object,
    H: object,
    L: object,
    pre_headline: object,
) -> bool:
    """True only when every §5.3 admission condition holds.

    Comparison uses the pre-placement aggregate, strictly < 40.
    A stored diagnostic on a refusal is not admission.
    """
    if flag_on is not True:
        return False
    if ratable is not True:
        return False
    if cues_enabled is not True:
        return False
    if not _is_zero_count(H) or not _is_zero_count(L):
        return False
    if not is_finite_percent(pre_headline):
        return False
    return float(pre_headline) < 40.0
