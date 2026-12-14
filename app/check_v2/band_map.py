"""Check band -> fuse input percent (ENGSPEC-015 §4.3, OQ-V2-20 locked).

These are UI policy constants for the fuse input only: not a calibrated "% of text written by AI" and not
proof of authorship. `insufficient_signals` is not a band and never maps to a percent; callers must leave the
Check component out of the fuse instead of treating it as low risk.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

CHECK_SIGNAL_PERCENT: Mapping[str, int] = MappingProxyType({"low": 25, "mid_uncertain": 55, "high": 85})


def map_check_signal_percent(label: object) -> int | None:
    """Percent for a usable Check band; None for `insufficient_signals` or any unknown label."""
    if not isinstance(label, str):
        return None
    return CHECK_SIGNAL_PERCENT.get(label)
