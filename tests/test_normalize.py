"""Draft text is normalized before it is scored."""

from app.normalize import normalize_essay


def test_nfkc_and_invisible_characters_are_removed() -> None:
    raw = "ＡI\u200b寫作\u202e測試\n\n第二段"
    cleaned = normalize_essay(raw)
    assert "\u200b" not in cleaned
    assert "\u202e" not in cleaned
    assert cleaned.startswith("AI寫作測試")
    assert "第二段" in cleaned
    assert "\n\n" in cleaned
