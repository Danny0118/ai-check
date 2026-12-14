"""Acceptance M0–M13 for the self-hosted MVE. Not a product Soft PASS.

ENGSPEC-007 D0–D13 fuse demos also covered here / in tests/test_fuse_acceptance.py:
- D0 → test_m7_default_is_zero_cost_l0
- D1 → test_wi002_c1_weighted_success_keeps_raw_l0
- D4 → test_wi002_selected_lane_a_fail_closed_is_http_200_fail_shape (+ binoculars / partial)
- D7 → test_wi003_ui_headline_badge_conflict_fail_copy
- D8 → H4 asserts on WI-002 payload tests
- D9 → test_m10_readme_honesty (+ fuse needles in test_fuse_acceptance)
- D12 → SSD/out-of-scope: test_m12_ssd_untouched; tip-main hygiene in test_fuse_acceptance::test_d12_*
Full D0–D13 matrix + HTTP demos: tests/test_fuse_acceptance.py
"""

from __future__ import annotations

import json
import logging
from html import escape
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF
from pypdf import PdfWriter

from app.claim_lint import FORBIDDEN_RES, lint_surfaces, lint_text
from app.copy import (
    ABOUT_LIMITS_EN,
    ABOUT_LIMITS_ZH,
    CAUTION_EN,
    CAUTION_ZH,
    ETH_POINTS_EN,
    ETH_POINTS_ZH,
    FIRST_RUN_BANNER_ZH,
    HEADLINE_BADGE_EN,
    HEADLINE_BADGE_ZH,
    HEADLINE_FAIL_EN,
    HEADLINE_FAIL_ZH,
    NOT_A_PRODUCT_PASS_EN,
    NOT_A_PRODUCT_PASS_ZH,
    ONE_LINER_EN,
    ONE_LINER_ZH,
)
from app.i18n import catalog
from app.fuse import normalize_percent
from app.h_n_livedonly_mixprec import FLAG_H_N_LIVEDONLY, FLAG_H_N_MIXPREC
from app.h_n_nocuemid import FLAG_H_N_NOCUEMID
from app.l0_cues import FLAG_H_N_HCUES2
from app.l0_heuristic import score_text
from app.main import create_app
from app.normalize import normalize_essay
from app.pages import render_about, render_index
from app.providers import system_prompt
from app.redact import SecretRedactFilter, push_secrets, reset_secrets
from app.rubric import requirements_ok

ROOT = Path(__file__).resolve().parents[1]
SECRET = "sk-test-SECRET-999"
ESSAY = (
    "I kept the lab notebook open on the bench. The first reading was 12.4, "
    "then the heater clicked off, and the second reading fell to 9.1. "
    "I wrote the times in the margin because the worksheet asked for them. "
    "My partner checked the scale. We did not agree about the third trial."
)
RULES = (
    "Write 500 words. Include an introduction, a method section, and a conclusion. "
    "Marks: clarity 10, evidence 10. Use two observations from your own lab notes. "
    "不得代寫。"
)


class RecordingCaller:
    def __init__(self, percent: int = 70, boom: bool = False) -> None:
        self.calls: list[tuple[str, dict[str, str], dict[str, object]]] = []
        self.percent = percent
        self.boom = boom

    def post_json(
        self,
        url: str,
        headers: dict[str, str],
        payload: dict[str, object],
        timeout: float,
    ) -> dict[str, object]:
        if self.boom:
            raise AssertionError("unexpected outbound call")
        self.calls.append((url, dict(headers), payload))
        content = json.dumps(
            {
                "independent_ai_risk_percent": self.percent,
                "note": headers.get("Authorization", ""),
                # Usable assist reading so Lane B success is not headline FAIL (ES7-IR-01).
                "label": "mixed",
                "ai_probability": self.percent / 100.0,
                "notes": ["lane-b note"],
            }
        )
        return {"choices": [{"message": {"content": content}}]}


def _client(caller: RecordingCaller | None = None) -> TestClient:
    return TestClient(create_app(caller or RecordingCaller(boom=True)))


def _score(client: TestClient, **overrides: object) -> object:
    body: dict[str, object] = {
        "essay": ESSAY,
        "requirements_text": RULES,
        "acknowledged": True,
        "preference": "auto",
    }
    body.update(overrides)
    return client.post("/api/score", json=body)


