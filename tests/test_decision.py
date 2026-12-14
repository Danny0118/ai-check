"""Without a blind-tested calibrator the system verdict stays uncertain."""

from app.decision import decide


def test_two_probabilities_still_do_not_fuse() -> None:
    sources = [
        {"status": "ok", "ai_probability": 0.9},
        {"status": "ok", "ai_probability": 0.88},
    ]
    result = decide(sources, detectors_on=True)
    assert result["verdict"] == "uncertain"
    assert result["probability_ai"] is None
    assert result["abstained"] is True


def test_one_probability_is_not_enough() -> None:
    result = decide([{"status": "ok", "ai_probability": 0.95, "label": "ai"}], detectors_on=True)
    assert result["verdict"] == "uncertain"
    assert "沒有兩家都給出概率。" in result["reasons"]


def test_label_without_probability_is_not_counted() -> None:
    sources = [
        {"status": "ok", "ai_probability": None, "label": "ai"},
        {"status": "ok", "ai_probability": 0.2, "label": "human"},
    ]
    result = decide(sources, detectors_on=True)
    assert result["probability_ai"] is None
    assert "沒有兩家都給出概率。" in result["reasons"]


def test_auxiliary_close_to_detector_is_support_not_a_fused_percent() -> None:
    sources = [
        {"status": "ok", "provider": "gptzero", "ai_probability": 0.82},
        {"status": "ok", "provider": "assist", "ai_probability": 0.8},
    ]
    result = decide(sources, detectors_on=True)
    assert result["verdict"] == "uncertain"
    assert result["probability_ai"] is None
    assert "輔助檢查和專業偵測的概率接近，仍不合成一個分數。" in result["reasons"]


def test_auxiliary_far_from_detector_stays_uncertain() -> None:
    sources = [
        {"status": "ok", "provider": "gptzero", "ai_probability": 0.9},
        {"status": "ok", "provider": "assist", "ai_probability": 0.2},
    ]
    result = decide(sources, detectors_on=True)
    assert result["probability_ai"] is None
    assert "兩家差太遠。" in result["reasons"]
