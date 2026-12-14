"""ENGSPEC-017 WI-02: official GPTZero/Copyleaks locate-and-paint on scored replay_text."""

from __future__ import annotations

import copy

from fastapi.testclient import TestClient

from app.i18n import catalog
from app.lane_a import LaneAInput, _excerpt, run_lane_a
from app.main import build_headline_fields, create_app, highlights_for_lane_a
from app.normalize import normalize_essay

RULES = "Include a method section and two observations from your own lab notes. Marks: clarity 10."


class RouteCaller:
    def __init__(self, routes: dict[str, dict[str, object]]) -> None:
        self.routes = routes
        self.payloads: list[dict[str, object]] = []

    def post_json(self, url: str, headers: dict[str, str], payload: dict[str, object], timeout: float) -> dict[str, object]:
        del headers, timeout
        self.payloads.append(payload)
        for prefix, body in self.routes.items():
            if url.startswith(prefix):
                return body
        raise AssertionError(url)


def _pad(text: str) -> str:
    if len(text) >= 40:
        return text
    return f"{text} extra words so the lane gate can pass"


def _run_gptzero(essay: str, document: dict[str, object]) -> dict[str, object]:
    caller = RouteCaller({"https://api.gptzero.me/": {"documents": [document]}})
    return run_lane_a(
        essay,
        LaneAInput(sources=("gptzero",), min_chars=20, gptzero_api_key="gptzero-secret-key"),
        caller,
    )


def _run_copyleaks(essay: str, data: dict[str, object]) -> dict[str, object]:
    caller = RouteCaller(
        {
            "https://id.copyleaks.com/": {"access_token": "copy-token-secret-99"},
            "https://api.copyleaks.com/": data,
        }
    )
    return run_lane_a(
        essay,
        LaneAInput(
            sources=("copyleaks",),
            min_chars=20,
            copyleaks_email="student@example.com",
            copyleaks_api_key="copyleaks-secret-key",
        ),
        caller,
    )


def _painted(result: dict[str, object], source_id: str, *, ui_lang: str | None = None) -> dict[str, object]:
    block = highlights_for_lane_a(str(result.get("_essay", "")), result, ui_lang=ui_lang)
    sources = block["sources"]
    assert isinstance(sources, list)
    matched = [item for item in sources if item["source_id"] == source_id]
    assert len(matched) == 1
    return matched[0]


def _with_essay(result: dict[str, object], essay: str) -> dict[str, object]:
    packed = dict(result)
    packed["_essay"] = essay
    return packed


def test_gptzero_paints_every_exact_occurrence_and_ignores_offsets() -> None:
    essay = _pad("alpha beta beta")
    result = _run_gptzero(
        essay,
        {
            "class_probabilities": {"ai": 0.91, "human": 0.09},
            "sentences": [
                {
                    "sentence": "beta",
                    "generated_prob": 0.1,
                    "highlight_sentence_for_ai": True,
                    "start": 0,
                    "end": 5,
                }
            ],
            "paragraphs": [{"start_sentence_index": 0, "num_sentences": 1}],
        },
    )
    source = _painted(_with_essay(result, essay), "gptzero")
    assert source["evidence_status"] == "ok"
    assert source["paint_policy"] == "official_spans"
    assert [(span["start"], span["end"], span["text"]) for span in source["spans"]] == [
        (6, 10, "beta"),
        (11, 15, "beta"),
    ]
    for span in source["spans"]:
        assert essay[span["start"] : span["end"]] == span["text"]
        assert span["end"] - span["start"] == len("beta")
        assert span["reason"] == catalog("zh-Hant")["reason_highlighted"]
        assert span["reason_code"] == "highlighted"
    assert result["fused_percent"] is None
    assert result["sources"][0]["percent_note"] == 91
    assert result["sources"][0]["paragraphs"][0]["excerpt"] == "beta"


