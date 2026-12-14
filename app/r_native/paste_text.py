"""R-Native paste-text ingest (D-SLICE).

Accepts a text string. No PDF worker. Tip ingest is not called. The entry
runs only while ``AI_CHECK_R_NATIVE`` is on. Lane A is selected by
``AI_CHECK_R_NATIVE_LANE_A_ADAPTER`` (default Binoculars). Lane B stays an
annotation stub.
"""

from __future__ import annotations

import os

from app.r_native.headline import headline_band_schema
from app.r_native.honesty_contracts import apply_paste_honesty
from app.r_native.lane_a_binoculars import run_lane_a
from app.r_native.lane_a_fastdetectgpt import ADAPTER_SELECTOR_ENV, run_lane_a_fdgpt
from app.r_native.lane_b_stub import run_lane_b_stub
from app.r_native.profile import PROFILE_ID, is_r_native_enabled


def ingest_paste_text(text: str) -> dict[str, object]:
    """Accept paste text. Non-strings are refused. No file extraction."""
    if not isinstance(text, str):
        raise TypeError("paste-text only")
    return {"kind": "paste-text", "text": text, "pdf_worker": False}


def _select_lane_a(text: str) -> dict[str, object]:
    """One Lane A scorer per response. Invalid selector → Binoculars + diagnostic."""
    raw = os.environ.get(ADAPTER_SELECTOR_ENV)
    selector_invalid = False
    if raw is None or not str(raw).strip():
        choice = "binoculars"
    else:
        value = str(raw).strip().lower()
        if value == "binoculars":
            choice = "binoculars"
        elif value == "fastdetectgpt":
            choice = "fastdetectgpt"
        else:
            choice = "binoculars"
            selector_invalid = True
    if choice == "fastdetectgpt":
        return run_lane_a_fdgpt(text)
    row = run_lane_a(text)
    if selector_invalid:
        provenance = row.get("provenance")
        if isinstance(provenance, dict):
            provenance["selector_invalid"] = True
        else:
            row["selector_invalid"] = True
    return row


def run_paste_text(text: str) -> dict[str, object]:
    """Profile-on paste-text contract: local Lane A, Lane B annotation, null HK band."""
    if not is_r_native_enabled():
        raise RuntimeError("AI_CHECK_R_NATIVE is off")
    return apply_paste_honesty(
        {
            "profile_id": PROFILE_ID,
            "ingest": ingest_paste_text(text),
            "lane_a": _select_lane_a(text),
            "lane_b": run_lane_b_stub(text),
            "headline": headline_band_schema(result_status="HOLD"),
            "tip_fuse_applied": False,
            "applies_tip_h2_binoculars_whole_fail": False,
        }
    )
