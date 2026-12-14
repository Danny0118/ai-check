"""R-Native Lane B annotation stub (D-LANEB).

Annotation only. This module does not write score, band, confidence, or
flags into tip fuse components or ``compute_headline`` fields. Tip assist
may still enter F-WEIGHTED when the R-Native profile is off; that path
lives in tip code and is not called here.
"""

from __future__ import annotations


def run_lane_b_stub(text: str) -> dict[str, object]:
    """Return an annotation with no tip score-path fields."""
    if not isinstance(text, str):
        raise TypeError("paste text required")
    return {
        "kind": "annotation",
        "notes": [],
        "writes_tip_score_path": False,
    }


def apply_lane_b_annotation(components: list, annotation: dict) -> list:
    """Return ``components`` unchanged. Annotation fields are not copied.

    Score, band, confidence, and flags on ``annotation`` are ignored.
    Component objects are not mutated.
    """
    if not isinstance(annotation, dict):
        raise TypeError("annotation must be a dict")
    return list(components)
