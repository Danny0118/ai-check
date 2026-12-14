"""Lane A stays beside L0 and never fuses two detector scores."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.l0_heuristic import score_text
from app.lane_a import reset_copyleaks_tokens
from app.main import create_app
from app.normalize import normalize_essay

ESSAY = (
    "I kept the lab notebook open on the bench. The first reading was 12.4, "
    "then the heater clicked off, and the second reading fell to 9.1. "
    "I wrote the times in the margin because the worksheet asked for them. "
    "My partner checked the scale before we packed the glassware away."
)
RULES = "Include a method section and two observations from your own lab notes. Marks: clarity 10."


class RouteCaller:
    def __init__(self, routes: dict[str, dict[str, object]]) -> None:
        self.routes = routes
        self.calls: list[str] = []

    def post_json(self, url: str, headers: dict[str, str], payload: dict[str, object], timeout: float) -> dict[str, object]:
        del headers, payload, timeout
        self.calls.append(url)
        for prefix, body in self.routes.items():
            if url.startswith(prefix):
                return body
        raise AssertionError(url)


def _score(caller: RouteCaller, lane_a: dict[str, object], essay: str = ESSAY) -> object:
    client = TestClient(create_app(caller))
    return client.post(
        "/api/score",
        json={
            "essay": essay,
            "requirements_text": RULES,
            "acknowledged": True,
            "preference": "L0",
            "lane_a": lane_a,
        },
    )


def test_short_draft_is_not_sent() -> None:
    # GATE product default-on refuses short/unratable drafts before Lane A runs,
    # so nothing is sent to a detector (HOLD behavior; do not disable GATE here).
    caller = RouteCaller({})
    response = _score(caller, {"sources": ["gptzero"], "min_chars": 255, "gptzero_api_key": "gptzero-secret-key"}, essay="Short draft only now.")
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "ESSAY_UNRATABLE"
    assert caller.calls == []


def test_two_sources_stay_separate_when_they_disagree(monkeypatch) -> None:
    monkeypatch.setattr("app.lane_a._local_model_dir", lambda _path: True)
    monkeypatch.setattr(
        "app.lane_a.score_with_library",
        lambda _essay, _observer, _performer: (0.7, "Most likely human-generated"),
    )
    caller = RouteCaller(
        {
            "https://api.gptzero.me/": {
                "documents": [
                    {
                        "class_probabilities": {"ai": 0.9, "human": 0.1},
                        "sentences": [
                            {"sentence": "The heater clicked off.", "generated_prob": 0.92, "highlight_sentence_for_ai": True}
                        ],
                        "paragraphs": [{"start_sentence_index": 0, "num_sentences": 1}],
                    }
                ]
            },
        }
    )
    response = _score(
        caller,
        {
            "sources": ["gptzero", "binoculars"],
            "min_chars": 40,
            "gptzero_api_key": "gptzero-secret-key",
            "binoculars_observer": "C:/models/observer",
            "binoculars_performer": "C:/models/performer",
        },
    )
    assert response.status_code == 200
    lane = response.json()["lane_a"]
    assert lane["status"] == "uncertain"
    assert lane["fused_percent"] is None
    assert [item["provider"] for item in lane["sources"]] == ["gptzero", "binoculars"]
    assert lane["sources"][0]["percent_note"] == 90
    assert lane["sources"][0]["ai_probability"] == 0.9
    assert lane["sources"][1]["percent_note"] is None
    assert lane["sources"][1]["ai_probability"] is None
    assert response.json()["detection"]["verdict"] == "uncertain"
    assert response.json()["detection"]["probability_ai"] is None
    assert caller.calls == ["https://api.gptzero.me/v2/predict/text"]
    assert response.json()["score"]["independent_ai_risk_percent"] == score_text(ESSAY).percent
    assert "gptzero-secret-key" not in response.text
    replay = normalize_essay(ESSAY)
    highlights = response.json()["highlights"]
    assert highlights["replay_text"] == replay
    assert [item["source_id"] for item in highlights["sources"]] == ["gptzero"]
    assert highlights["sources"][0]["spans"] == []
    assert highlights["sources"][0]["evidence_status"] == "insufficient"
    assert highlights["sources"][0]["message_zh"] == "證據不足"
    assert lane["sources"][0]["paragraphs"][0]["excerpt"] == "The heater clicked off."
    assert lane["sources"][0]["paragraphs"][0]["suspicious"] is True


def test_missing_key_does_not_call_and_third_source_is_refused() -> None:
    caller = RouteCaller({})
    missing = _score(caller, {"sources": ["gptzero"], "gptzero_api_key": ""})
    assert missing.status_code == 200
    assert missing.json()["lane_a"]["sources"][0]["status"] == "fail_closed"
    assert caller.calls == []
    refused = _score(caller, {"sources": ["gptzero", "copyleaks", "binoculars"]})
    assert refused.status_code == 422
    assert refused.json()["detail"]["code"] == "LANE_A_TOO_MANY"


def test_copyleaks_login_then_check_and_binoculars_is_not_http() -> None:
    reset_copyleaks_tokens()
    caller = RouteCaller(
        {
            "https://id.copyleaks.com/": {"access_token": "copy-token-secret-99"},
            "https://api.copyleaks.com/": {
                "summary": {"human": 0, "ai": 1},
                "results": [
                    {
                        "classification": 2,
                        "matches": [{"text": {"chars": {"starts": [0], "lengths": [24]}}}],
                    }
                ],
            },
        }
    )
    response = _score(
        caller,
        {
            "sources": ["copyleaks", "binoculars"],
            "min_chars": 40,
            "copyleaks_email": "student@example.com",
            "copyleaks_api_key": "copyleaks-secret-key",
            "binoculars_observer": "",
            "binoculars_performer": "",
        },
    )
    assert response.status_code == 200
    assert caller.calls[0] == "https://id.copyleaks.com/v3/account/login/api"
    assert caller.calls[1].startswith("https://api.copyleaks.com/v2/writer-detector/")
    assert caller.calls[1].endswith("/check")
    again = _score(
        caller,
        {
            "sources": ["copyleaks"],
            "min_chars": 40,
            "copyleaks_email": "student@example.com",
            "copyleaks_api_key": "copyleaks-secret-key",
        },
    )
    assert again.status_code == 200
    assert sum(1 for url in caller.calls if url == "https://id.copyleaks.com/v3/account/login/api") == 1
    body = response.json()
    sources = {item["provider"]: item for item in body["lane_a"]["sources"]}
    assert sources["copyleaks"]["status"] == "ok"
    assert sources["copyleaks"]["paragraphs"][0]["suspicious"] is True
    assert sources["copyleaks"]["percent_note"] == 100
    replay = normalize_essay(ESSAY)
    raw = replay[0:24]
    assert sources["copyleaks"]["paragraphs"][0]["excerpt"] == " ".join(raw.split())[:180]
    assert sources["copyleaks"]["paragraphs"][0]["excerpt"] != raw
    # Path R / Binoculars UI remains HOLD: missing Binoculars weights put headline_mode
    # on fail, and guard_nonpaint_highlights clears fluorescent spans. Assert that
    # contract instead of requiring paint (do not restore Path R here).
    painted = [item for item in body["highlights"]["sources"] if item["source_id"] == "copyleaks"]
    assert len(painted) == 1
    assert painted[0]["spans"] == []
    assert painted[0]["evidence_status"] == "no_paint"
    assert all(item["source_id"] != "binoculars" for item in body["highlights"]["sources"])
    assert body["lane_a"]["fused_percent"] is None
    assert sources["binoculars"]["status"] == "fail_closed"
    assert sources["binoculars"]["code"] == "BINOCULARS_WEIGHTS_MISSING"
    assert "copy-token-secret-99" not in response.text
    assert "copyleaks-secret-key" not in response.text
