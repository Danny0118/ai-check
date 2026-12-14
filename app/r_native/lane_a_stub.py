"""R-Native Lane A adapter stub (D-BINO). Slice 1 is FAIL/HOLD only.

Official Binoculars is the intended Lane A signal on the R-Native profile.
This slice does not load it, does not read weight files, and does not
touch the network. It does not apply tip H2 whole-FAIL to a raw score,
and it does not write a numeric AI percent into tip fuse.
"""

from __future__ import annotations

LANE_A_STATUS = "FAIL/HOLD"


def run_lane_a_stub(text: str) -> dict[str, object]:
    """Return FAIL/HOLD. ``text`` must be paste text and is not scored."""
    if not isinstance(text, str):
        raise TypeError("paste text required")
    return {
        "adapter": "official_binoculars_stub",
        "status": LANE_A_STATUS,
        "result_status": "HOLD",
        "raw_score": None,
        "ai_percent": None,
        "network": False,
        "weight_io": False,
        "applies_tip_h2_binoculars_whole_fail": False,
    }
