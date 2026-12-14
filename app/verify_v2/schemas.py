"""Verify v0.1 schema (ENGSPEC-013 §4). Field names are disjoint from Check.

A factual claim gets exactly one of four states. Opinions are tagged 非事實主張 and ambiguous text stops;
neither is a fifth state and neither is charged as a verified claim. There is no overall credibility score.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

FourState = Literal["有支援", "有反證", "證據不足", "有爭議"]
ClaimLabel = Literal["有支援", "有反證", "證據不足", "有爭議", "非事實主張", "ambiguous_stop"]
SourceKind = Literal["official", "primary", "named_media", "community_post", "ai_answer", "unknown"]
ClaimConfidence = Literal["high", "mid", "low"]

FOUR_STATES: tuple[str, ...] = ("有支援", "有反證", "證據不足", "有爭議")
NON_FACTUAL = "非事實主張"
AMBIGUOUS_STOP = "ambiguous_stop"
CLAIM_LABELS: tuple[str, ...] = FOUR_STATES + (NON_FACTUAL, AMBIGUOUS_STOP)
SOURCE_KINDS: tuple[str, ...] = ("official", "primary", "named_media", "community_post", "ai_answer", "unknown")
DEFAULT_SOURCE_KIND: SourceKind = "unknown"
# A source of these kinds, or with no date, is listed but never settles a state (DELTA-001 §3 IR14-05).
NON_INDEPENDENT_KINDS: frozenset[str] = frozenset({"unknown", "community_post", "ai_answer"})
KIND_ALIASES: dict[str, SourceKind] = {"other": "unknown", "named": "named_media", "community": "community_post"}

VERIFY_SCHEMA = "ai-check-verify-v0.1-mve"
VERIFY_FETCH_MODE = "local_paste_only"
VERIFY_METHOD_IDS: tuple[str, ...] = ("verify_rules_v0_1", "no_model")
# Added only after a successful optional loopback L1 faithfulness call (ENGSPEC-017 §4.3).
VERIFY_L1_FAITHFULNESS_METHOD = "verify_l1_faithfulness_v0"
VERIFY_CANNOT_DO: tuple[str, ...] = (
    "no_web_search",
    "not_legal_verification",
    "no_overall_credibility_score",
    "not_ai_detection",
    "single_community_or_ai_answer_not_independent",
)

VERIFY_REPORT_KEYS: frozenset[str] = frozenset(
    {
        "verify_schema",
        "verify_fetch_mode",
        "claims",
        "verify_sources",
        "verify_label_counts",
        "verify_cannot_do",
        "verify_method_ids",
        "verify_is_adjudication",
        "verify_judge",
    }
)

VerifyJudgeStatus = Literal["off", "ok", "fail_closed", "insufficient"]
VERIFY_JUDGE_STATUSES: tuple[str, ...] = ("off", "ok", "fail_closed", "insufficient")
# Rules-path labels a failed optional judge must keep (IR-017-02). Not a separate fail-safe state.
RETAIN_ON_JUDGE_FAILURE: frozenset[str] = frozenset(
    {"有支援", "有反證", "有爭議", NON_FACTUAL, AMBIGUOUS_STOP}
)


def verify_judge_off() -> dict[str, object]:
    """No L1 judge ran. Does not add a default judge method id."""
    return {"used": False, "method_id": None, "status": "off"}


def apply_judge_failure(rules_label: str, judge_proposal: object = None) -> str:
    """Failed / ungrounded judge: do not introduce or upgrade 有支援, and do not write 0.

    Pre-settled 有支援 / 有反證 / 有爭議 stay. 非事實主張 and ambiguous_stop stay.
    Otherwise the statement is 證據不足. `judge_proposal` (including 有支援 and 0) is not stored.
    """
    if judge_proposal is not None and rules_label not in RETAIN_ON_JUDGE_FAILURE:
        return "證據不足"
    if rules_label in RETAIN_ON_JUDGE_FAILURE:
        return rules_label
    return "證據不足"


@dataclass(frozen=True)
class UserSource:
    source_id: str
    text: str
    kind: SourceKind = DEFAULT_SOURCE_KIND
    date: str = ""
    url: str = ""


def normalize_kind(kind: str) -> SourceKind:
    """Map legacy aliases onto SOURCE_KINDS; any other value is rejected."""
    normalized = KIND_ALIASES.get(kind, kind)
    if normalized not in SOURCE_KINDS:
        raise ValueError(f"unknown source kind {kind!r}")
    return normalized  # type: ignore[return-value]


@dataclass(frozen=True)
class SourceRef:
    source_id: str
    mapping: str
    date: str
    kind: str

    def as_dict(self) -> dict[str, str]:
        return {"source_id": self.source_id, "mapping": self.mapping, "date": self.date, "kind": self.kind}


@dataclass(frozen=True)
class ClaimItem:
    claim_id: str
    text: str
    label: ClaimLabel
    claim_confidence: ClaimConfidence | None
    supports: tuple[SourceRef, ...] = ()
    counters: tuple[SourceRef, ...] = ()
    reasons: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.label not in CLAIM_LABELS:
            raise ValueError(f"unknown claim label {self.label!r}")
        if self.label in (NON_FACTUAL, AMBIGUOUS_STOP) and self.claim_confidence is not None:
            raise ValueError("only four-state claims carry a confidence")

    @property
    def is_four_state(self) -> bool:
        return self.label in FOUR_STATES

    def as_dict(self) -> dict[str, object]:
        return {
            "claim_id": self.claim_id,
            "text": self.text,
            "label": self.label,
            "claim_confidence": self.claim_confidence,
            "supports": [ref.as_dict() for ref in self.supports],
            "counters": [ref.as_dict() for ref in self.counters],
            "reasons": list(self.reasons),
        }
