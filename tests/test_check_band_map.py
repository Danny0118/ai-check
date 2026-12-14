"""ENGSPEC-015 §4.3 band -> percent map (WI-01). OQ-V2-20 locked: low=25, mid_uncertain=55, high=85.

`insufficient_signals` (A15-04) must never map to a percent, and its IR15-05 copy stays unchanged.
"""

from __future__ import annotations

import pytest

from app.check_v2 import map_check_signal_percent as exported
from app.check_v2.band_map import CHECK_SIGNAL_PERCENT, map_check_signal_percent
from app.check_v2.schemas import CHECK_LABELS, CHECK_OUTPUT_LABELS, INSUFFICIENT_SIGNALS
from app.i18n import catalog


@pytest.mark.parametrize(("label", "percent"), [("low", 25), ("mid_uncertain", 55), ("high", 85)])
def test_locked_band_percent(label: str, percent: int) -> None:
    value = map_check_signal_percent(label)
    assert value == percent
    assert type(value) is int


def test_insufficient_signals_has_no_percent() -> None:
    assert map_check_signal_percent(INSUFFICIENT_SIGNALS) is None
    assert INSUFFICIENT_SIGNALS not in CHECK_SIGNAL_PERCENT


@pytest.mark.parametrize("label", ["", "LOW", "Low", " low", "mid", "medium", "unknown", "insufficient", None, 25, ["low"]])
def test_unknown_label_is_none(label: object) -> None:
    assert map_check_signal_percent(label) is None


def test_table_covers_exactly_the_bands_in_order() -> None:
    assert tuple(CHECK_SIGNAL_PERCENT) == CHECK_LABELS
    assert set(CHECK_SIGNAL_PERCENT) | {INSUFFICIENT_SIGNALS} == CHECK_OUTPUT_LABELS
    assert dict(CHECK_SIGNAL_PERCENT) == {"low": 25, "mid_uncertain": 55, "high": 85}


def test_table_is_read_only() -> None:
    with pytest.raises(TypeError):
        CHECK_SIGNAL_PERCENT["low"] = 0  # type: ignore[index]


def test_package_export_is_same_helper() -> None:
    assert exported is map_check_signal_percent


def test_ir15_05_insufficient_copy_unchanged() -> None:
    assert catalog("zh-Hant")["check_label_insufficient_signals"] == "訊號不足，唔代表低風險"
    assert catalog("en")["check_label_insufficient_signals"] == "Not enough signals — this does not mean low risk"
