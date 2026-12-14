"""Pure Check v0.1 vote synthesis (ENGSPEC-013 §3.3 as amended by DELTA-001 §1.3). FPR-first; no I/O.

A vote is measured iff `status == ok`. Coverage is sufficient iff at least 3 of F/W/S/C/M are measured,
F or W is measured, and S or C is measured (DELTA-001 §1.2).

Order of rules (DELTA-001 §1.3):
1. Compute votes and coverage. M contributes at most W+F, so with W+F=0 M adds nothing.
2. A measured W=3 (named family) labels `high`, regardless of coverage or band-down; confidence is capped
   at mid when coverage is insufficient. Stop. Still a risk band, not proof.
3. Insufficient coverage labels `insufficient_signals` with low confidence. Stop. Never `low` here.
4. Sum band: <=3 low; 4..7 mid_uncertain; >=8 with two contributing votes >=2 high (else mid_uncertain).
   F>=2 with S+C<=1 caps at mid_uncertain and notes processing traces that cannot settle AI authorship.
5. Any vote that is not measured moves the band down one step; `low` stays `low`.
6. Conflict between votes lowers `confidence` only; it never raises the band.

Invariant (IR14-04): with W=F=0, M contributes 0 and S+C <= 6 < 8, so S/C alone can never reach `high`.
"""

from __future__ import annotations

from collections.abc import Iterable

from app.check_v2.schemas import (
    CANNOT_DO_BASE,
    CANNOT_DO_PARTIAL,
    CHECK_LABELS,
    CONFIDENCE_LEVELS,
    INSUFFICIENT_SIGNALS,
    STABILITY_LEVELS,
    SYNTHESIS_METHOD_ID,
    VOTE_IDS,
    CheckConfidence,
    CheckLabel,
    CheckReport,
    Stability,
    Vote,
    VoteError,
)

CONFLICT_SPREAD = 2
MIN_MEASURED_VOTES = 3


def _step(levels: tuple[str, ...], value: str, delta: int) -> str:
    index = max(0, min(len(levels) - 1, levels.index(value) + delta))
    return levels[index]


def _cap(levels: tuple[str, ...], value: str, ceiling: str) -> str:
    return levels[min(levels.index(value), levels.index(ceiling))]


def _complete(votes: Iterable[Vote]) -> dict[str, Vote]:
    by_id: dict[str, Vote] = {}
    for vote in votes:
        if vote.id in by_id:
            raise VoteError(f"duplicate vote {vote.id}")
        by_id[vote.id] = vote
    for vote_id in VOTE_IDS:
        if vote_id not in by_id:
            by_id[vote_id] = Vote(id=vote_id, score=0, status="missing", reasons=("missing:not_supplied",))
    return by_id


def _coverage(by_id: dict[str, Vote]) -> tuple[tuple[str, ...], bool]:
    measured = tuple(vote_id for vote_id in VOTE_IDS if by_id[vote_id].status == "ok")
    sufficient = (
        len(measured) >= MIN_MEASURED_VOTES
        and ("F" in measured or "W" in measured)
        and ("S" in measured or "C" in measured)
    )
    return measured, sufficient


def _sum_band(total: int, strong_votes: int) -> CheckLabel:
    if total <= 3:
        return "low"
    if total <= 7:
        return "mid_uncertain"
    return "high" if strong_votes >= 2 else "mid_uncertain"


def _confidence(by_id: dict[str, Vote], not_ok: list[str], stability: Stability) -> tuple[CheckConfidence, bool]:
    ok_ids = [vote_id for vote_id in VOTE_IDS if by_id[vote_id].status == "ok"]
    if len(ok_ids) == len(VOTE_IDS):
        level: str = "high"
    elif len(ok_ids) >= 2:
        level = "mid"
    else:
        level = "low"
    if not_ok:
        level = _cap(CONFIDENCE_LEVELS, level, "mid")
    # W=0 means no named family was found; that absence is not counter-evidence.
    spread_scores = [by_id[vote_id].score for vote_id in ("F", "S", "C", "M") if by_id[vote_id].status == "ok"]
    conflict = any(vote.conflict for vote in by_id.values()) or (
        len(spread_scores) >= 2 and max(spread_scores) - min(spread_scores) >= CONFLICT_SPREAD
    )
    if conflict:
        level = _step(CONFIDENCE_LEVELS, level, -1)
    if stability == "low":
        level = "low"
    elif stability == "medium":
        level = _cap(CONFIDENCE_LEVELS, level, "mid")
    return level, conflict  # type: ignore[return-value]