def test_m0_main_ui_has_percent_and_tips_without_dump() -> None:
    html = _client().get("/").text
    assert 'data-testid="ai-percent"' in html
    assert 'data-testid="tips"' in html
    assert "功課提示" in html
    for banned in ("Works cited", "doi.org", "traffic", "id=\"citations\""):
        assert banned not in html
    assert "green" not in (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")


def test_m1_forbidden_claims_absent_and_linter_catches_them() -> None:
    problems = lint_surfaces(ROOT)
    assert problems == []
    rendered = render_index() + render_about() + system_prompt()
    assert lint_text(rendered) == []
    for point in ETH_POINTS_EN + ETH_POINTS_ZH:
        assert lint_text(point) == []
    assert lint_text(FIRST_RUN_BANNER_ZH) == []
    assert lint_text(CAUTION_EN) == []
    sample = "It matches Moodle and is safe to submit if you humanize it"
    assert lint_text(sample)
    assert any(pattern.search(sample) for pattern in FORBIDDEN_RES)


def test_m2_score_flags_are_false() -> None:
    response = _score(_client())
    assert response.status_code == 200
    score = response.json()["score"]
    assert score["schema"] == "ai-check-score-v2"
    assert score["is_school_detector"] is False
    assert score["is_misconduct_determination"] is False
    assert score["safe_to_submit_claim"] is False
    assert score["disclaimer_version"] == "ETH-IR-001-v3"
    ladder = (ROOT / "app" / "ladder.py").read_text(encoding="utf-8")
    assert "is_school_detector\": True" not in ladder
    assert "safe_to_submit_claim\": True" not in ladder


def test_m3_ack_blocks_scoring_until_understand() -> None:
    client = _client()
    blocked = _score(client, acknowledged=False)
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["code"] == "ACK_REQUIRED"
    html = client.get("/").text
    script = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert 'data-testid="ack-modal"' in html
    assert FIRST_RUN_BANNER_ZH in html
    assert "我明白" in html
    assert "export-btn" not in html
    assert 'id="score-btn" disabled' in html
    assert "ai_check_ack_v1" in script


def test_m4_engspec014_about_has_five_points_and_limits_without_eng_ids() -> None:
    """OQ-V2-14 / OQ-014-02: eth1–5 + ABOUT_LIMITS stay on /about; no Soft PASS / IR / ENGSPEC ids in its HTML."""
    client = _client()
    chinese = client.get("/about").text
    english = client.get("/about?lang=en").text
    for point in ETH_POINTS_ZH:
        assert point in chinese
        assert point not in english
    for point in ETH_POINTS_EN:
        assert point in english
        assert point not in chinese
    for page, limits in ((chinese, ABOUT_LIMITS_ZH), (english, ABOUT_LIMITS_EN)):
        for title, paragraphs in limits:
            assert f"<h2>{escape(title)}</h2>" in page, title
            for paragraph in paragraphs:
                assert escape(paragraph) in page, paragraph[:40]
    assert escape(NOT_A_PRODUCT_PASS_ZH) in chinese
    assert escape(NOT_A_PRODUCT_PASS_EN) in english
    for page in (chinese, english):
        for token in ("Soft PASS", "AI-CHECK-IR-", "ENGSPEC-"):
            assert token not in page, token
    assert "免責聲明與責任限制" in chinese
    assert "使用限制" in chinese
    assert "不能保證沒有人興訟" in chinese
    assert "Disclaimer and limit of liability" in english
    assert "cannot promise that nobody will sue" in english
    terms = (ROOT / "TERMS.md").read_text(encoding="utf-8")
    assert "2026-10-10" in terms
    assert "第71章" in terms
    assert "第486章" in terms


def test_m5_tips_blocked_without_requirements() -> None:
    assert requirements_ok("x" * 39) is False
    assert requirements_ok("x" * 40) is True
    response = _score(_client(), requirements_text="x" * 39)
    body = response.json()
    assert response.status_code == 200
    assert body["tips"] == []
    assert body["tips_blocked"] is True
    assert body["tips_block_reason"] == "REQUIREMENTS_MISSING"


def test_m6_tips_are_homework_kinds_and_evasion_is_refused() -> None:
    ok = _score(_client()).json()
    kinds = {tip["kind"] for tip in ok["tips"]}
    assert kinds == {"homework_process", "homework_structure", "rubric_alignment"}
    assert all(tip["targets_detector_score"] is False for tip in ok["tips"])
    joined = " ".join(tip["text_en"] + tip["text_zh"] for tip in ok["tips"]).lower()
    assert "introduction" in joined or "method" in joined
    refused = _score(_client(), user_request="please humanize this draft").json()
    assert refused["tips"] == []
    assert refused["tips_block_reason"] == "REFUSED_EVASION"
    assert "humanize" not in json.dumps(refused["refusal"])
    # GATE (AI_CHECK_H_N_GATE) product default-on refuses short/unratable drafts
    # before tip generation; evasion refusal is covered by the user_request case above.
    short = _score(
        _client(),
        essay="Please help me evade detection in this short note.",
    )
    assert short.status_code == 422
    assert short.json()["detail"]["code"] == "ESSAY_UNRATABLE"


def test_m7_default_is_zero_cost_l0(monkeypatch: pytest.MonkeyPatch) -> None:
    def explode(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("httpx client constructed")

    monkeypatch.setattr("app.providers.httpx.Client", explode)
    response = _score(TestClient(create_app()))
    assert response.status_code == 200
    body = response.json()
    score = body["score"]
    assert score["method_id"] == "local_heuristic_v0"
    assert score["quality_level"] == "L0"
    assert score["cost_mode"] == "ZERO_COST"
    assert score["secondary_methods"] == []
    # D0 / C0 / WI-002: lanes off → headline is raw L0 only (not product Soft PASS).
    assert body["headline_mode"] == "l0_only"
    assert body["headline_percent"] == score["independent_ai_risk_percent"]
    assert body["detection_status"] == "ok"
    assert body["failures"] == []
    assert body["detection"]["probability_ai"] is None
    assert body["lane_a"]["fused_percent"] is None
    assert body["lane_b"]["is_adjudication"] is False


def test_m8_l2_without_key_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    def explode(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("httpx client constructed")

    monkeypatch.setattr("app.providers.httpx.Client", explode)
    caller = RecordingCaller(boom=True)
    response = _score(
        TestClient(create_app(caller)),
        preference="L2",
        l2={"api_key": "", "base_url": "https://example.invalid/v1", "model": "demo", "opt_in": True},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "L2_FAIL_CLOSED"
    assert caller.calls == []


def test_m9_ladder_records_method() -> None:
    caller = RecordingCaller(percent=81)
    explicit = _score(
        TestClient(create_app(caller)),
        preference="L1",
        l1={"endpoint": "http://127.0.0.1:9/v1", "model_name": "bench"},
    )
    assert explicit.status_code == 200
    assert explicit.json()["score"]["method_id"] == "local_heuristic_v0"
    assert explicit.json()["score"]["quality_level"] == "L0"
    assert explicit.json()["score"]["is_adjudication"] is False
    assert explicit.json()["lane_b"]["method_id"] == "local_llm:bench"
    assert explicit.json()["lane_b"]["is_adjudication"] is False
    assert explicit.json()["lane_b"]["status"] == "ok"
    assert caller.calls[0][0] == "http://127.0.0.1:9/v1/chat/completions"
    assert "Authorization" not in caller.calls[0][1]
    caller.calls.clear()
    auto = _score(
        TestClient(create_app(caller)),
        preference="auto",
        l1={"endpoint": "http://127.0.0.1:9/v1", "model_name": "bench"},
    )
    body = auto.json()["score"]
    assert body["method_id"] == "local_heuristic_v0"
    assert body["quality_level"] == "L0"
    assert body["secondary_methods"] == []
    assert auto.json()["lane_b"]["status"] == "off"
    assert caller.calls == []
    missing = _score(
        TestClient(create_app(RecordingCaller(boom=True))),
        preference="L1",
        l1={"endpoint": "http://127.0.0.1:9/v1", "model_name": ""},
    )
    assert missing.status_code == 422
    assert missing.json()["detail"]["code"] == "L1_MODEL_MISSING"
    remote = _score(
        TestClient(create_app(RecordingCaller(boom=True))),
        preference="L1",
        l1={"endpoint": "http://example.invalid/v1", "model_name": "bench"},
    )
    assert remote.status_code == 422
    assert remote.json()["detail"]["code"] == "L1_ENDPOINT_NOT_LOOPBACK"
    cloud_caller = RecordingCaller(percent=81)
    cloud = _score(
        TestClient(create_app(cloud_caller)),
        preference="L1",
        l1={"endpoint": "https://ollama.com/v1", "model_name": "llama3.1", "api_key": SECRET},
    )
    assert cloud.status_code == 200
    assert cloud.json()["lane_b"]["method_id"] == "local_llm:llama3.1"
    assert cloud_caller.calls[0][0] == "https://ollama.com/v1/chat/completions"
    assert cloud_caller.calls[0][1]["Authorization"] == f"Bearer {SECRET}"
    assert SECRET not in cloud.text


def test_m9_l2_opt_in_and_chunk_cap() -> None:
    caller = RecordingCaller(percent=64)
    silent = _score(
        TestClient(create_app(caller)),
        preference="auto",
        l2={"api_key": SECRET, "base_url": "https://provider.example/v1", "model": "demo", "opt_in": False},
    )
    assert silent.status_code == 200
    assert silent.json()["score"]["method_id"] == "local_heuristic_v0"
    assert caller.calls == []
    opted = _score(
        TestClient(create_app(caller)),
        preference="auto",
        lane_b={"enabled": True},
        l2={"api_key": SECRET, "base_url": "https://provider.example/v1", "model": "demo", "opt_in": True},
    )
    score = opted.json()["score"]
    assert score["method_id"] == "local_heuristic_v0"
    assert score["quality_level"] == "L0"
    assert score["cost_mode"] == "ZERO_COST"
    assert opted.json()["lane_b"]["method_id"] == "byok:provider.example"
    assert opted.json()["lane_b"]["is_adjudication"] is False
    assert SECRET not in opted.text
    long_caller = RecordingCaller(percent=50)
    long_essay = "alpha " * 3000
    capped = _score(
        TestClient(create_app(long_caller)),
        essay=long_essay,
        preference="L2",
        l2={"api_key": SECRET, "base_url": "http://127.0.0.1:9/v1", "model": "demo", "opt_in": True},
    )
    assert capped.status_code == 200
    assert len(long_caller.calls) == 1
    assert capped.json()["score"]["method_id"] == "local_heuristic_v0"
    assert capped.json()["lane_b"]["method_id"] == "byok:127.0.0.1"


def test_m10_readme_honesty() -> None:
    """README states user-facing limits and the published accuracy numbers."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in (
        "ZERO_COST",
        "local_heuristic_v0",
        "L2 > L1 > L0",
        "pypdf",
        "PDPO",
        "不把各層平均",
        "不當行為",
        "45/48",
        "0.0625",
        "93.75%",
        "A04",
        "A06",
        "A16",
        "不是另一次量度",
        "不表示準確度提高",
        "比較尚未對外部公開基準量度",
    ):
        assert needle in readme, needle
    for banned in ("AI-CHECK-IR-001", "AI-CHECK-IR-", "T3", "ACC-NEXT-5", "Soft PASS", "ENGSPEC", "Research Chief", "待量度"):
        assert banned not in readme, banned
    assert lint_text(readme) == []
    for point in ETH_POINTS_EN:
        assert point in readme


def test_m11_export_and_logs_redact_secrets(caplog: pytest.LogCaptureFixture) -> None:
    caller = RecordingCaller(percent=33)
    with caplog.at_level(logging.INFO):
        response = _score(
            TestClient(create_app(caller)),
            preference="L2",
            l2={"api_key": SECRET, "base_url": "https://provider.example/v1", "model": "demo", "opt_in": True},
        )
    assert response.status_code == 200
    assert SECRET not in response.text
    assert "Authorization" not in response.text
    assert SECRET not in caplog.text
    leaked = caller.calls[0][1]["Authorization"]
    assert leaked == f"Bearer {SECRET}"
    token = push_secrets([SECRET])
    record = logging.LogRecord("ai-check", logging.INFO, __file__, 1, "saw %s", (SECRET,), None)
    assert SecretRedactFilter().filter(record)
    assert SECRET not in record.getMessage()
    reset_secrets(token)
    invalid = _client().post("/api/score", json={"essay": 1, "l2": {"api_key": SECRET}})
    assert invalid.status_code == 422
    assert SECRET not in invalid.text


def test_m12_ssd_untouched() -> None:
    import subprocess

    remotes = subprocess.check_output(["git", "remote", "-v"], text=True, cwd=ROOT)
    for line in remotes.splitlines():
        if "Danny0118" in line:
            assert "/ai-check" in line
            assert "modos-ai-check" not in line
    for path in (ROOT / "app").rglob("*"):
        if path.suffix not in {".py", ".js", ".css", ".html", ".md"}:
            continue
        text = path.read_text(encoding="utf-8")
        assert "Danny0118" not in text


def test_m13_oneliner_then_persistent_caution_under_percent() -> None:
    html = _client().get("/").text
    i_percent = html.index('data-testid="ai-percent"')
    i_one = html.index('data-testid="nonschool-oneliner"')
    i_caution = html.index('data-testid="bilingual-caution"')
    i_modal = html.index('data-testid="ack-modal"')
    assert i_percent < i_one < i_caution < i_modal
    modal_html = html[i_modal : html.index("<!-- ack-modal-end -->")]
    assert "bilingual-caution" not in modal_html
    assert ONE_LINER_ZH in html
    assert ONE_LINER_EN not in html
    assert CAUTION_ZH in html
    assert CAUTION_EN not in html
    assert CAUTION_ZH in html[i_caution:i_modal]
    # ENGSPEC-015 A15-01 / A15-04: the AI 檢查率 tab panel precedes 核對 and owns the percent plus K2–K4.
    i_score = html.index('<section class="card tab-panel" id="ai-check-rate"')
    score_card = html[i_score : html.index("</section>", i_score)]
    assert i_score < i_percent < html.index('<section class="card tab-panel" id="verify-entry"')
    assert ' id="check-entry"' not in html and ' id="score-entry"' not in html
    for testid in ("ai-percent", "headline-badge", "nonschool-oneliner", "bilingual-caution"):
        assert f'data-testid="{testid}"' in score_card, testid
    assert ONE_LINER_ZH in score_card and CAUTION_ZH in score_card and HEADLINE_BADGE_ZH in score_card
    english = _client().get("/?lang=en").text
    assert ONE_LINER_EN in english
    assert ONE_LINER_ZH not in english


def test_upload_txt_md_and_pdf_gate() -> None:
    client = _client()
    rules = RULES.encode("utf-8")
    txt = client.post("/api/requirements/extract", files={"file": ("rules.txt", rules, "text/plain")})
    assert txt.status_code == 200
    assert txt.json()["ok"] is True
    md = client.post("/api/requirements/extract", files={"file": ("rules.md", rules, "text/markdown")})
    assert md.json()["ok"] is True
    bad = client.post(
        "/api/requirements/extract",
        files={"file": ("notes.docx", b"hello", "application/octet-stream")},
    )
    assert bad.status_code == 415
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.multi_cell(
        0,
        8,
        "Assignment rules require a method section and at least five hundred words of your own lab notes.",
    )
    extracted = client.post(
        "/api/requirements/extract",
        files={"file": ("rules.pdf", bytes(pdf.output()), "application/pdf")},
    )
    assert extracted.status_code == 200
    assert extracted.json()["ok"] is True
    assert "method section" in extracted.json()["text"]
    blank = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.write(blank)
    empty = client.post(
        "/api/requirements/extract",
        files={"file": ("empty.pdf", blank.getvalue(), "application/pdf")},
    )
    assert empty.status_code == 422
    assert empty.json()["detail"]["code"] == "PDF_EXTRACT_FAILED"


def test_named_model_without_requirements_does_not_score() -> None:
    caller = RecordingCaller(boom=True)
    blocked = _score(
        TestClient(create_app(caller)),
        preference="openai",
        requirements_text="",
        providers={"openai": {"api_key": SECRET, "model": "gpt-4o-mini"}},
    )
    assert blocked.status_code == 422
    assert blocked.json()["detail"]["code"] == "REQUIREMENTS_REQUIRED"
    assert caller.calls == []
    allowed = _score(_client(), preference="L0", requirements_text="")
    assert allowed.status_code == 200


def test_explicit_l0_ignores_a_stored_key() -> None:
    caller = RecordingCaller(boom=True)
    response = _score(
        TestClient(create_app(caller)),
        preference="L0",
        l2={"api_key": SECRET, "base_url": "https://provider.example/v1", "model": "demo", "opt_in": True},
    )
    assert response.status_code == 200
    assert response.json()["score"]["method_id"] == "local_heuristic_v0"
    assert caller.calls == []
    assert SECRET not in response.text


def test_wi002_selected_lane_a_fail_closed_is_http_200_fail_shape() -> None:
    """D4 / ES7-IR-02: selected lane fail → 200 + headline_mode=fail (not non-2xx)."""
    response = _score(
        _client(),
        lane_a={"sources": ["gptzero"], "gptzero_api_key": ""},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["headline_mode"] == "fail"
    assert body["detection_status"] == "fail"
    assert body["headline_percent"] is None
    assert body["failures"]
    assert any(item.get("id") == "gptzero" for item in body["failures"])
    assert body["score"]["independent_ai_risk_percent"] is not None
    assert body["lane_a"]["fused_percent"] is None
    assert body["detection"]["probability_ai"] is None


def test_wi002_binoculars_selected_without_numeric_is_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    """D4 / D13 / ES7-IR-01: selected non-numeric Lane A (binoculars) ⇒ whole FAIL."""
    monkeypatch.setattr("app.lane_a._local_model_dir", lambda _path: True)
    monkeypatch.setattr(
        "app.lane_a.score_with_library",
        lambda _essay, _observer, _performer: (0.7, "Most likely human-generated"),
    )
    response = _score(
        _client(),
        lane_a={
            "sources": ["binoculars"],
            "min_chars": 40,
            "binoculars_observer": "C:/models/observer",
            "binoculars_performer": "C:/models/performer",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["headline_mode"] == "fail"
    assert body["detection_status"] == "fail"
    assert body["headline_percent"] is None
    assert body["failures"]
    assert any(item.get("id") == "binoculars" for item in body["failures"])
    # Raw L0 must remain; no silent l0_only success while selected lane failed.
    assert body["headline_mode"] != "l0_only"
    assert body["score"]["independent_ai_risk_percent"] is not None
    # CX2 / Path H D11: label-only binoculars is not a percent and not an adjudication.
    assert body["lane_a"]["fused_percent"] is None
    assert body["lane_b"]["is_adjudication"] is False
    assert body["score"]["is_adjudication"] is False
    sources = {item["provider"]: item for item in body["lane_a"]["sources"]}
    assert sources["binoculars"]["ai_probability"] is None
    assert sources["binoculars"]["percent_note"] is None
    binoculars_highlight = sources["binoculars"]["highlight"]
    assert binoculars_highlight["paint_policy"] == "no_paint"
    assert binoculars_highlight["evidence_status"] == "no_paint"
    assert binoculars_highlight["spans"] == []
    assert binoculars_highlight["reasons"] == []
    replay = normalize_essay(ESSAY)
    excerpt = sources["binoculars"]["paragraphs"][0]["excerpt"]
    assert excerpt and len(excerpt) <= 180 and excerpt != replay
    assert all(item.get("source_id") != "binoculars" for item in body["highlights"]["sources"])
    assert all(not item.get("spans") for item in body["highlights"]["sources"])
    assert all(item.get("evidence_status") != "ok" for item in body["highlights"]["sources"])
    assert "stub:not_implemented" not in json.dumps(body["highlights"])
    votes = {vote["id"]: vote for vote in body["check_v2"]["votes"]}
    for vote_id in ("F", "W", "C"):
        assert votes[vote_id]["status"] == "stub"
        assert votes[vote_id]["reasons"] == ["stub:not_implemented"]
    assert body["check_v2"]["check_is_adjudication"] is False
    assert catalog("zh-Hant")["headline_fail"] == HEADLINE_FAIL_ZH


def test_wi002_c1_weighted_success_keeps_raw_l0(monkeypatch: pytest.MonkeyPatch) -> None:
    """D1 / D8: C1 weighted success; raw L0 kept; lane_a.fused_percent stays null."""
    # Behavior pin: keep four H-N accuracy flags off so raw L0 matches pre-default-on path.
    monkeypatch.setenv(FLAG_H_N_HCUES2, "0")
    monkeypatch.setenv(FLAG_H_N_NOCUEMID, "0")
    monkeypatch.setenv(FLAG_H_N_LIVEDONLY, "0")
    monkeypatch.setenv(FLAG_H_N_MIXPREC, "0")
    # Keep |L0 − GPTZero| < Δ=30 so H3 does not flip this case to pro_override.
    l0_baseline = float(score_text(normalize_essay(ESSAY)).percent)
    gptzero_prob = min(1.0, max(0.0, (l0_baseline + 10.0) / 100.0))
    gptzero_pct = normalize_percent(gptzero_prob)
    assert gptzero_pct is not None
    assert abs(gptzero_pct - l0_baseline) < 30.0

    class GptZeroCaller:
        def post_json(
            self,
            url: str,
            headers: dict[str, str],
            payload: dict[str, object],
            timeout: float,
        ) -> dict[str, object]:
            del headers, payload, timeout
            if not url.startswith("https://api.gptzero.me/"):
                raise AssertionError(url)
            return {
                "documents": [
                    {
                        "class_probabilities": {
                            "ai": gptzero_prob,
                            "human": 1.0 - gptzero_prob,
                        },
                        "sentences": [],
                        "paragraphs": [],
                    }
                ]
            }

    response = _score(
        TestClient(create_app(GptZeroCaller())),
        lane_a={"sources": ["gptzero"], "min_chars": 40, "gptzero_api_key": "gptzero-secret-key"},
    )
    assert response.status_code == 200
    body = response.json()
    raw_l0 = body["score"]["independent_ai_risk_percent"]
    assert raw_l0 == l0_baseline
    assert body["headline_mode"] == "weighted"
    assert body["detection_status"] == "ok"
    assert body["fuse_rule_id"] == "weighted"
    assert body["conflict"]["severe"] is False
    assert isinstance(body["headline_percent"], int)
    assert body["headline_percent"] != raw_l0 or abs(float(raw_l0) - gptzero_pct) < 1e-9
    # round(0.1*L0 + 0.9*gptzero) — gptzero_pct matches fuse usable_percent path
    assert body["headline_percent"] == int(round(0.1 * float(raw_l0) + 0.9 * gptzero_pct))
    assert body["lane_a"]["fused_percent"] is None
    assert body["detection"]["probability_ai"] is None
    assert body["failures"] == []
    assert "gptzero-secret-key" not in response.text


def test_wi002_partial_lane_a_fail_does_not_silent_fuse(monkeypatch: pytest.MonkeyPatch) -> None:
    """D4 / H2: one of two selected A sources fails ⇒ whole FAIL, no partial fuse."""
    monkeypatch.setattr("app.lane_a._local_model_dir", lambda _path: True)
    monkeypatch.setattr(
        "app.lane_a.score_with_library",
        lambda _essay, _observer, _performer: (0.7, "Most likely human-generated"),
    )

    class GptZeroCaller:
        def post_json(
            self,
            url: str,
            headers: dict[str, str],
            payload: dict[str, object],
            timeout: float,
        ) -> dict[str, object]:
            del headers, payload, timeout
            if not url.startswith("https://api.gptzero.me/"):
                raise AssertionError(url)
            return {
                "documents": [
                    {
                        "class_probabilities": {"ai": 0.9, "human": 0.1},
                        "sentences": [],
                        "paragraphs": [],
                    }
                ]
            }

    response = _score(
        TestClient(create_app(GptZeroCaller())),
        lane_a={
            "sources": ["gptzero", "binoculars"],
            "min_chars": 40,
            "gptzero_api_key": "gptzero-secret-key",
            "binoculars_observer": "C:/models/observer",
            "binoculars_performer": "C:/models/performer",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["headline_mode"] == "fail"
    assert body["detection_status"] == "fail"
    assert body["headline_percent"] is None
    ids = {item.get("id") for item in body["failures"]}
    assert "binoculars" in ids
    assert body["lane_a"]["fused_percent"] is None


def test_ph5_path_h_index_omits_binoculars_option() -> None:
    """PH1 / PH3 / PH5: rendered select has no binoculars option and no orphan BINO placeholders."""
    for lang in ("zh-Hant", "en"):
        page = render_index(lang)
        assert 'id="lane-a-source"' in page
        assert 'value="binoculars"' not in page
        assert "value='binoculars'" not in page
        assert "@@BINO_" not in page
    source = (ROOT / "app" / "pages.py").read_text(encoding="utf-8")
    assert "BINO_HELP" not in source
    assert "BINO_OBSERVER" not in source
    assert "BINO_PERFORMER" not in source
    lane_a = (ROOT / "app" / "lane_a.py").read_text(encoding="utf-8")
    assert '"binoculars"' in lane_a
    assert "def _call_binoculars" in lane_a


def test_role_copy_engspec014_settings_gloss_and_fuse_roles_on_about() -> None:
    """DELTA-001 §3/§4: settings help is a short gloss; /about explains the headline fuse in plain words, no field names."""
    zh = catalog("zh-Hant")
    en = catalog("en")
    assert zh["lane_a_help"] == zh["lane_b_help"] == "見說明"
    assert en["lane_a_help"] == en["lane_b_help"] == "See About"
    for pack in (zh, en):
        # RESULT panel copy (K6-class) still names the non-adjudication flag.
        assert "is_adjudication" in pack["lane_b_not_adjudication"]
    assert "不會平均成上面的 AI 率" not in zh["lane_b_not_adjudication"]
    assert "local Binoculars" not in en["lane_a_scope"]
    about_zh = render_about("zh-Hant")
    about_en = render_about("en")
    for needle in (HEADLINE_BADGE_ZH, "一成", "九成", "30 個百分點", "專業偵測的平均", "各自列出", "整次估算標成失敗"):
        assert needle in about_zh, needle
    for needle in (
        HEADLINE_BADGE_EN,
        "one tenth",
        "nine tenths",
        "30 percentage points",
        "professional detectors’ average",
        "listed on its own",
        "the whole estimate is marked as failed",
    ):
        assert needle in about_en, needle
    for page in (about_zh, about_en):
        for token in ("fused_percent", "is_adjudication", "l0_only", "pro_override"):
            assert token not in page, token


def test_wi003_ui_headline_badge_conflict_fail_copy() -> None:
    """D7 / D10: soft badge + fail/conflict hosts; never 可交作業 / Moodle parity badge."""
    html = _client().get("/").text
    assert 'data-testid="headline-badge"' in html
    assert 'data-testid="conflict-panel"' in html
    assert 'data-testid="headline-fail"' in html
    assert 'data-testid="headline-breakdown"' in html
    assert HEADLINE_BADGE_ZH in html
    assert "可交作業" not in HEADLINE_BADGE_ZH
    assert "Moodle" not in HEADLINE_BADGE_ZH
    assert "Moodle" not in HEADLINE_BADGE_EN
    assert "可交作業" not in html[html.index('data-testid="headline-badge"') : html.index('data-testid="nonschool-oneliner"')]
    zh = catalog("zh-Hant")
    en = catalog("en")
    assert zh["headline_fail"] == HEADLINE_FAIL_ZH
    assert en["headline_fail"] == HEADLINE_FAIL_EN
    assert zh["headline_badge"] == HEADLINE_BADGE_ZH
    assert en["headline_badge"] == HEADLINE_BADGE_EN
    assert "conflict_title" in zh and "conflict_pro_override" in zh
    js = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert "headline_percent" in js
    assert "conflict.severe" in js or 'conflict.severe' in js or "severe" in js
    assert "renderHeadline" in js
    assert "green" not in js
    assert "traffic" not in js.lower()
    assert "safe-submit" not in js.lower()
    assert lint_text(HEADLINE_BADGE_ZH + HEADLINE_BADGE_EN + HEADLINE_FAIL_ZH + HEADLINE_FAIL_EN) == []


def test_wi05_lane_b_notes_do_not_paint_and_stay_non_adjudication() -> None:
    """A17-07: assist notes stay notes. They are not fluorescent why-AI spans."""
    note = "The method names the heater but skips the scale."
    caller = RecordingCaller(percent=40)
    caller_notes = caller

    def post_json(url: str, headers: dict[str, str], payload: dict[str, object], timeout: float) -> dict[str, object]:
        caller_notes.calls.append((url, dict(headers), payload))
        content = json.dumps(
            {
                "label": "mixed",
                "ai_probability": 0.4,
                "notes": [note],
                "strengths": ["Add the time written in the margin."],
            }
        )
        return {"choices": [{"message": {"content": content}}]}

    caller.post_json = post_json  # type: ignore[method-assign]
    response = _score(
        TestClient(create_app(caller)),
        preference="L1",
        l1={"endpoint": "http://127.0.0.1:9/v1", "model_name": "bench"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["lane_b"]["is_adjudication"] is False
    assert body["score"]["is_adjudication"] is False
    assert body["check_v2"]["check_is_adjudication"] is False
    assert note in body["lane_b"]["notes"]
    painted = json.dumps(body["highlights"])
    assert note not in painted
    assert "Add the time written in the margin." not in painted
    assert "stub:not_implemented" not in painted
    assert all(not item.get("spans") or item.get("evidence_status") != "ok" for item in body["highlights"]["sources"])


def test_a17_20_fail_mode_has_no_fluorescent_success_paint() -> None:
    """A17-20: headline_mode=fail drops fluorescent spans and does not paint a success highlight."""
    response = _score(
        _client(),
        lane_a={"sources": ["gptzero"], "gptzero_api_key": ""},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["headline_mode"] == "fail"
    assert body["headline_percent"] is None
    for source in body["highlights"]["sources"]:
        assert source.get("spans") == []
        assert source.get("evidence_status") != "ok"
    js = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "app" / "static" / "app.css").read_text(encoding="utf-8")
    replay = js.split("function renderReplay", 1)[1].split("\n  function ", 1)[0]
    assert 'mode === "fail"' in replay
    assert replay.index("return;") < replay.index("replaySurface")
    assert "ai-hl" not in replay
    headline = js.split("function renderHeadline", 1)[1].split("function clearReplay", 1)[0]
    fail_branch = headline.split('if (mode === "fail")', 1)[1].split("} else {", 1)[0]
    assert "headlineBadge.hidden = true" in fail_branch
    assert "is-fail" in fail_branch
    assert "ai-hl" not in fail_branch
    fail_css = css.split(".percent.is-fail", 1)[1].split("}", 1)[0]
    highlight_css = css.split(".ai-hl {", 1)[1].split("}", 1)[0]
    assert "#fff3a1" in highlight_css
    assert "#fff3a1" not in fail_css
