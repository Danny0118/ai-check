"""ENGSPEC-013 §4 Verify v0.1 (WI-003): four states, opinion tag, ambiguous stop, local signature export."""

from __future__ import annotations

import ast
import importlib
import inspect
import json
import socket
import textwrap
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app import i18n
from app.check_v2.schemas import CHECK_REPORT_KEYS
from app.check_v2.wire import run_check
from app.main import create_app
from app.verify_v2 import ClaimItem, UserSource, archive_matches, build_archive, run_verify
from app.verify_v2.schemas import CLAIM_LABELS, FOUR_STATES, VERIFY_REPORT_KEYS
from app.verify_v2.signature import ARCHIVE_KEYS

CLAIM = "The bridge opened in 1998 in Hong Kong."
SAME = "Records show the bridge opened in 1998 in Hong Kong."
OTHER_YEAR = "The bridge opened in 2003 in Hong Kong."


def only_claim(text: str, sources: list[UserSource]) -> dict[str, object]:
    claims = run_verify(text, sources)["claims"]
    assert isinstance(claims, list) and len(claims) == 1
    return claims[0]


def test_no_sources_is_insufficient() -> None:
    claim = only_claim(CLAIM, [])
    assert claim["label"] == "證據不足"
    assert claim["reasons"] == ["no_sources_supplied"]


def test_official_support() -> None:
    claim = only_claim(CLAIM, [UserSource("s1", SAME, "official", "2024-01-02")])
    assert claim["label"] == "有支援"
    assert claim["claim_confidence"] == "mid"
    assert claim["supports"] == [{"source_id": "s1", "mapping": SAME, "date": "2024-01-02", "kind": "official"}]


def test_counter_evidence_from_numbers() -> None:
    claim = only_claim(CLAIM, [UserSource("s1", OTHER_YEAR, "named_media", "2024-01-02")])
    assert claim["label"] == "有反證"
    assert claim["claim_confidence"] == "mid"
    assert claim["counters"][0]["source_id"] == "s1"


def test_counter_evidence_from_negation() -> None:
    claim = only_claim(CLAIM, [UserSource("s1", "The bridge never opened in 1998 in Hong Kong.", "primary", "2024-01-02")])
    assert claim["label"] == "有反證"
    assert claim["claim_confidence"] == "mid"


TOWER = "The Eiffel Tower opened in 1889."
TOWER_1901 = "The Eiffel Tower opened in 1901."
DATE = "2024-01-02"


def test_vf01_split_match_is_insufficient() -> None:
    text = "The Eiffel Tower opened in 1889 and is 330 metres tall."
    claim = only_claim(text, [UserSource("s1", "The Eiffel Tower opened in 1889. It is 330 metres tall.", "official", DATE)])
    assert claim["label"] == "證據不足"
    assert claim["claim_confidence"] in ("mid", "low")


def test_vf02_negated_claim_is_not_assessed() -> None:
    text = "The Eiffel Tower is not located in Berlin; it is located in Paris, France."
    source = UserSource("s1", "The Eiffel Tower is located in Paris, France.", "official", DATE)
    claims = run_verify(text, [source])["claims"]
    assert len(claims) == 2
    assert all(claim["label"] != "有反證" for claim in claims)
    assert claims[0]["label"] == "證據不足"
    assert claims[0]["reasons"] == ["claim_negation_not_assessed"]
    assert claims[1]["label"] in ("有支援", "證據不足")


def test_vf03_explicit_number_contradiction() -> None:
    claim = only_claim(TOWER, [UserSource("s1", TOWER_1901, "official", DATE)])
    assert claim["label"] == "有反證"
    assert claim["claim_confidence"] == "mid"


def test_vf04_full_match_supports() -> None:
    claim = only_claim(TOWER, [UserSource("s1", TOWER, "official", DATE)])
    assert claim["label"] == "有支援"
    assert claim["claim_confidence"] == "mid"


@pytest.mark.parametrize("text", [f"{TOWER} {TOWER_1901}", f"{TOWER_1901} {TOWER}"])
def test_vf05_mixed_polarity_tie_contributes_nothing(text: str) -> None:
    claim = only_claim(TOWER, [UserSource("s1", text, "official", DATE)])
    assert claim["label"] == "證據不足"
    assert claim["reasons"] == ["tie_mixed_polarity"]
    assert claim["supports"] == [] and claim["counters"] == []