def test_gptzero_same_sentence_is_not_duplicated() -> None:
    essay = _pad("alpha beta alpha")
    result = _run_gptzero(
        essay,
        {
            "sentences": [
                {"sentence": "alpha", "highlight_sentence_for_ai": True},
                {"sentence": "alpha", "generated_prob": 0.5},
            ],
            "paragraphs": [
                {"start_sentence_index": 0, "num_sentences": 1},
                {"start_sentence_index": 1, "num_sentences": 1},
            ],
        },
    )
    source = _painted(_with_essay(result, essay), "gptzero")
    assert [(span["start"], span["end"]) for span in source["spans"]] == [(0, 5), (11, 16)]


def test_gptzero_does_not_paint_unmarked_neighbor_or_non_substring() -> None:
    essay = _pad("human only here now")
    neighbor = _run_gptzero(
        essay,
        {
            "sentences": [
                {"sentence": "", "highlight_sentence_for_ai": True},
                {"sentence": "human only here now", "generated_prob": 0.1},
            ],
            "paragraphs": [{"start_sentence_index": 0, "num_sentences": 2}],
        },
    )
    disclosure = neighbor["sources"][0]["paragraphs"][0]
    assert disclosure["excerpt"] == "human only here now"
    assert disclosure["suspicious"] is True
    missed = _painted(_with_essay(neighbor, essay), "gptzero")
    assert missed["spans"] == []
    assert missed["evidence_status"] == "insufficient"
    assert missed["message_zh"] == "證據不足"

    folded = _run_gptzero(
        _pad("alpha beta"),
        {
            "sentences": [{"sentence": "Alpha", "highlight_sentence_for_ai": True}],
            "paragraphs": [{"start_sentence_index": 0, "num_sentences": 1}],
        },
    )
    spaced = _run_gptzero(
        "alpha  beta and more words",
        {
            "sentences": [{"sentence": "alpha beta", "generated_prob": 0.99}],
            "paragraphs": [{"start_sentence_index": 0, "num_sentences": 1}],
        },
    )
    for result, text in ((folded, _pad("alpha beta")), (spaced, "alpha  beta and more words")):
        source = _painted(_with_essay(result, text), "gptzero")
        assert source["spans"] == []
        assert source["message_zh"] == "證據不足"


def test_gptzero_document_fallback_and_cap_do_not_invent_spans() -> None:
    essay = _pad("kept the whole draft")
    document = _run_gptzero(essay, {"predicted_class": "ai", "sentences": [], "paragraphs": []})
    excerpt = document["sources"][0]["paragraphs"][0]["excerpt"]
    assert excerpt in essay
    assert document["sources"][0]["paragraphs"][0]["reason_code"] == "class_ai"
    source = _painted(_with_essay(document, essay), "gptzero")
    assert source["spans"] == []
    assert source["evidence_status"] == "insufficient"

    parts = [f"s{index:02d}x" for index in range(13)]
    capped_essay = " ".join(parts)
    capped = _run_gptzero(
        capped_essay,
        {
            "sentences": [{"sentence": part, "highlight_sentence_for_ai": True} for part in parts],
            "paragraphs": [{"start_sentence_index": index, "num_sentences": 1} for index in range(13)],
        },
    )
    painted = _painted(_with_essay(capped, capped_essay), "gptzero")
    assert [span["text"] for span in painted["spans"]] == parts[:12]
    assert "s12x" not in [span["text"] for span in painted["spans"]]
    assert len(capped["sources"][0]["paragraphs"]) == 12


def test_gptzero_paints_full_sentence_and_exact_stored_prefix() -> None:
    full = "w" * 200
    essay = _pad(full)
    result = _run_gptzero(
        essay,
        {
            "sentences": [{"sentence": full, "generated_prob": 0.8}],
            "paragraphs": [{"start_sentence_index": 0, "num_sentences": 1}],
        },
    )
    assert result["sources"][0]["paragraphs"][0]["excerpt"] == full[:180]
    source = _painted(_with_essay(result, essay), "gptzero")
    assert source["spans"][0]["text"] == full
    assert essay[source["spans"][0]["start"] : source["spans"][0]["end"]] == full

    prefix = "q" * 180
    stored_essay = _pad(prefix)
    stored = _run_gptzero(
        stored_essay,
        {
            "sentences": [{"sentence": prefix + "NOPE", "highlight_sentence_for_ai": True}],
            "paragraphs": [{"start_sentence_index": 0, "num_sentences": 1}],
        },
    )
    stored_source = _painted(_with_essay(stored, stored_essay), "gptzero")
    assert [span["text"] for span in stored_source["spans"]] == [prefix]
    assert prefix + "NOPE" not in stored_essay


