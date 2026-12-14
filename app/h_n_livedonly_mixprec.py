"""H-N-LIVEDONLY and H-N-MIXPREC post-pipeline headline rules.

Two separate product-default-on flags. Both evaluate independently against
emitted_base after the existing pipeline, including NOCUEMID if that
flag is on. Neither flag's output is an input to the other.
Placement and restore run after admission, cue detection, aggregation,
and existing NOCUEMID placement. They do not feed the written value
back into cues, AGG, or NOCUEMID, and they do not move the 40/70
band edges.

Flag AI_CHECK_H_N_LIVEDONLY: unset / 1/true/yes/on enables sole-LIVED
placement at 40; 0/false/no/off disables it. Product default is on.

Flag AI_CHECK_H_N_MIXPREC: unset / 1/true/yes/on enables restore to
pre-cue p_l0; 0/false/no/off disables it. Product default is on.
"""

from __future__ import annotations

import os
from collections.abc import Iterable

from app.h_n_nocuemid import is_finite_percent, is_ratable_emission
from app.l0_cues import CUE_L_LIVED

FLAG_H_N_LIVEDONLY = "AI_CHECK_H_N_LIVEDONLY"
FLAG_H_N_MIXPREC = "AI_CHECK_H_N_MIXPREC"
LIVEDONLY_PLACED_HEADLINE = 40.0
_TRUE = frozenset({"1", "true", "yes", "on"})
_FALSE = frozenset({"0", "false", "no", "off"})


def _flag_enabled(name: str, default: bool = False) -> bool:
    raw_flag = os.environ.get(name)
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


def livedonly_flag_enabled(default: bool = True) -> bool:
    return _flag_enabled(FLAG_H_N_LIVEDONLY, default=default)


def mixprec_flag_enabled(default: bool = True) -> bool:
    return _flag_enabled(FLAG_H_N_MIXPREC, default=default)


def _is_int_count(value: object, expected: int) -> bool:
    if isinstance(value, bool) or not isinstance(value, int):
        return False
    return value == expected


def _fired_cue_set(cues_fired: object) -> set[str] | None:
    if isinstance(cues_fired, (str, bytes)) or not isinstance(cues_fired, Iterable):
        return None
    fired: set[str] = set()
    for item in cues_fired:
        if not isinstance(item, str) or item == "":
            return None
        fired.add(item)
    return fired


def should_place_livedonly(
    *,
    flag_on: bool,
    ratable: bool,
    cues_enabled: object,
    H: object,
    cues_fired: object,
    emitted_base: object,
) -> bool:
    """True only when every LIVEDONLY admission condition holds.

    Comparison uses emitted_base, strictly < 40. The fired-cue set must
    be exactly {CUE_L_LIVED}. A stored diagnostic on a refusal is not
    admission.
    """
    if flag_on is not True:
        return False
    if ratable is not True:
        return False
    if cues_enabled is not True:
        return False
    if not _is_int_count(H, 0):
        return False
    if _fired_cue_set(cues_fired) != {CUE_L_LIVED}:
        return False
    if not is_finite_percent(emitted_base):
        return False
    return float(emitted_base) < 40.0


def should_restore_mixprec(
    *,
    flag_on: bool,
    ratable: bool,
    cues_enabled: object,
    H: object,
    L: object,
    p_l0: object,
    emitted_base: object,
) -> bool:
    """True only when every MIXPREC admission condition holds.

    Comparison uses emitted_base, strictly < 40, and pre-cue p_l0 >= 40.
    L must be exactly 1. This is not a sole-NAMED placement rule, and it
    is not a cancel-every-low-cue-downshift rule.
    """
    if flag_on is not True:
        return False
    if ratable is not True:
        return False
    if cues_enabled is not True:
        return False
    if not _is_int_count(H, 0):
        return False
    if not _is_int_count(L, 1):
        return False
    if not is_finite_percent(p_l0):
        return False
    if float(p_l0) < 40.0:
        return False
    if not is_finite_percent(emitted_base):
        return False
    return float(emitted_base) < 40.0


def resolve_sepflags_headline(
    *,
    livedonly_flag_on: bool,
    mixprec_flag_on: bool,
    ratable: bool,
    cues_enabled: object,
    H: object,
    L: object,
    cues_fired: object,
    p_l0: object,
    emitted_base: object,
) -> float | None:
    """Return the post-pipeline headline, or None if neither flag writes.

    Both predicates are evaluated independently against emitted_base.
    Neither flag's output is an input to the other. If both flags are
    on, both predicates match, and the candidates differ, prefer the
    MIXPREC restore to p_l0. If the candidates are the same, emit that
    value.
    """
    place = should_place_livedonly(
        flag_on=livedonly_flag_on,
        ratable=ratable,
        cues_enabled=cues_enabled,
        H=H,
        cues_fired=cues_fired,
        emitted_base=emitted_base,
    )
    restore = should_restore_mixprec(
        flag_on=mixprec_flag_on,
        ratable=ratable,
        cues_enabled=cues_enabled,
        H=H,
        L=L,
        p_l0=p_l0,
        emitted_base=emitted_base,
    )
    lived_candidate = LIVEDONLY_PLACED_HEADLINE if place else None
    mix_candidate = float(p_l0) if restore else None
    if lived_candidate is None and mix_candidate is None:
        return None
    if lived_candidate is None:
        return mix_candidate
    if mix_candidate is None:
        return lived_candidate
    if lived_candidate == mix_candidate:
        return lived_candidate
    return mix_candidate