def test_vf07_number_on_other_anchor_is_not_counter() -> None:
    source = UserSource("s1", "The Eiffel Tower welcomed 7 million visitors in 2015.", "official", DATE)
    claim = only_claim(TOWER, [source])
    assert claim["label"] == "證據不足"


VF09_EXTRA_CONTENT = [
    (TOWER, "The Eiffel Tower restaurant opened in 2015."),
    ("The Eiffel Tower opened to visitors in 1889.", "The Eiffel Tower opened its renovated lift to visitors in 2015."),
    ("The museum opened in 1998 in Hong Kong.", "The museum gift shop in Hong Kong opened in 2015."),
    ("艾菲爾鐵塔於1889年開幕。", "艾菲爾鐵塔於2015年開幕新餐廳。"),
]


@pytest.mark.parametrize(
    ("text", "source_text"), VF09_EXTRA_CONTENT, ids=["vf09a_restaurant", "vf09b_lift", "vf09c_gift_shop", "vf09d_zh_restaurant"]
)
def test_vf09_extra_content_subject_is_not_counter(text: str, source_text: str) -> None:
    claim = only_claim(text, [UserSource("s1", source_text, "official", DATE)])
    assert claim["label"] == "證據不足"
    assert claim["counters"] == []


def test_vf09_extra_content_fails_safe_for_counter_only() -> None:
    attributed_other_year = only_claim(CLAIM, [UserSource("s1", "Records show the bridge opened in 2003 in Hong Kong.", "official", DATE)])
    assert attributed_other_year["label"] == "證據不足"
    assert only_claim(CLAIM, [UserSource("s1", SAME, "official", DATE)])["label"] == "有支援"


def test_number_with_qualifier_is_unbound() -> None:
    claim = only_claim(TOWER, [UserSource("s1", "The Eiffel Tower opened before 1901.", "official", DATE)])
    assert claim["label"] == "證據不足"


def test_negation_off_the_claim_predicate_is_not_counter() -> None:
    claim = only_claim("The Eiffel Tower is located in Paris.", [UserSource("s1", "The Eiffel Tower is located in Paris, not Berlin.", "official", DATE)])
    assert claim["label"] != "有反證"


VF08_MIXED_POLARITY = [
    ("The Eiffel Tower is located in Paris, France.", "The Eiffel Tower is not located in Berlin, it is located in Paris, France."),
    ("The Eiffel Tower is located in Paris.", "The Eiffel Tower is not located in Berlin but is located in Paris."),
    (
        "The Eiffel Tower is located in Paris.",
        "Contrary to a popular quiz answer, the Eiffel Tower is not located in Lyon but located in Paris.",
    ),
    ("艾菲爾鐵塔位於巴黎。", "艾菲爾鐵塔並非位於倫敦，而是位於巴黎。"),
    ("艾菲爾鐵塔位於巴黎。", "艾菲爾鐵塔不是位於柏林，而是位於巴黎。"),
]


@pytest.mark.parametrize(
    ("text", "source_text"), VF08_MIXED_POLARITY, ids=["vf08a_comma", "vf08b_but_is", "vf08c_quiz", "vf08d_zh_bingfei", "vf08e_zh_bushi"]
)
def test_vf08_mixed_polarity_contrast_is_not_counter(text: str, source_text: str) -> None:
    claim = only_claim(text, [UserSource("s1", source_text, "official", DATE)])
    assert claim["label"] == "證據不足"
    assert claim["counters"] == []


