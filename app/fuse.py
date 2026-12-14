"""Pure F-WEIGHTED headline fuse (ENGSPEC-007 / AI-CHECK-IMPL-007).

Soft PASS here is engineering Soft PASS only — not product Soft PASS.
No HTTP, providers, or paid APIs.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

# Matches app.decision.DISAGREE = 0.30 on the probability scale → 30 percentage points.
DELTA_PP = 30
W_L0 = 0.1
EXTERNAL_MASS = 0.9
FUSE_RULE_ID = "weighted"

Role = Literal["l0", "lane_a", "assist", "check_v2"]
_ROLES: tuple[str, ...] = ("l0", "lane_a", "assist", "check_v2")
_PERCENT_SCALE_ROLES: tuple[str, ...] = ("l0", "check_v2")


@dataclass(frozen=True)
class FuseComponent:
    id: str
    role: Role
    percent: float | None
    status: str = "ok"
    selected: bool = True


def _as_component(value: FuseComponent | dict[str, Any] | float) -> FuseComponent:
    if isinstance(value, FuseComponent):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return FuseComponent(id="l0", role="l0", percent=float(value), status="ok")
    if isinstance(value, dict):
        percent = value.get("percent", value.get("ai_probability"))
        if isinstance(percent, (int, float)) and not isinstance(percent, bool):
            percent_f: float | None = float(percent)
        else:
            percent_f = None
        role = value.get("role", "lane_a")
        if role not in _ROLES:
            role = "lane_a"
        return FuseComponent(
            id=str(value.get("id") or value.get("provider") or role),
            role=role,  # type: ignore[arg-type]
            percent=percent_f,
            status=str(value.get("status") or "ok"),
            selected=bool(value.get("selected", True)),
        )
    raise TypeError("unsupported fuse component")


def normalize_percent(value: object, *, scale_unit_interval: bool = True) -> float | None:
    """Return a percent in [0, 100], or None if not usable.

    When ``scale_unit_interval`` is true, values in [0, 1] are treated as
    probabilities and scaled ×100. L0 already uses a percent scale, so callers
    pass ``scale_unit_interval=False`` for that role (keeps 1 → 1%, not 100%).
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if scale_unit_interval and 0.0 <= number <= 1.0:
        number *= 100.0
    if 0.0 <= number <= 100.0:
        return number
    return None


def is_usable(component: FuseComponent | dict[str, Any]) -> bool:
    """Usable iff a numeric AI percent in [0, 100] can be recovered (ES7-IR-01)."""
    return usable_percent(component) is not None


def usable_percent(component: FuseComponent | dict[str, Any] | float) -> float | None:
    item = _as_component(component)
    # L0 and check_v2 (band map 25/55/85) are percent-scale; lane_a / assist may be probability in [0, 1].
    scale = item.role not in _PERCENT_SCALE_ROLES
    return normalize_percent(item.percent, scale_unit_interval=scale)


def classify_selected_failures(
    components: list[FuseComponent | dict[str, Any]],
) -> list[dict[str, object]]:
    """Selected components without a usable percent → fail entries (H2 / ES7-IR-01)."""
    failures: list[dict[str, object]] = []
    for raw in components:
        item = _as_component(raw)
        if item.role == "l0":
            continue
        if not item.selected:
            continue
        if is_usable(item):
            continue
        failures.append(
            {
                "id": item.id,
                "role": item.role,
                "status": item.status,
                "reason": "non_usable_percent",
            }
        )
    return failures


def _weighted_headline(l0_percent: float, external_percents: list[float]) -> int:
    mean_e = sum(external_percents) / len(external_percents)
    return int(round(W_L0 * l0_percent + EXTERNAL_MASS * mean_e))


def _weights(l0_id: str, externals: list[FuseComponent]) -> dict[str, float]:
    k = len(externals)
    per = EXTERNAL_MASS / k
    out: dict[str, float] = {l0_id: W_L0}
    for item in externals:
        out[item.id] = per
    return out


def compute_headline(
    l0: FuseComponent | dict[str, Any] | float,
    externals: list[FuseComponent | dict[str, Any]],
    lane_a_usable: list[FuseComponent | dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """F-WEIGHTED headline + severe-gap pro_override (H1, H3).

    When ``lane_a_usable`` is omitted, usable Lane A components are taken from
    ``externals`` with ``role == "lane_a"``.
    """
    l0_comp = _as_component(l0)
    l0_percent = usable_percent(l0_comp)
    if l0_percent is None:
        return {
            "headline_mode": "fail",
            "headline_percent": None,
            "fuse_rule_id": None,
            "weights": {},
            "conflict": {"severe": False, "gap_pp": 0.0, "components": []},
            "headline_percent_weighted": None,
        }

    usable_externals: list[tuple[FuseComponent, float]] = []
    for raw in externals:
        item = _as_component(raw)
        percent = usable_percent(item)
        if percent is None:
            continue
        usable_externals.append((item, percent))

    if not usable_externals:
        return {
            "headline_mode": "l0_only",
            "headline_percent": l0_percent,
            "fuse_rule_id": None,
            "weights": {},
            "conflict": {
                "severe": False,
                "gap_pp": 0.0,
                "components": [{"id": l0_comp.id, "role": "l0", "percent": l0_percent}],
            },
            "headline_percent_weighted": None,
        }

    ext_comps = [item for item, _ in usable_externals]
    ext_percents = [percent for _, percent in usable_externals]
    pool = [l0_percent, *ext_percents]
    gap_pp = max(pool) - min(pool)
    severe = gap_pp >= DELTA_PP
    weights = _weights(l0_comp.id, ext_comps)
    weighted_percent = _weighted_headline(l0_percent, ext_percents)

    conflict_components = [
        {"id": l0_comp.id, "role": "l0", "percent": l0_percent},
        *[
            {"id": item.id, "role": item.role, "percent": percent}
            for item, percent in usable_externals
        ],
    ]
    conflict = {
        "severe": severe,
        "gap_pp": gap_pp,
        "components": conflict_components,
    }

    if lane_a_usable is None:
        a_usable_percents = [
            percent for item, percent in usable_externals if item.role == "lane_a"
        ]
    else:
        a_usable_percents = []
        for raw in lane_a_usable:
            percent = usable_percent(raw)
            if percent is not None:
                a_usable_percents.append(percent)

    if severe and a_usable_percents:
        override = int(round(sum(a_usable_percents) / len(a_usable_percents)))
        return {
            "headline_mode": "pro_override",
            "headline_percent": override,
            "fuse_rule_id": FUSE_RULE_ID,
            "weights": weights,
            "conflict": conflict,
            "headline_percent_weighted": weighted_percent,
        }

    return {
        "headline_mode": "weighted",
        "headline_percent": weighted_percent,
        "fuse_rule_id": FUSE_RULE_ID,
        "weights": weights,
        "conflict": conflict,
        "headline_percent_weighted": None,
    }
