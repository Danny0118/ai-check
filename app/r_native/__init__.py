"""R-Native guarded dual-path. Slice 1 is paste-text only.

``AI_CHECK_R_NATIVE`` defaults off. Off calls tip ``compute_headline``
and returns that dict unchanged. On does not apply tip H2 whole-FAIL to
official Binoculars raw scores, does not fetch weights, and does not
write Lane B fields into the tip score path.

Not a product Soft PASS and not an accuracy claim.
"""

from __future__ import annotations

from app.r_native.profile import FLAG_AI_CHECK_R_NATIVE, PROFILE_ID, is_r_native_enabled

__all__ = [
    "FLAG_AI_CHECK_R_NATIVE",
    "PROFILE_ID",
    "guarded_compute_headline",
    "is_r_native_enabled",
]


def guarded_compute_headline(l0, externals, lane_a_usable=None):
    """Tip fuse when the profile is off. R-Native envelope when it is on.

    The on path does not call ``compute_headline`` and does not classify
    a non-numeric Binoculars component as tip H2 whole-FAIL.
    """
    if not is_r_native_enabled():
        from app.fuse import compute_headline

        return compute_headline(l0, externals, lane_a_usable)
    from app.r_native.headline import r_native_on_headline

    return r_native_on_headline()
