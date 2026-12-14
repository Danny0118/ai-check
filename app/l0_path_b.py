"""Path B combination and aggregation on top of an already-computed p_l0.

Flags: AI_CHECK_PATH_B_CUES and AI_CHECK_PATH_B_AGG.
A value of 1 / true / yes / on (any case) enables a flag. 0 / false / no / off
disables it. Unset or empty defaults to enabled (authorized-SHA default: both on).
Both off must leave the student-visible percent equal to p_l0.

Optional default-on flag AI_CHECK_AGG_FLOOR_H1_0L relaxes AGG-FLOOR-2H-0L so a
cue-on ratable path with H=1 and L=0 also floors to max(p_cues, 70). Unset /
empty defaults to on. 0 / false rolls back to H>=2 and L==0 only. Floor value
stays 70; CUE_STEP stays 10.

This module does not compute or invert F1–F6. Cue detection lives in app.l0_cues.
CUE_STEP is pre-registered at 10 and is not fitted to a 40−34.0 or 70−67.3 gap.
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass

from app.chunking import round_percent
from app.l0_cues import detect_cues

CUE_STEP = 10
FLAG_CUES = "AI_CHECK_PATH_B_CUES"
FLAG_AGG = "AI_CHECK_PATH_B_AGG"
FLAG_AGG_FLOOR_H1_0L = "AI_CHECK_AGG_FLOOR_H1_0L"
_TRUE = frozenset({"1", "true", "yes", "on"})
_FALSE = frozenset({"0", "false", "no", "off"})


def _clamp_percent(value: float) -> float:
    return max(0.0, min(100.0, value))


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


def cues_flag_enabled() -> bool:
    return flag_enabled(FLAG_CUES)


def agg_flag_enabled() -> bool:
    return flag_enabled(FLAG_AGG)


def floor_h1_0l_flag_enabled(default: bool = True) -> bool:
    """Default-on relaxation: ratable H=1 L=0 may also floor to 70."""
    return flag_enabled(FLAG_AGG_FLOOR_H1_0L, default=default)


@dataclass(frozen=True)
class CuePathBDebug:
    p_l0: float
    p_cues: float
    p_headline: float
    cues_fired: tuple[str, ...]
    H: int
    L: int
    delta: float
    agg_applied: bool
    cues_enabled: bool
    agg_enabled: bool

    def as_dict(self) -> dict[str, object]:
        payload = asdict(self)
        payload["cues_fired"] = list(self.cues_fired)
        return payload


def cue_delta(H: int, L: int) -> float:
    """Registered §7 delta from H and L. Does not read flags or p_l0."""
    h_eff = min(int(H), 3)
    l_eff = min(int(L), 3)
    if L >= 2:
        return -CUE_STEP * l_eff
    if L == 1:
        return CUE_STEP * h_eff - CUE_STEP
    return CUE_STEP * h_eff


def combine_path_b(
    p_l0: float,
    H: int,
    L: int,
    *,
    cues_enabled: bool,
    agg_enabled: bool,
    cues_fired: tuple[str, ...] = (),
    floor_h1_0l_enabled: bool | None = None,
) -> CuePathBDebug:
    """Apply §7 then §8 to a controlled p_l0 / H / L. Used by tests and apply_path_b."""
    planned = cue_delta(H, L)
    if cues_enabled is True:
        delta = planned
        p_cues = round_percent(_clamp_percent(float(p_l0) + delta))
    else:
        delta = 0.0
        p_cues = float(p_l0)

    h1_floor_on = (
        floor_h1_0l_flag_enabled()
        if floor_h1_0l_enabled is None
        else floor_h1_0l_enabled is True
    )
    # Existing AGG-FLOOR-2H-0L: H>=2 and L==0, unchanged when flag off or on.
    floor_h_ge2 = agg_enabled is True and H >= 2 and L == 0
    # Default-on H=1 relaxation: when flag on (product default), cues on, H==1, L==0.
    # Cue-layer off must not let this relaxation change the headline (§9.1 item 8).
    # Env 0/false rolls back to H>=2 L==0-only flooring.
    floor_h1 = (
        agg_enabled is True
        and h1_floor_on
        and cues_enabled is True
        and H == 1
        and L == 0
    )
    if floor_h_ge2 or floor_h1:
        p_headline = round_percent(max(p_cues, 70.0))
        agg_applied = True
    else:
        p_headline = p_cues
        agg_applied = False

    return CuePathBDebug(
        p_l0=float(p_l0),
        p_cues=p_cues,
        p_headline=p_headline,
        cues_fired=tuple(cues_fired),
        H=int(H),
        L=int(L),
        delta=float(delta),
        agg_applied=agg_applied,
        cues_enabled=cues_enabled is True,
        agg_enabled=agg_enabled is True,
    )


def apply_path_b(
    text: str,
    p_l0: float,
    *,
    cues_enabled: bool | None = None,
    agg_enabled: bool | None = None,
) -> CuePathBDebug:
    """Detect cues on the full string, then combine. Detector still runs if AGG is on."""
    if isinstance(p_l0, bool) or not isinstance(p_l0, (int, float)):
        raise TypeError("p_l0 must be a real number, not a boolean or other type")
    cues_on = cues_flag_enabled() if cues_enabled is None else cues_enabled is True
    agg_on = agg_flag_enabled() if agg_enabled is None else agg_enabled is True
    cues = detect_cues(text)
    return combine_path_b(
        float(p_l0),
        cues.H,
        cues.L,
        cues_enabled=cues_on,
        agg_enabled=agg_on,
        cues_fired=cues.cues_fired,
    )
