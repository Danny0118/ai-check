"""F / W / C scorers are stubs in this wave (ENGSPEC-013 §3.2, OQ-V2-01).

F format traces: PARTIAL in tip. L0 F1/F3/F4 measure uniformity, not chat preambles or list-only drafts,
so they are not reused as an F vote here.
W known watermark family: ABSENT. Binoculars is not a watermark detector.
C content hollowness: ABSENT. `tips.tip_vague` is homework advice, not a C vote.

Every stub returns status=stub and score 0, so synthesis treats it as missing data (one band down).
"""

from __future__ import annotations

from app.check_v2.schemas import Vote

STUB_REASON = "stub:not_implemented"


def _stub(vote_id: str) -> Vote:
    return Vote(
        id=vote_id,  # type: ignore[arg-type]
        score=0,
        status="stub",
        reasons=(STUB_REASON,),
        method_ids=(f"stub:{vote_id}",),
    )


def score_F(_text: str = "") -> Vote:
    return _stub("F")


def score_W(_text: str = "") -> Vote:
    return _stub("W")


def score_C(_text: str = "") -> Vote:
    return _stub("C")