def synthesize(votes: Iterable[Vote], *, stability: Stability = "standard") -> CheckReport:
    if stability not in STABILITY_LEVELS:
        raise VoteError(f"unknown stability {stability!r}")
    by_id = _complete(votes)
    effective = {vote_id: by_id[vote_id].effective for vote_id in VOTE_IDS}
    notes: list[str] = []

    w_plus_f = effective["W"] + effective["F"]
    m_contribution = min(effective["M"], w_plus_f)
    if effective["M"] > m_contribution:
        notes.append("m_capped_by_w_plus_f")
    contributions = {**effective, "M": m_contribution}
    total = sum(contributions.values())
    strong_votes = sum(1 for value in contributions.values() if value >= 2)
    measured, sufficient = _coverage(by_id)
    not_ok = [vote_id for vote_id in VOTE_IDS if vote_id not in measured]

    label: str
    confidence: str
    # DELTA-001 §1.3 step 2 / IR14-03: a measured named-family W hit is the strongest evidence class, so it
    # takes precedence over the coverage gate and missing-data band-down; still a risk band, never proof
    # (never 已證實).
    if by_id["W"].status == "ok" and by_id["W"].score == 3:
        label = "high"
        notes.append("w_family_high_like")
        notes.append(f"w_family:{by_id['W'].family}")
        confidence, conflict = _confidence(by_id, not_ok, stability)
        if conflict:
            notes.append("conflict_lowers_confidence")
        if not sufficient:
            confidence = _cap(CONFIDENCE_LEVELS, confidence, "mid")
    elif not sufficient:
        # DELTA-001 §1.3 step 3: never `low` here; too few measured votes is not evidence of low risk.
        label = INSUFFICIENT_SIGNALS
        confidence = "low"
        notes.append("insufficient_signals_coverage_gate")
    else:
        label = _sum_band(total, strong_votes)
        if effective["F"] >= 2 and effective["S"] + effective["C"] <= 1:
            label = _cap(CHECK_LABELS, label, "mid_uncertain")
            notes.append("processing_traces_cannot_determine_ai")
        if not_ok:
            label = _step(CHECK_LABELS, label, -1)
            notes.append("band_down_missing_data")
        confidence, conflict = _confidence(by_id, not_ok, stability)
        if conflict:
            notes.append("conflict_lowers_confidence")

    stub_votes = tuple(vote_id for vote_id in VOTE_IDS if by_id[vote_id].status == "stub")
    missing_votes = tuple(vote_id for vote_id in VOTE_IDS if by_id[vote_id].status in {"missing", "error"})
    cannot_do = CANNOT_DO_BASE + ((CANNOT_DO_PARTIAL,) if not_ok else ())
    method_ids: list[str] = [SYNTHESIS_METHOD_ID]
    for vote_id in VOTE_IDS:
        for method_id in by_id[vote_id].method_ids:
            if method_id not in method_ids:
                method_ids.append(method_id)

    return CheckReport(
        check_overall_label=label,  # type: ignore[arg-type]
        votes=tuple(by_id[vote_id] for vote_id in VOTE_IDS),
        confidence=confidence,  # type: ignore[arg-type]
        cannot_do=cannot_do,
        stability=stability,
        method_ids=tuple(method_ids),
        check_notes=tuple(notes),
        stub_votes=stub_votes,
        missing_votes=missing_votes,
        sum_effective=total,
        coverage_measured=measured,
        coverage_sufficient=sufficient,
    )
