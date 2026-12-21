"""Headline score is always L0. Lane A and Lane B are attached beside it, never averaged in."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from app.copy import DISCLAIMER_VERSION, SCHEMA
from app.l0_heuristic import HeuristicScore, score_text
from app.l0_path_b import CuePathBDebug
from app.l2_byok import ProviderSpec

Preference = Literal["auto", "L0", "L1", "L2", "openai", "anthropic", "google", "nvidia"]


@dataclass
class LadderInput:
    essay: str
    preference: Preference
    l1_model_path: str = ""
    l1_endpoint: str = ""
    l1_model_name: str = ""
    l2_api_key: str = ""
    l2_base_url: str = ""
    l2_model: str = ""
    l2_opt_in: bool = False
    providers: ProviderSpec = field(default_factory=ProviderSpec)


@dataclass
class LevelRun:
    percent: float
    method_id: str
    quality_level: str
    chunk_count: int


@dataclass
class LadderOutcome:
    percent: float
    method_id: str
    quality_level: str
    secondary_methods: list[dict[str, object]] = field(default_factory=list)
    confidence_label: str = "low"
    confidence_band: int = 25
    aggregation_rule: str = ""
    chunk_count: int = 1
    notes: list[str] = field(default_factory=list)
    cost_mode: str = "ZERO_COST"
    path_b: CuePathBDebug | None = None
    # The L0 result this outcome was built from, kept so a later step on the same essay can reuse it.
    # Not part of export().
    l0_score: HeuristicScore | None = None

    def export(self) -> dict[str, object]:
        return {
            "schema": SCHEMA,
            "independent_ai_risk_percent": self.percent,
            "method_id": self.method_id,
            "quality_level": self.quality_level,
            "is_school_detector": False,
            "is_misconduct_determination": False,
            "safe_to_submit_claim": False,
            "is_adjudication": False,
            "disclaimer_version": DISCLAIMER_VERSION,
            "secondary_methods": self.secondary_methods,
            "confidence_label": self.confidence_label,
            "confidence_band": self.confidence_band,
            "aggregation_rule": self.aggregation_rule,
            "chunk_count": self.chunk_count,
            "cost_mode": self.cost_mode,
            "notes": list(self.notes),
        }


def _run_l0(scored: HeuristicScore) -> LevelRun:
    return LevelRun(scored.percent, scored.method_id, "L0", scored.chunk_count)


def _secondary(run: LevelRun) -> dict[str, object]:
    return {
        "method_id": run.method_id,
        "quality_level": run.quality_level,
        "independent_ai_risk_percent": run.percent,
    }


def _finish(
    primary: LevelRun, secondaries: list[LevelRun], base_notes: list[str], heuristic: HeuristicScore
) -> LadderOutcome:
    if primary.quality_level == "L2":
        cost_mode = "USER_BYOK"
    elif primary.quality_level == "L1":
        cost_mode = "ZERO_COST_LOCAL_MODEL"
    else:
        cost_mode = "ZERO_COST"
    quality = "ensemble" if secondaries else primary.quality_level
    method = f"ensemble:{primary.method_id}" if secondaries else primary.method_id
    return LadderOutcome(
        percent=primary.percent,
        method_id=method,
        quality_level=quality,
        secondary_methods=[_secondary(item) for item in secondaries],
        confidence_label=heuristic.confidence_label,
        confidence_band=heuristic.confidence_band,
        aggregation_rule=heuristic.aggregation_rule,
        chunk_count=primary.chunk_count,
        notes=base_notes,
        cost_mode=cost_mode,
        path_b=heuristic.path_b,
        l0_score=heuristic,
    )


def run_ladder(spec: LadderInput, caller: object) -> LadderOutcome:
    del caller
    # L0 is deterministic for a given essay, so score it once and reuse the result for the confidence fields.
    scored = score_text(spec.essay)
    return _finish(_run_l0(scored), [], [], scored)