ALL_FIXTURES: list[tuple[str, list[UserSource]]] = [
    (CLAIM, []),
    (CLAIM, [UserSource("s1", SAME, "official", DATE)]),
    (CLAIM, [UserSource("s1", SAME, "primary", DATE)]),
    (CLAIM, [UserSource("s1", OTHER_YEAR, "named_media", DATE)]),
    (CLAIM, [UserSource("s1", OTHER_YEAR, "official", DATE)]),
    (CLAIM, [UserSource("s1", "The bridge never opened in 1998 in Hong Kong.", "primary", DATE)]),
    (CLAIM, [UserSource("s1", SAME, "official", DATE), UserSource("s2", OTHER_YEAR, "named_media", DATE)]),
    (CLAIM, [UserSource("s1", SAME, "community_post", DATE), UserSource("s2", SAME, "ai_answer", DATE)]),
    (CLAIM, [UserSource("s1", "Tea prices rose sharply in Kyoto last spring.", "official")]),
    ("The Eiffel Tower opened in 1889 and is 330 metres tall.", [UserSource("s1", "The Eiffel Tower opened in 1889. It is 330 metres tall.", "official", DATE)]),
    ("The Eiffel Tower is not located in Berlin; it is located in Paris, France.", [UserSource("s1", "The Eiffel Tower is located in Paris, France.", "official", DATE)]),
    (TOWER, [UserSource("s1", TOWER_1901, "official", DATE)]),
    (TOWER, [UserSource("s1", TOWER, "primary", DATE)]),
    (TOWER, [UserSource("s1", f"{TOWER} {TOWER_1901}", "official", DATE)]),
    (TOWER, [UserSource("s1", "The Eiffel Tower welcomed 7 million visitors in 2015.", "official", DATE)]),
    *((text, [UserSource("s1", source_text, "official", DATE)]) for text, source_text in VF08_MIXED_POLARITY),
    *((text, [UserSource("s1", source_text, "official", DATE)]) for text, source_text in VF09_EXTRA_CONTENT),
]


@pytest.mark.parametrize(("text", "sources"), ALL_FIXTURES)
def test_vf06_heuristic_never_emits_high(text: str, sources: list[UserSource]) -> None:
    for claim in run_verify(text, sources)["claims"]:
        assert claim["claim_confidence"] != "high"


def test_support_and_counter_is_disputed() -> None:
    claim = only_claim(CLAIM, [UserSource("s1", SAME, "official", DATE), UserSource("s2", OTHER_YEAR, "named_media", DATE)])
    assert claim["label"] == "有爭議"
    assert claim["claim_confidence"] == "low"


def test_community_or_ai_answer_alone_does_not_settle() -> None:
    claim = only_claim(CLAIM, [UserSource("s1", SAME, "community_post", DATE), UserSource("s2", SAME, "ai_answer", DATE)])
    assert claim["label"] == "證據不足"
    assert claim["reasons"] == ["only_non_independent_or_undated_sources"]
    assert len(claim["supports"]) == 2


def test_src02_undated_official_does_not_settle() -> None:
    claim = only_claim(CLAIM, [UserSource("s1", SAME, "official", "")])
    assert claim["label"] == "證據不足"
    assert claim["reasons"] == ["only_non_independent_or_undated_sources"]
    assert claim["supports"][0]["source_id"] == "s1"
    assert only_claim(CLAIM, [UserSource("s1", SAME, "official", "   ")])["label"] == "證據不足"


@pytest.mark.parametrize("kind", ["ai_answer", "community_post", "unknown"])
def test_src03_non_independent_dated_does_not_settle(kind: str) -> None:
    for text in (SAME, OTHER_YEAR):
        claim = only_claim(CLAIM, [UserSource("s1", text, kind, DATE)])  # type: ignore[arg-type]
        assert claim["label"] == "證據不足"
        assert claim["reasons"] == ["only_non_independent_or_undated_sources"]


def test_src06_non_independent_counter_does_not_dispute() -> None:
    claim = only_claim(CLAIM, [UserSource("s1", SAME, "official", DATE), UserSource("s2", OTHER_YEAR, "ai_answer", DATE)])
    assert claim["label"] == "有支援"
    assert [ref["source_id"] for ref in claim["counters"]] == ["s2"]


def test_legacy_kind_passed_directly_is_normalised() -> None:
    report = run_verify(CLAIM, [UserSource("s1", SAME, "other", DATE)])  # type: ignore[arg-type]
    assert report["claims"][0]["label"] == "證據不足"
    assert report["verify_sources"][0]["kind"] == "unknown"
    with pytest.raises(ValueError):
        run_verify(CLAIM, [UserSource("s1", SAME, "rumor", DATE)])  # type: ignore[arg-type]


