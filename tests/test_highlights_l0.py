"""WI-03: additional L0 span method. Headline score_text stays on 500/40 windows."""

from __future__ import annotations

import inspect
import re

from app.chunking import text_windows, token_count
from app.l0_heuristic import (
    L0_SPAN_MIN_INTENSITY,
    L0_SPAN_MIN_TOKENS,
    _paragraph_lengths,
    l0_chunk_passes,
    l0_conservative_spans,
    score_text,
    score_window,
)
from app.main import (
    L0_SPAN_MIN_INTENSITY as MAIN_MIN_INTENSITY,
    L0_SPAN_MIN_TOKENS as MAIN_MIN_TOKENS,
    build_headline_fields,
    l0_highlight_source,
    l0_span_gate_passes,
)
from app.normalize import normalize_essay

UNIT = "Furthermore, it is important to note that education plays a crucial role in modern society."
SHORT = " ".join([UNIT, UNIT])
PARA = " ".join([UNIT, UNIT, UNIT, UNIT])
WEAK = (
    "I stared at the lab sheet at 1 a.m. The numbers were wrong. "
    "Not a little wrong. The kind of wrong where you check the cable twice and then swear at the breadboard. "
    "My partner had already gone home. I changed the method in the margin: heat 10 min, not 30. "
    "That one change fixed the yield. The discussion is still messy."
)


def _words(count: int) -> str:
    return " ".join(f"w{index}" for index in range(count))


def test_locked_gates_match_oq_and_have_no_third_threshold() -> None:
    assert L0_SPAN_MIN_TOKENS == MAIN_MIN_TOKENS == 40
    assert L0_SPAN_MIN_INTENSITY == MAIN_MIN_INTENSITY == 0.75
    gate = inspect.getsource(l0_chunk_passes)
    assert gate.count(">=") == 2
    long = _words(40)
    short = _words(39)
    assert token_count(long) == 40
    assert not l0_chunk_passes(short, 1.0)
    assert not l0_chunk_passes(long, 0.749)
    assert not l0_chunk_passes(long, True)
    assert l0_chunk_passes(long, 0.75)
    assert l0_chunk_passes(long, 0.75) is l0_span_gate_passes(long, 0.75)
    assert l0_chunk_passes(short, 0.99) is l0_span_gate_passes(short, 0.99)


def test_below_gate_chunks_are_uncolored() -> None:
    assert token_count(SHORT) < 40
    assert score_window(SHORT) >= 0.75
    assert token_count(WEAK) >= 40
    assert score_window(WEAK) < 0.75
    assert token_count(PARA) >= 40
    assert score_window(PARA) >= 0.75

    replay = f"{SHORT}\n\n{PARA}\n\n{WEAK}\n\n{PARA}"
    result = l0_conservative_spans(replay)
    painted = [span["text"] for span in result.spans]
    assert painted == [PARA, PARA]
    assert SHORT not in painted
    assert WEAK not in painted
    assert result.evidence_status == "ok"
    assert "證據不足" in result.reasons
    for chunk in result.chunks:
        assert chunk.intensity == score_window(chunk.text)
        assert chunk.token_count == token_count(chunk.text)
        assert chunk.paint is (chunk.token_count >= 40 and chunk.intensity >= 0.75)
        if not chunk.paint:
            assert chunk.text not in painted


def test_every_exact_occurrence_is_painted_without_expansion() -> None:
    replay = f"{PARA}\n\n{PARA}\n\n{PARA}"
    result = l0_conservative_spans(replay)
    expected: list[tuple[int, int]] = []
    cursor = 0
    while cursor <= len(replay):
        start = replay.find(PARA, cursor)
        if start < 0:
            break
        expected.append((start, start + len(PARA)))
        cursor = start + len(PARA)
    assert len(expected) == 3
    assert [(span["start"], span["end"]) for span in result.spans] == expected
    for span in result.spans:
        start, end = span["start"], span["end"]
        assert replay[start:end] == span["text"] == PARA
        assert end - start == len(PARA)
        assert span["reason_code"] == "l0_conservative"
        if end < len(replay):
            assert replay[end : end + 2] == "\n\n"
    assert all(span["end"] - span["start"] == len(PARA) for span in result.spans)
    assert UNIT not in [chunk.text for chunk in result.chunks]


def test_single_paragraph_also_scores_sentences_but_does_not_expand() -> None:
    result = l0_conservative_spans(PARA)
    texts = [chunk.text for chunk in result.chunks]
    assert texts[0] == PARA
    assert UNIT in texts
    assert [span["text"] for span in result.spans] == [PARA]
    assert result.spans[0]["start"] == 0
    assert result.spans[0]["end"] == len(PARA)
    sentence = next(chunk for chunk in result.chunks if chunk.text == UNIT)
    assert sentence.paint is False
    assert "證據不足" in result.reasons


def test_headline_windows_are_not_span_candidates() -> None:
    essay = (PARA + " ") * 20
    windows = text_windows(essay, cap=None)
    assert len(windows) >= 2
    scored = score_text(essay)
    assert scored.chunk_count == len(windows)
    result = l0_conservative_spans(essay)
    chunk_texts = {chunk.text for chunk in result.chunks}
    assert all(window not in chunk_texts for window in windows)
    assert "text_windows" not in inspect.getsource(l0_conservative_spans)
    assert "text_windows" in inspect.getsource(score_text)
    again = score_text(essay)
    assert (again.percent, again.chunk_count, again.confidence_label) == (
        scored.percent,
        scored.chunk_count,
        scored.confidence_label,
    )
    headline = build_headline_fields(
        scored.percent,
        {"sources": []},
        None,
        lane_b_on=False,
        check_v2_report={"check_overall_label": "insufficient_signals", "coverage": {"sufficient": False}},
    )
    repeat = build_headline_fields(
        again.percent,
        {"sources": []},
        None,
        lane_b_on=False,
        check_v2_report={"check_overall_label": "insufficient_signals", "coverage": {"sufficient": False}},
    )
    assert repeat["headline_percent"] == headline["headline_percent"]
    assert repeat["headline_mode"] == headline["headline_mode"]


def test_method_matches_highlight_contract_on_normalized_replay() -> None:
    raw = f"{PARA}\r\n\r\n{SHORT}\r\n\r\n{PARA}"
    replay = normalize_essay(raw)
    assert "\r" not in replay
    assert replay == f"{PARA}\n\n{SHORT}\n\n{PARA}"
    result = l0_conservative_spans(replay)
    payload = [{"text": chunk.text, "intensity": chunk.intensity, "reason": ""} for chunk in result.chunks]
    source = l0_highlight_source(replay, payload)
    assert source["source_id"] == "local_heuristic_v0"
    assert source["paint_policy"] == "l0_conservative"
    assert source["spans"] == list(result.spans)
    assert source["evidence_status"] == result.evidence_status
    assert source["message_zh"] == result.message_zh
    assert source["reasons"] == list(result.reasons)
    for span in source["spans"]:
        assert replay[span["start"] : span["end"]] == span["text"]
        assert span["end"] - span["start"] == len(span["text"])


def test_empty_and_weak_only_replay_is_insufficient() -> None:
    for text in ("", "\n\n", WEAK):
        result = l0_conservative_spans(text)
        assert result.spans == ()
        assert result.evidence_status == "insufficient"
        assert result.message_zh == "證據不足"
    parts = [part.strip() for part in re.split(r"\n\s*\n", f"{WEAK}\n\n{SHORT}") if part.strip()]
    lengths = _paragraph_lengths(f"{WEAK}\n\n{SHORT}")
    assert lengths == [float(token_count(part)) for part in parts]