def test_copyleaks_paints_raw_official_slice_only() -> None:
    essay = "Hello  world plus extra text"
    result = _run_copyleaks(
        essay,
        {
            "summary": {"human": 1, "ai": 1},
            "results": [
                {
                    "classification": 2,
                    "matches": [
                        {
                            "start": 0,
                            "text": {"chars": {"starts": [0, 0], "lengths": [12, 12]}},
                        }
                    ],
                }
            ],
        },
    )
    raw = essay[0:12]
    assert raw == "Hello  world"
    assert result["sources"][0]["paragraphs"][0]["excerpt"] == _excerpt(essay, 0, 12)
    assert result["sources"][0]["paragraphs"][0]["excerpt"] != raw
    source = _painted(_with_essay(result, essay), "copyleaks")
    assert source["evidence_status"] == "ok"
    assert [(span["start"], span["end"], span["text"]) for span in source["spans"]] == [(0, 12, raw)]
    assert essay[0:12] == source["spans"][0]["text"]
    assert source["spans"][0]["reason"] == catalog("zh-Hant")["reason_span"]
    assert result["fused_percent"] is None
    assert result["sources"][0]["percent_note"] == 50
    assert result["sources"][0]["label"] == "ai"


def test_copyleaks_does_not_paint_unofficial_or_unlocatable_offsets() -> None:
    essay = _pad("alpha alpha")
    repeated = _run_copyleaks(
        essay,
        {
            "summary": {"human": 0, "ai": 1},
            "results": [
                {
                    "classification": 2,
                    "matches": [{"text": {"chars": {"starts": [0], "lengths": [5]}}}],
                }
            ],
        },
    )
    source = _painted(_with_essay(repeated, essay), "copyleaks")
    assert [(span["start"], span["end"], span["text"]) for span in source["spans"]] == [(0, 5, "alpha")]
    assert essay[6:11] == "alpha"

    unofficial = _run_copyleaks(
        essay,
        {
            "results": [
                {
                    "classification": 2,
                    "matches": [
                        {
                            "start": 0,
                            "end": 5,
                            "text": {"chars": {"starts": [len(essay) - 3], "lengths": [50]}},
                        }
                    ],
                }
            ],
        },
    )
    missed = _painted(_with_essay(unofficial, essay), "copyleaks")
    assert missed["spans"] == []
    assert missed["message_zh"] == "證據不足"
    assert unofficial["sources"][0]["paragraphs"][0]["suspicious"] is True

    human = _run_copyleaks(
        essay,
        {"results": [{"classification": 1, "matches": [{"text": {"chars": {"starts": [0], "lengths": [5]}}}]}]},
    )
    assert human["sources"][0]["paragraphs"][0]["suspicious"] is False
    assert _painted(_with_essay(human, essay), "copyleaks")["spans"] == []

    flagged = _run_copyleaks(
        essay,
        {"results": [{"classification": 2, "matches": [{"text": {"chars": {"starts": [True], "lengths": [5]}}}]}]},
    )
    assert flagged["sources"][0]["paragraphs"][0]["excerpt"] == _excerpt(essay, True, 5)
    assert _painted(_with_essay(flagged, essay), "copyleaks")["spans"] == []