def test_unrelated_source_is_insufficient() -> None:
    claim = only_claim(CLAIM, [UserSource("s1", "Tea prices rose sharply in Kyoto last spring.", "official")])
    assert claim["label"] == "證據不足"
    assert claim["reasons"] == ["no_matching_source"]


@pytest.mark.parametrize("text", ["I think the bridge is beautiful.", "我覺得這座橋很漂亮。", "Did the bridge open in 1998?"])
def test_opinions_and_questions_are_non_factual(text: str) -> None:
    claim = only_claim(text, [UserSource("s1", SAME, "official")])
    assert claim["label"] == "非事實主張"
    assert claim["claim_confidence"] is None
    assert claim["supports"] == [] and claim["counters"] == []


@pytest.mark.parametrize("text", ["Maybe the bridge opened early in Hong Kong.", "據說這座橋在一九九八年通車。", "Yes ok."])
def test_ambiguous_stops_without_a_state(text: str) -> None:
    claim = only_claim(text, [UserSource("s1", SAME, "official")])
    assert claim["label"] == "ambiguous_stop"
    assert claim["claim_confidence"] is None


def test_split_counts_and_labels_are_closed() -> None:
    text = f"{CLAIM} I think the bridge is beautiful. Maybe it opened early in Hong Kong."
    report = run_verify(text, [UserSource("s1", SAME, "official", DATE)])
    labels = [claim["label"] for claim in report["claims"]]
    assert labels == ["有支援", "非事實主張", "ambiguous_stop"]
    assert set(report["verify_label_counts"]) == set(CLAIM_LABELS)
    assert sum(report["verify_label_counts"].values()) == 3
    assert set(labels) <= set(CLAIM_LABELS)


def test_claim_item_rejects_other_labels() -> None:
    with pytest.raises(ValueError):
        ClaimItem(claim_id="c1", text=CLAIM, label="已證實", claim_confidence="high")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        ClaimItem(claim_id="c1", text=CLAIM, label="非事實主張", claim_confidence="high")


def test_duplicate_source_ids_rejected() -> None:
    with pytest.raises(ValueError):
        run_verify(CLAIM, [UserSource("s1", SAME), UserSource("s1", OTHER_YEAR)])


def test_url_is_recorded_not_fetched() -> None:
    report = run_verify(CLAIM, [UserSource("s1", "", "official", url="https://example.invalid/bridge")])
    assert report["verify_fetch_mode"] == "local_paste_only"
    assert report["verify_sources"][0]["url_fetched"] is False
    assert report["claims"][0]["label"] == "證據不足"


def test_report_disjoint_from_check() -> None:
    report = run_verify(CLAIM, [UserSource("s1", SAME, "official")])
    assert set(report) == VERIFY_REPORT_KEYS
    assert not set(report) & CHECK_REPORT_KEYS
    assert not set(run_check(CLAIM)) & VERIFY_REPORT_KEYS
    dumped = json.dumps(report, ensure_ascii=False)
    for banned in ("已證實", "謠言", "總體可信", "credibility_percent", "check_overall_label", "votes"):
        assert banned not in dumped
    assert report["verify_is_adjudication"] is False


def test_claim_lint_stays_separate() -> None:
    assert importlib.import_module("app.claim_lint").__name__ == "app.claim_lint"


