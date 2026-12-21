"""Wire tip signals into Check votes. ZERO_COST: this module never calls a network.

S comes from L0 (`local_heuristic_v0`). M comes from Lane A / Lane B readings the caller already has
(for example the `/api/score` response). F/W/C stay stubs, so without lane readings only S is measured
and the coverage gate yields `insufficient_signals` (DELTA-001 §1.3), never `low`. The Check label is
never merged with the legacy `headline_percent`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Union

from app.check_v2.schemas import Stability, Vote
from app.check_v2.stubs import score_C, score_F, score_W
from app.check_v2.synthesis import synthesize
from app.chunking import tokenize
from app.l0_heuristic import METHOD_ID as L0_METHOD_ID
from app.l0_heuristic import HeuristicScore, score_text

S_BANDS: tuple[tuple[float, int], ...] = ((65.0, 3), (50.0, 2), (35.0, 1))
M_BANDS: tuple[tuple[float, int], ...] = ((80.0, 3), (55.0, 2), (30.0, 1))
M_DISAGREE_POINTS = 30.0
_NOT_RUN_STATUSES = frozenset({"off", "skipped_short", "insufficient_evidence"})


def band_score(percent: float, bands: tuple[tuple[float, int], ...]) -> int:
    for threshold, score in bands:
        if percent >= threshold:
            return score
    return 0


def s_vote_from_l0(text: str, l0_score: HeuristicScore | None = None) -> tuple[Vote, Stability]:
    """l0_score, when given, must be score_text(text) for this same text; it is reused instead of scoring again."""
    if not tokenize(text):
        return Vote(id="S", score=0, status="missing", reasons=("l0:no_text",), method_ids=(L0_METHOD_ID,)), "low"
    result = score_text(text) if l0_score is None else l0_score
    score = band_score(result.percent, S_BANDS)
    reasons = [f"l0:percent={result.percent}", f"l0:confidence={result.confidence_label}"]
    # Short drafts swing widely, so S stays at 1 or below on low L0 confidence (FPR-first).
    if result.confidence_label == "low" and score > 1:
        score = 1
        reasons.append("l0:low_confidence_cap")
    stability: Stability = result.confidence_label if result.confidence_label in {"standard", "medium"} else "low"  # type: ignore[assignment]
    return Vote(id="S", score=score, status="ok", reasons=tuple(reasons), method_ids=(result.method_id,)), stability


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def reading_percent(raw: Mapping[str, object]) -> float | None:
    probability = _number(raw.get("ai_probability"))
    if probability is not None:
        return probability * 100.0 if 0.0 <= probability <= 1.0 else None
    note = _number(raw.get("percent_note"))
    if note is not None and 0.0 <= note <= 100.0:
        return note
    return None


def m_vote_from_readings(readings: Sequence[Mapping[str, object]]) -> Vote:
    if not readings:
        return Vote(id="M", score=0, status="missing", reasons=("m:no_lane_reading",))
    usable: list[tuple[str, float]] = []
    unusable: list[tuple[str, str]] = []
    method_ids: dict[str, None] = {}
    for raw in readings:
        provider = str(raw.get("provider") or "assist")
        status = str(raw.get("status") or "ok")
        method_ids[f"lane:{provider}"] = None
        percent = reading_percent(raw) if status == "ok" else None
        if percent is None:
            unusable.append((provider, status))
        else:
            usable.append((provider, percent))
    if not usable:
        status = "missing" if all(item_status in _NOT_RUN_STATUSES for _, item_status in unusable) else "error"
        reasons = tuple(f"m:unusable:{provider}:{item_status}" for provider, item_status in unusable)
        return Vote(id="M", score=0, status=status, reasons=reasons, method_ids=tuple(method_ids))  # type: ignore[arg-type]
    percents = [percent for _, percent in usable]
    mean = sum(percents) / len(percents)
    conflict = len(percents) >= 2 and max(percents) - min(percents) >= M_DISAGREE_POINTS
    reasons = [f"m:{provider}={percent:.1f}" for provider, percent in usable]
    if conflict:
        reasons.append("m:sources_disagree")
    reasons.extend(f"m:unusable:{provider}:{item_status}" for provider, item_status in unusable)
    return Vote(
        id="M",
        score=band_score(mean, M_BANDS),
        status="ok",
        reasons=tuple(reasons),
        method_ids=tuple(method_ids),
        conflict=conflict,
    )


LaneBSources = Union[Mapping[str, object], Sequence[Mapping[str, object]], None]


def _lane_a_readings(lane_a_result: Mapping[str, object] | None) -> list[Mapping[str, object]]:
    sources = (lane_a_result or {}).get("sources")
    if not isinstance(sources, list):
        return []
    return [raw for raw in sources if isinstance(raw, Mapping)]


def _lane_b_readings(lane_b_sources: LaneBSources) -> list[Mapping[str, object]]:
    if lane_b_sources is None:
        return []
    if isinstance(lane_b_sources, Mapping):
        return [lane_b_sources]
    return [raw for raw in lane_b_sources if isinstance(raw, Mapping)]


def _votes_and_stability(
    text: str,
    lane_a_result: Mapping[str, object] | None,
    lane_b_sources: LaneBSources,
    l0_score: HeuristicScore | None = None,
) -> tuple[list[Vote], Stability]:
    s_vote, stability = s_vote_from_l0(text, l0_score)
    readings = [*_lane_a_readings(lane_a_result), *_lane_b_readings(lane_b_sources)]
    votes = [
        score_F(text),
        score_W(text),
        s_vote,
        score_C(text),
        m_vote_from_readings(readings),
    ]
    return votes, stability


def build_check_votes(
    text: str,
    lane_a_result: Mapping[str, object] | None = None,
    lane_b_sources: LaneBSources = None,
) -> list[Vote]:
    """`lane_a_result` is a `run_lane_a` result; `lane_b_sources` is the Lane B check reading(s)."""
    return _votes_and_stability(text, lane_a_result, lane_b_sources)[0]


def run_check(
    text: str,
    lane_a_result: Mapping[str, object] | None = None,
    lane_b_sources: LaneBSources = None,
    *,
    l0_score: HeuristicScore | None = None,
) -> dict[str, object]:
    """Pass l0_score=score_text(text) only when the caller already scored this same text."""
    votes, stability = _votes_and_stability(text, lane_a_result, lane_b_sources, l0_score)
    return synthesize(votes, stability=stability).as_dict()
