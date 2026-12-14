"""R-Native headline_band schema (D-HEADLINE).

A band is not an AI percent and not an AI probability. HK zh-Hant
calibration stays null until a local calibration exists. This module
does not reuse the Check band-to-percent map and does not call tip fuse.
"""

from __future__ import annotations

from app.r_native.profile import PROFILE_ID

HK_ZH_HANT_CAL = None


def headline_band_schema(*, result_status: str) -> dict[str, object]:
    """Expose ``headline_band``. HK zh-Hant cal remains null."""
    return {
        "headline_band": HK_ZH_HANT_CAL,
        "hk_zh_hant_cal": HK_ZH_HANT_CAL,
        "result_status": result_status,
        "ai_percent": None,
        "ai_probability": None,
        "claims_ai_probability": False,
    }


def r_native_on_headline() -> dict[str, object]:
    """Profile-on headline envelope. Does not apply tip H2 whole-FAIL."""
    body = headline_band_schema(result_status="HOLD")
    body["profile_id"] = PROFILE_ID
    body["tip_fuse_applied"] = False
    body["applies_tip_h2_binoculars_whole_fail"] = False
    return body