def test_signature_archive() -> None:
    report = run_verify(CLAIM, [UserSource("s1", SAME, "official", "2024-01-02")])
    now = datetime(2026, 10, 21, 15, 0, tzinfo=timezone.utc)
    archive = build_archive(report, CLAIM, now=now)
    assert set(archive) == ARCHIVE_KEYS
    assert archive["account_required"] is False
    assert archive["archive_store"] == "local_file_export"
    assert archive["claims"] == [{"claim_id": "c1", "text": CLAIM, "label": "有支援"}]
    assert archive["source_digest"] == report["verify_sources"]
    assert len(archive["content_sha256"]) == 64
    assert archive["created_at"] == "2026-10-21T15:00:00+00:00"
    assert archive_matches(archive, CLAIM)
    assert not archive_matches(archive, CLAIM + " edited")
    assert not archive_matches({**archive, "claims": []}, CLAIM)


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    def no_network(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("Verify must not open a network connection")

    monkeypatch.setattr(socket, "create_connection", no_network)
    return TestClient(create_app())


def test_verify_endpoint(client: TestClient) -> None:
    body = {"text": f"{CLAIM} I think it is beautiful.", "sources": [{"source_id": "s1", "text": SAME, "kind": "official", "date": DATE}]}
    response = client.post("/api/v2/verify", json=body)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    payload = response.json()
    assert set(payload) == VERIFY_REPORT_KEYS
    assert [claim["label"] for claim in payload["claims"]] == ["有支援", "非事實主張"]


def test_src01_endpoint_other_kind_is_unknown_and_cannot_settle(client: TestClient) -> None:
    body = {"text": CLAIM, "sources": [{"source_id": "s1", "text": SAME, "kind": "other", "date": DATE}]}
    payload = client.post("/api/v2/verify", json=body).json()
    assert payload["claims"][0]["label"] == "證據不足"
    assert payload["verify_sources"][0]["kind"] == "unknown"
    default = client.post("/api/v2/verify", json={"text": CLAIM, "sources": [{"source_id": "s1", "text": SAME, "date": DATE}]}).json()
    assert default["verify_sources"][0]["kind"] == "unknown"
    assert default["claims"][0]["label"] == "證據不足"


def test_src04_endpoint_legacy_aliases_are_normalised(client: TestClient) -> None:
    sources = [
        {"source_id": "s1", "text": SAME, "kind": "named", "date": DATE},
        {"source_id": "s2", "text": SAME, "kind": "community", "date": DATE},
    ]
    response = client.post("/api/v2/verify", json={"text": CLAIM, "sources": sources})
    assert response.status_code == 200
    payload = response.json()
    assert [source["kind"] for source in payload["verify_sources"]] == ["named_media", "community_post"]
    assert [ref["kind"] for ref in payload["claims"][0]["supports"]] == ["named_media", "community_post"]
    assert payload["claims"][0]["label"] == "有支援"


def test_src05_rumor_kind_is_rejected(client: TestClient) -> None:
    with pytest.raises(ValueError):
        run_verify(CLAIM, [UserSource("s1", SAME, "rumor", DATE)])  # type: ignore[arg-type]
    body = {"text": CLAIM, "sources": [{"source_id": "s1", "text": SAME, "kind": "rumor", "date": DATE}]}
    response = client.post("/api/v2/verify", json=body)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "INVALID_INPUT"


@pytest.mark.parametrize("builder", [i18n._zh, i18n._en])
def test_i18n_catalog_literals_have_no_duplicate_keys(builder: object) -> None:
    tree = ast.parse(textwrap.dedent(inspect.getsource(builder)))  # type: ignore[arg-type]
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            keys = [key.value for key in node.keys if isinstance(key, ast.Constant)]
            assert len(keys) == len(set(keys)), sorted({key for key in keys if keys.count(key) > 1})


def test_verify_endpoint_without_sources(client: TestClient) -> None:
    payload = client.post("/api/v2/verify", json={"text": CLAIM}).json()
    assert payload["claims"][0]["label"] in FOUR_STATES
    assert payload["claims"][0]["label"] == "證據不足"


def test_verify_endpoint_rejects_bad_input(client: TestClient) -> None:
    duplicate = {"text": CLAIM, "sources": [{"source_id": "s1", "text": SAME}, {"source_id": "s1", "text": SAME}]}
    response = client.post("/api/v2/verify", json=duplicate)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VERIFY_SOURCE_ID_DUPLICATE"
    assert client.post("/api/v2/verify", json={"text": "   "}).json()["detail"]["code"] == "VERIFY_TEXT_EMPTY"
    assert client.post("/api/v2/verify", json={"text": CLAIM, "sources": [{"source_id": "s1", "kind": "rumor"}]}).status_code == 422


def test_signature_endpoint(client: TestClient) -> None:
    body = {"text": CLAIM, "sources": [{"source_id": "s1", "text": SAME, "kind": "official", "date": "2024-01-02"}]}
    response = client.post("/api/v2/verify/signature", json=body)
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    payload = response.json()
    assert set(payload) == {"verify_report", "verify_archive"}
    archive = payload["verify_archive"]
    assert set(archive) == ARCHIVE_KEYS
    assert archive_matches(archive, CLAIM)
    assert datetime.fromisoformat(archive["created_at"]).tzinfo is not None
