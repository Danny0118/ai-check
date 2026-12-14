"""Lane B: one explainer. Its notes never replace the L0 percent or a Lane A result."""

from __future__ import annotations

from dataclasses import dataclass

from app.l1_local import explain_l1
from app.l2_byok import L2Closed, collect_targets, explain_target
from app.providers import ChatCaller

NAMED = frozenset({"L1", "L2", "openai", "anthropic", "google", "nvidia"})


def lane_b_requested(preference: str, enabled: bool) -> bool:
    if preference in NAMED:
        return True
    return preference == "auto" and enabled


@dataclass
class LaneBOutcome:
    enabled: bool
    status: str
    is_adjudication: bool
    method_id: str
    notes: list[str]

    def export(self) -> dict[str, object]:
        return {
            "enabled": self.enabled,
            "status": self.status,
            "is_adjudication": False,
            "method_id": self.method_id,
            "notes": list(self.notes),
        }


def lane_b_off() -> LaneBOutcome:
    return LaneBOutcome(False, "off", False, "", [])


def run_lane_b(
    essay: str,
    *,
    preference: str,
    enabled: bool,
    l1_model_path: str,
    l1_endpoint: str,
    l1_model_name: str,
    l1_api_key: str = "",
    l2_api_key: str,
    l2_base_url: str,
    l2_model: str,
    l2_opt_in: bool,
    providers: object,
    caller: ChatCaller,
) -> LaneBOutcome:
    if not lane_b_requested(preference, enabled):
        return lane_b_off()
    if preference == "L1":
        notes, method = explain_l1(
            essay,
            endpoint=l1_endpoint,
            model_name=l1_model_name,
            api_key=l1_api_key,
            caller=caller,
        )
        return LaneBOutcome(True, "ok", False, method, notes)
    targets = collect_targets(
        providers,  # type: ignore[arg-type]
        legacy_key=l2_api_key,
        legacy_url=l2_base_url,
        legacy_model=l2_model,
        legacy_opt=preference == "L2" or l2_opt_in,
    )
    if preference in {"openai", "anthropic", "google", "nvidia"}:
        targets = [item for item in targets if item.kind == preference]
    if targets:
        notes, method = explain_target(essay, targets[0], caller)
        return LaneBOutcome(True, "ok", False, method, notes)
    if preference == "auto" and l1_model_name.strip() and l1_endpoint.strip():
        notes, method = explain_l1(
            essay,
            endpoint=l1_endpoint,
            model_name=l1_model_name,
            api_key=l1_api_key,
            caller=caller,
        )
        return LaneBOutcome(True, "ok", False, method, notes)
    raise L2Closed("L2_FAIL_CLOSED")