def test_copyleaks_cap_stops_at_twelve_official_slices() -> None:
    essay = "abcdefghijklmNOPQRSTUVWXYZ"
    result = _run_copyleaks(
        essay,
        {
            "results": [
                {
                    "classification": 2,
                    "matches": [
                        {
                            "text": {
                                "chars": {
                                    "starts": list(range(13)),
                                    "lengths": [1] * 13,
                                }
                            }
                        }
                    ],
                }
            ],
        },
    )
    source = _painted(_with_essay(result, essay), "copyleaks")
    assert [span["text"] for span in source["spans"]] == list("abcdefghijkl")
    assert len(result["sources"][0]["paragraphs"]) == 12


def test_missing_key_and_binoculars_do_not_paint() -> None:
    caller = RouteCaller({})
    missing = run_lane_a(
        _pad("nothing is sent"),
        LaneAInput(sources=("gptzero",), min_chars=20, gptzero_api_key=""),
        caller,
    )
    source = _painted(_with_essay(missing, _pad("nothing is sent")), "gptzero")
    assert source["spans"] == []
    assert source["message_zh"] == "證據不足"
    assert missing["sources"][0]["status"] == "fail_closed"
    assert missing["fused_percent"] is None
    assert caller.payloads == []


def test_score_paints_normalized_replay_without_changing_headline() -> None:
    # Pad to >=3 sentence-like units so GATE default-on admits the draft;
    # keep the double-space "A  B" normalize contract and "C D" paint span.
    raw = (
        "A  B\n\nC D and the heater stayed on after the second reading. "
        "The clerk wrote two notes. A second check confirmed the same time."
    )
    replay = normalize_essay(raw)
    assert replay != raw
    assert "A  B" not in replay
    caller = RouteCaller(
        {
            "https://api.gptzero.me/": {
                "documents": [
                    {
                        "class_probabilities": {"ai": 0.4, "human": 0.6},
                        "predicted_class": "mixed",
                        "sentences": [
                            {"sentence": "A  B", "highlight_sentence_for_ai": True},
                            {"sentence": "C D", "generated_prob": 0.7},
                        ],
                        "paragraphs": [
                            {"start_sentence_index": 0, "num_sentences": 1},
                            {"start_sentence_index": 1, "num_sentences": 1},
                        ],
                    }
                ]
            }
        }
    )
    client = TestClient(create_app(caller))
    response = client.post(
        "/api/score",
        json={
            "essay": raw,
            "requirements_text": RULES,
            "acknowledged": True,
            "preference": "L0",
            "ui_lang": "en",
            "lane_a": {"sources": ["gptzero"], "min_chars": 20, "gptzero_api_key": "gptzero-secret-key"},
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert caller.payloads[0]["document"] == replay
    assert body["highlights"]["replay_text"] == replay
    assert body["highlights"]["replay_origin"] == "paste"
    assert body["highlights"]["schema"] == "ai-check-highlights-v0"
    source = body["highlights"]["sources"][0]
    assert source["source_id"] == "gptzero"
    assert [span["text"] for span in source["spans"]] == ["C D"]
    assert replay[source["spans"][0]["start"] : source["spans"][0]["end"]] == "C D"
    assert source["spans"][0]["reason"] == catalog("en")["reason_highlighted"]
    assert "A  B" not in [span["text"] for span in source["spans"]]
    assert body["lane_a"]["fused_percent"] is None
    assert body["lane_a"]["sources"][0]["ai_probability"] == 0.4
    lane = copy.deepcopy(body["lane_a"])
    stripped = copy.deepcopy(lane)
    for item in stripped["sources"]:
        item.pop("official_findings", None)
    assert build_headline_fields(41.0, lane, None, lane_b_on=False, check_v2_report=None) == build_headline_fields(
        41.0,
        stripped,
        None,
        lane_b_on=False,
        check_v2_report=None,
    )
    again = build_headline_fields(
        float(body["score"]["independent_ai_risk_percent"]),
        body["lane_a"],
        None,
        lane_b_on=body["lane_b"]["status"] != "off",
        check_v2_report=body["check_v2"],
    )
    assert body["headline_percent"] == again["headline_percent"]
    assert body["headline_mode"] == again["headline_mode"]
    assert body["fuse_rule_id"] == again["fuse_rule_id"]
    assert "highlights" not in again
