"""Check v0.1 report schema (ENGSPEC-013 §3.4, amended by DELTA-001 §1). Field names are disjoint from Verify.

Votes F/W/S/C/M score 0..3. A vote is measured iff its status is `ok`; `stub`, `missing` and `error`
contribute nothing (a stub's 0 is not evidence of 0).
`check_overall_label` is one of `insufficient_signals`, `low`, `mid_uncertain`, `high`. The last three are
risk bands, never proof of authorship. `insufficient_signals` is not a band and is never ordered below `low`:
it means the coverage gate failed, not that risk is low. `coverage` reports which votes were measured and
whether coverage is sufficient.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

VoteId = Literal["F", "W", "S", "C", "M"]
VoteStatus = Literal["ok", "missing", "stub", "error"]
CheckLabel = Literal["insufficient_signals", "low", "mid_uncertain", "high"]
CheckConfidence = Literal["high", "mid", "low"]
Stability = Literal["standard", "medium", "low"]

VOTE_IDS: tuple[VoteId, ...] = ("F", "W", "S", "C", "M")
VOTE_STATUSES: frozenset[str] = frozenset({"ok", "missing", "stub", "error"})
INSUFFICIENT_SIGNALS = "insufficient_signals"
# Band ordering for step/cap/floor. `insufficient_signals` is not a band, so it is deliberately absent here.
CHECK_LABELS: tuple[CheckLabel, ...] = ("low", "mid_uncertain", "high")
CHECK_OUTPUT_LABELS: frozenset[str] = frozenset({INSUFFICIENT_SIGNALS, *CHECK_LABELS})
CONFIDENCE_LEVELS: tuple[CheckConfidence, ...] = ("low", "mid", "high")
STABILITY_LEVELS: frozenset[str] = frozenset({"standard", "medium", "low"})

CHECK_SCHEMA = "ai-check-check-v2-mve"
CHECK_PHASE = "experimental_partial_signals"
SYNTHESIS_METHOD_ID = "check_v2_synthesis_v0_1"

CANNOT_DO_BASE: tuple[str, ...] = (
    "no_legal_proof",
    "no_authorship_proof",
    "no_all_watermark_guarantee",
    "not_school_adjudication",
    "no_single_api_truth",
)
CANNOT_DO_PARTIAL = "not_full_check_coverage"

FORBIDDEN_CLAIM_FRAGMENTS: tuple[str, ...] = ("已證實", "已证实", "證實係ai", "proven ai", "proven to be ai", "confirmed ai")

CHECK_REPORT_KEYS: frozenset[str] = frozenset(
    {
        "check_schema",
        "check_phase",
        "check_overall_label",
        "votes",
        "confidence",
        "cannot_do",
        "stability",
        "method_ids",
        "check_notes",
        "coverage",
        "check_coverage",
        "check_is_adjudication",
    }
)


class VoteError(ValueError):
    pass


def contains_forbidden_claim(text: str) -> bool:
    folded = text.casefold().replace(" ", "")
    return any(fragment.replace(" ", "") in folded for fragment in FORBIDDEN_CLAIM_FRAGMENTS)


@dataclass(frozen=True)
class Vote:
    id: VoteId
    score: int
    status: VoteStatus
    reasons: tuple[str, ...] = ()
    method_ids: tuple[str, ...] = ()
    family: str | None = None
    conflict: bool = False

    def __post_init__(self) -> None:
        if self.id not in VOTE_IDS:
            raise VoteError(f"unknown vote id {self.id!r}")
        if isinstance(self.score, bool) or not isinstance(self.score, int) or not 0 <= self.score <= 3:
            raise VoteError("score must be an int in 0..3")
        if self.status not in VOTE_STATUSES:
            raise VoteError(f"unknown vote status {self.status!r}")
        if self.status != "ok" and self.score != 0:
            raise VoteError("a vote that is not ok must score 0")
        if self.family is not None and self.id != "W":
            raise VoteError("only W names a watermark family")
        if self.id == "W" and self.status == "ok" and self.score > 0 and not (self.family or "").strip():
            raise VoteError("a W hit must name the watermark family")
        if any(contains_forbidden_claim(text) for text in (*self.reasons, self.family or "")):
            raise VoteError("vote text must not claim proven AI authorship")

    @property
    def effective(self) -> int:
        return self.score if self.status == "ok" else 0

    def as_dict(self) -> dict[str, object]:
        out: dict[str, object] = {
            "id": self.id,
            "score": self.score,
            "reasons": list(self.reasons),
            "status": self.status,
            "method_ids": list(self.method_ids),
            "conflict": self.conflict,
        }
        if self.family is not None:
            out["family"] = self.family
        return out


@dataclass(frozen=True)
class CheckReport:
    check_overall_label: CheckLabel
    votes: tuple[Vote, ...]
    confidence: CheckConfidence
    cannot_do: tuple[str, ...]
    stability: Stability
    method_ids: tuple[str, ...]
    check_notes: tuple[str, ...] = ()
    stub_votes: tuple[str, ...] = ()
    missing_votes: tuple[str, ...] = ()
    sum_effective: int = 0
    coverage_measured: tuple[str, ...] = ()
    coverage_sufficient: bool = False

    def as_dict(self) -> dict[str, object]:
        return {
            "check_schema": CHECK_SCHEMA,
            "check_phase": CHECK_PHASE,
            "check_overall_label": self.check_overall_label,
            "votes": [vote.as_dict() for vote in self.votes],
            "confidence": self.confidence,
            "cannot_do": list(self.cannot_do),
            "stability": self.stability,
            "method_ids": list(self.method_ids),
            "check_notes": list(self.check_notes),
            "coverage": {"measured": list(self.coverage_measured), "sufficient": self.coverage_sufficient},
            "check_coverage": {
                "full_coverage": not self.stub_votes and not self.missing_votes,
                "stub_votes": list(self.stub_votes),
                "missing_votes": list(self.missing_votes),
                "sum_effective": self.sum_effective,
            },
            "check_is_adjudication": False,
        }
