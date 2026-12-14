"""Provider numbers are shown separately. They are not fused into one authorship percent."""

from __future__ import annotations

DISAGREE = 0.30


def decide(sources: list[dict[str, object]], *, detectors_on: bool) -> dict[str, object]:
    reasons = ["沒有通過盲測的校準模型，所以不給合成判斷。"]
    if not detectors_on:
        reasons.append("沒有開啟專業偵測或輔助檢查。")
        return _uncertain(reasons)
    assist_probs: list[float] = []
    other_probs: list[float] = []
    for source in sources:
        if source.get("status") != "ok":
            continue
        probability = source.get("ai_probability")
        if not isinstance(probability, float):
            continue
        if source.get("provider") == "assist":
            assist_probs.append(probability)
        else:
            other_probs.append(probability)
    if assist_probs and other_probs:
        gap = max(abs(assist_probs[0] - item) for item in other_probs)
        if gap >= DISAGREE:
            reasons.append("兩家差太遠。")
        else:
            reasons.append("輔助檢查和專業偵測的概率接近，仍不合成一個分數。")
    elif len(other_probs) >= 2 and abs(other_probs[0] - other_probs[1]) >= DISAGREE:
        reasons.append("兩家差太遠。")
    elif len(assist_probs) + len(other_probs) < 2:
        reasons.append("沒有兩家都給出概率。")
    return _uncertain(reasons)


def _uncertain(reasons: list[str]) -> dict[str, object]:
    return {
        "verdict": "uncertain",
        "probability_ai": None,
        "abstained": True,
        "reasons": reasons,
    }
