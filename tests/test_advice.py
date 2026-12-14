"""Structured learning advice is kept only when the schema is valid."""

from app.providers import notes_from_text, take_advice, take_check


def test_valid_advice_is_kept_and_does_not_include_a_percent() -> None:
    raw = """
    {
      "strengths": ["你寫出了自己的實驗數字。"],
      "issues": [{
        "category": "evidence",
        "location": "第二段",
        "explanation": "這裡還沒有寫你自己做過的步驟。",
        "suggestion": "補上一次你實際操作的例子。",
        "severity": "medium"
      }],
      "revision_plan": ["先補方法，再對照評分要求。"],
      "questions": ["你當時用了什麼工具？"],
      "limitations": ["我不能判斷這篇是不是 AI 寫的。"],
      "independent_ai_risk_percent": 88
    }
    """
    notes_from_text(raw)
    advice = take_advice()
    assert advice is not None
    assert advice["strengths"]
    assert advice["issues"][0]["category"] == "evidence"
    assert "independent_ai_risk_percent" not in advice
    assert take_check() is None


def test_auxiliary_reading_is_kept_separately_from_homework_advice() -> None:
    raw = """
    {
      "strengths": ["你寫出了自己的實驗數字。"],
      "label": "ai",
      "ai_probability": 0.82,
      "issues": [{
        "category": "evidence",
        "location": "第二段",
        "explanation": "這裡還沒有寫你自己做過的步驟。",
        "suggestion": "補上一次你實際操作的例子。",
        "severity": "medium"
      }]
    }
    """
    notes_from_text(raw)
    advice = take_advice()
    check = take_check()
    assert advice is not None
    assert advice["issues"][0]["category"] == "evidence"
    assert "ai_probability" not in advice
    assert check is not None
    assert check["label"] == "ai"
    assert check["ai_probability"] == 0.82
    assert check["percent_note"] == 82.0


def test_invalid_advice_is_dropped() -> None:
    notes_from_text('{"independent_ai_risk_percent": 41}')
    assert take_advice() is None
