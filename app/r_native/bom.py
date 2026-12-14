"""R-Native profile BOM (D-TEMP).

``schema_temperature`` and ``model_card_non_thinking_temperature`` (card
temp) are separate fields. Temperature 0 is not an official best.
Numeric effects are unmeasured. A ``/no_think``-only setting is not hard
isolation.

Changing any BOM field is a new profile identity: do not keep
``PROFILE_ID`` from ``app.r_native.profile``. This slice records the
split only. It does not load a model card and does not fetch weights.
"""

from __future__ import annotations

from app.r_native.profile import PROFILE_ID


def profile_bom() -> dict[str, object]:
    """Unset temperatures stay null and are not labelled official best."""
    return {
        "schema_temperature": None,
        "model_card_non_thinking_temperature": None,
        "think_flag": None,
        "seed": None,
        "runtime": None,
        "gguf_digest": None,
        "temp_0_is_official_best": False,
        "profile_id": PROFILE_ID,
    }


def describe_temperature(value: float) -> dict[str, object]:
    """Record a numeric temperature without calling it an official best.

    Zero is included: it is not an official best.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("temperature must be numeric")
    return {"value": float(value), "official_best": False}
