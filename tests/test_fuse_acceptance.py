"""ENGSPEC-007 / AI-CHECK-IMPL-007 acceptance: D0–D13.

Soft PASS (engineering) ≠ product Soft PASS.

Coverage map (evidence = this file + cross-refs):
| ID  | Intent                                              | Evidence |
|-----|-----------------------------------------------------|----------|
| D0  | C0: no usable externals → l0_only                   | test_d0_* ; tests/test_fuse.py::test_d0_* ; test_acceptance::test_m7_* |
| D1  | C1: L0+Lane A weighted (gap < Δ)                    | test_d1_* ; test_fuse::test_d1_* ; test_acceptance::test_wi002_c1_* |
| D2  | C2: L0+assist weighted                              | test_d2_* ; test_fuse::test_d2_* |
| D3  | C3: L0+A+assist; external mass split equally        | test_d3_* ; test_fuse::test_d3_* |
| D4  | Selected lane fail → HTTP 200 + fail shape (IR-02)  | test_d4_* ; test_acceptance::test_wi002_selected_* / binoculars / partial |
| D5  | Severe gap + usable A → pro_override                | test_d5_* ; test_fuse::test_d5_* |
| D6  | C2 severe gap (no A) keeps weighted + conflict      | test_d6_* ; test_fuse::test_d6_* |
| D7  | Conflict panel UI/copy when severe                  | test_d7_* ; test_acceptance::test_wi003_* |
| D8  | H4: raw L0 retained; fused_percent null; no adj.    | test_d8_* ; WI-002 payload asserts |
| D9  | Docs honesty; no product Soft PASS / Moodle parity  | test_d9_* ; test_acceptance::test_m10_* ; claim_lint ZH |
| D10 | Soft badge = 綜合風險參考; Soft PASS ≠ product Soft PASS | test_d10_* |
| D11 | Weights sum to 1 on fused paths                     | test_d11_* ; test_fuse::test_d11_* |
| D12 | Tip Soft PASS after merge (pin) OR feature-branch lineage from baseline | test_d12_* (git checklist) |
| D13 | Usable = numeric AI% in [0,100] (ES7-IR-01)         | test_d13_* ; test_fuse::test_d13_* |
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.copy import HEADLINE_BADGE_EN, HEADLINE_BADGE_ZH, HEADLINE_FAIL_EN, HEADLINE_FAIL_ZH
from app.fuse import (
    DELTA_PP,
    EXTERNAL_MASS,
    FUSE_RULE_ID,
    W_L0,
    FuseComponent,
    compute_headline,
    is_usable,
)
from app.i18n import catalog
from app.h_n_livedonly_mixprec import FLAG_H_N_LIVEDONLY, FLAG_H_N_MIXPREC
from app.h_n_nocuemid import FLAG_H_N_NOCUEMID
from app.l0_cues import FLAG_H_N_HCUES2
from app.l0_heuristic import score_text
from app.main import attach_highlights, build_headline_fields, create_app
from app.normalize import normalize_essay

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "bdc689170fa338941a9ac3971145acd760f1a913"
POST_MERGE_TIP = "731829f4f207f9cdbae8f14200ec5603725391b4"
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


def _l0_baseline() -> float:
    return float(score_text(normalize_essay(ESSAY)).percent)


def _near_l0_prob(offset_pp: float = 10.0) -> float:
    """Probability for an external source so |L0 − E| < Δ=30 (pure weighted)."""
    l0 = _l0_baseline()
    return min(1.0, max(0.0, (l0 + offset_pp) / 100.0))


def _far_l0_prob() -> float:
    """Probability so gap vs L0 ≥ Δ (pro_override when Lane A usable)."""
    l0 = _l0_baseline()
    # Push toward the far end of [0,100] from L0.
    target = 95.0 if l0 < 50.0 else 5.0
    assert abs(target - l0) >= DELTA_PP
    return target / 100.0


class GptZeroCaller:
    def __init__(self, ai_probability: float) -> None:
        self.ai_probability = ai_probability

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
        p = self.ai_probability
        return {
            "documents": [
                {
                    "class_probabilities": {"ai": p, "human": 1.0 - p},
                    "sentences": [],
                    "paragraphs": [],
                }
            ]
        }


# --- D0 / C0 ---


def test_d0_c0_l0_only_http() -> None:
    """D0: lanes off → headline_mode=l0_only; percent = raw L0."""
    response = _score(_client())
    assert response.status_code == 200
    body = response.json()
    assert body["headline_mode"] == "l0_only"
    assert body["headline_percent"] == body["score"]["independent_ai_risk_percent"]
    assert body["fuse_rule_id"] is None
    assert body["failures"] == []


# --- D1 / C1 ---


def test_d1_c1_weighted_http() -> None:
    """D1: L0 + usable GPTZero, gap < Δ → weighted."""
    p = _near_l0_prob(10.0)
    response = _score(
        TestClient(create_app(GptZeroCaller(p))),
        lane_a={"sources": ["gptzero"], "min_chars": 40, "gptzero_api_key": "gz-key"},
    )
    assert response.status_code == 200
    body = response.json()
    raw_l0 = float(body["score"]["independent_ai_risk_percent"])
    assert body["headline_mode"] == "weighted"
    assert body["fuse_rule_id"] == FUSE_RULE_ID
    assert body["conflict"]["severe"] is False
    assert body["headline_percent"] == int(round(W_L0 * raw_l0 + EXTERNAL_MASS * (p * 100.0)))


# --- D2 / C2 ---


def test_d2_c2_assist_weighted_http(monkeypatch: pytest.MonkeyPatch) -> None:
    """D2: L0 + usable assist (Lane B), gap < Δ → weighted."""
    monkeypatch.setenv(FLAG_H_N_HCUES2, "0")
    monkeypatch.setenv(FLAG_H_N_NOCUEMID, "0")
    monkeypatch.setenv(FLAG_H_N_LIVEDONLY, "0")
    monkeypatch.setenv(FLAG_H_N_MIXPREC, "0")
    l0 = _l0_baseline()
    assist_pct = int(round(min(100, max(0, l0 + 8))))
    response = _score(
        TestClient(create_app(RecordingCaller(percent=assist_pct))),
        preference="L1",
        l1={"endpoint": "http://127.0.0.1:9/v1", "model_name": "bench"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["lane_b"]["status"] == "ok"
    assert body["headline_mode"] == "weighted"
    assert body["fuse_rule_id"] == FUSE_RULE_ID
    assert body["conflict"]["severe"] is False
    assert abs(sum(body["weights"].values()) - 1.0) < 1e-12
    assert body["headline_percent"] == int(round(W_L0 * l0 + EXTERNAL_MASS * float(assist_pct)))


# --- D3 / C3 ---


def test_d3_c3_split_external_mass_http(monkeypatch: pytest.MonkeyPatch) -> None:
    """D3: L0 + A + assist; w_L0=0.1; 0.9 split equally (gap < Δ)."""
    monkeypatch.setenv(FLAG_H_N_HCUES2, "0")
    monkeypatch.setenv(FLAG_H_N_NOCUEMID, "0")
    monkeypatch.setenv(FLAG_H_N_LIVEDONLY, "0")
    monkeypatch.setenv(FLAG_H_N_MIXPREC, "0")
    p = _near_l0_prob(5.0)
    l0 = _l0_baseline()
    assist_pct = int(round(min(100, max(0, l0 + 12))))
    assert abs(assist_pct - l0) < DELTA_PP
    assert abs(p * 100.0 - l0) < DELTA_PP

    class DualCaller(GptZeroCaller):
        def __init__(self) -> None:
            super().__init__(p)
            self.assist = RecordingCaller(percent=assist_pct)

        def post_json(self, url: str, headers: dict[str, str], payload: dict[str, object], timeout: float) -> dict[str, object]:
            if url.startswith("https://api.gptzero.me/"):
                return super().post_json(url, headers, payload, timeout)
            return self.assist.post_json(url, headers, payload, timeout)

    response = _score(
        TestClient(create_app(DualCaller())),
        preference="L1",
        l1={"endpoint": "http://127.0.0.1:9/v1", "model_name": "bench"},
        lane_a={"sources": ["gptzero"], "min_chars": 40, "gptzero_api_key": "gz-key"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["headline_mode"] == "weighted"
    assert body["weights"]["l0"] == W_L0
    assert abs(body["weights"]["gptzero"] - 0.45) < 1e-12
    assert abs(body["weights"]["assist"] - 0.45) < 1e-12
    mean_e = (p * 100.0 + float(assist_pct)) / 2.0
    assert body["headline_percent"] == int(round(W_L0 * l0 + EXTERNAL_MASS * mean_e))


# --- D4 / FAIL ---


def test_d4_selected_lane_fail_http_200_shape() -> None:
    """D4 / ES7-IR-02: selected fail → 200 + headline_mode=fail + null percent + failures[]."""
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
    assert body["headline_mode"] != "l0_only"


# --- D5 / pro_override ---


def test_d5_pro_override_http() -> None:
    """D5: severe gap + usable Lane A → pro_override + weighted audit + conflict.severe."""
    p = _far_l0_prob()
    response = _score(
        TestClient(create_app(GptZeroCaller(p))),
        lane_a={"sources": ["gptzero"], "min_chars": 40, "gptzero_api_key": "gz-key"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["headline_mode"] == "pro_override"
    assert body["fuse_rule_id"] == FUSE_RULE_ID
    assert body["conflict"]["severe"] is True
    assert body["conflict"]["gap_pp"] >= DELTA_PP
    assert body["headline_percent"] == int(round(p * 100.0))
    assert isinstance(body["headline_percent_weighted"], int)
    assert body["lane_a"]["fused_percent"] is None


# --- D6 / C2 severe keeps weighted ---


def test_d6_c2_severe_keeps_weighted_pure() -> None:
    """D6: assist-only severe gap → weighted (not pro_override) + conflict panel data."""
    result = compute_headline(
        FuseComponent(id="l0", role="l0", percent=20.0),
        [FuseComponent(id="assist", role="assist", percent=80.0)],
    )
    assert result["conflict"]["severe"] is True
    assert result["headline_mode"] == "weighted"
    assert result["headline_percent"] == 74
    assert result["headline_percent_weighted"] is None


def test_d6_c2_severe_keeps_weighted_http() -> None:
    """D6 HTTP: Lane B far from L0, no Lane A → weighted + severe conflict."""
    l0 = _l0_baseline()
    assist_pct = 95 if l0 < 50 else 5
    assert abs(assist_pct - l0) >= DELTA_PP
    response = _score(
        TestClient(create_app(RecordingCaller(percent=assist_pct))),
        preference="L1",
        l1={"endpoint": "http://127.0.0.1:9/v1", "model_name": "bench"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["headline_mode"] == "weighted"
    assert body["conflict"]["severe"] is True
    assert body["headline_percent_weighted"] is None


# --- D7 / conflict UI ---


def test_d7_conflict_panel_hosts_and_copy() -> None:
    """D7: visible conflict panel hosts + i18n; JS binds conflict.severe / pro_override."""
    html = _client().get("/").text
    assert 'data-testid="conflict-panel"' in html
    zh = catalog("zh-Hant")
    en = catalog("en")
    for key in ("conflict_title", "conflict_gap_note", "conflict_pro_override"):
        assert key in zh and key in en
    js = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert "renderConflictPanel" in js
    assert "conflict.severe" in js or "conflict?.severe" in js or "severe" in js
    assert "pro_override" in js


# --- D8 / H4 ---


def test_d8_h4_invariants_on_success_and_fail() -> None:
    """D8 / H4: raw L0 kept; lane_a.fused_percent null; is_adjudication false; decide null."""
    ok = _score(
        TestClient(create_app(GptZeroCaller(_near_l0_prob()))),
        lane_a={"sources": ["gptzero"], "min_chars": 40, "gptzero_api_key": "gz-key"},
    ).json()
    fail = _score(
        _client(),
        lane_a={"sources": ["gptzero"], "gptzero_api_key": ""},
    ).json()
    for body in (ok, fail):
        assert body["score"]["independent_ai_risk_percent"] is not None
        assert body["lane_a"]["fused_percent"] is None
        assert body["lane_b"]["is_adjudication"] is False
        assert body["score"].get("is_adjudication") is False
        assert body["detection"]["probability_ai"] is None


# --- D9 / docs honesty ---


def test_d9_readme_fuse_honesty_not_school_result() -> None:
    """D9: README documents headline modes and denies a school or safe-to-submit result."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in (
        "weighted",
        "pro_override",
        "l0_only",
        "fuse_rule_id",
        "lane_a.fused_percent",
        "不把各層平均",
        "headline_mode=fail",
        'value="binoculars"',
        "非正式認證",
        "不會靜默改成 `l0_only` 成功",
    ):
        assert needle in readme, needle
    assert "可安全提交" not in readme
    for banned in ("AI-CHECK-IR-001", "Soft PASS", "Path H", "ACC-NEXT-5", "Research Chief"):
        assert banned not in readme, banned
    assert not (ROOT / "PROJECT_MEMORY.md").is_file()


# --- D10 / soft badge ---


def test_d10_soft_badge_not_product_soft_pass() -> None:
    """D10: soft badge is 綜合風險參考分（非正式認證）; Soft PASS ≠ product Soft PASS."""
    html = _client().get("/").text
    assert 'data-testid="headline-badge"' in html
    assert HEADLINE_BADGE_ZH in html
    assert "綜合風險參考" in HEADLINE_BADGE_ZH
    assert "非正式認證" in HEADLINE_BADGE_ZH
    assert "可交作業" not in HEADLINE_BADGE_ZH
    assert "可安全提交" not in HEADLINE_BADGE_ZH
    assert "產品 Soft PASS" not in HEADLINE_BADGE_ZH
    assert "product Soft PASS" not in HEADLINE_BADGE_EN
    assert HEADLINE_FAIL_ZH and HEADLINE_FAIL_EN


# --- D11 / weight sum ---


def test_d11_weight_sum_one_http() -> None:
    """D11: fused success paths expose weights summing to 1."""
    response = _score(
        TestClient(create_app(GptZeroCaller(_near_l0_prob()))),
        lane_a={"sources": ["gptzero"], "min_chars": 40, "gptzero_api_key": "gz-key"},
    )
    body = response.json()
    assert body["headline_mode"] in {"weighted", "pro_override"}
    assert abs(sum(body["weights"].values()) - 1.0) < 1e-12
    assert body["weights"]["l0"] == W_L0


# --- D12 / tip main hygiene ---


def test_d12_feature_on_branch_lineage_not_tip_main_mutation() -> None:
    """D12: tip Soft PASS after merge (pin) OR feature-branch lineage from baseline.

    Engineering Soft PASS ≠ product Soft PASS.
    On main, POST_MERGE_TIP is an ancestor of HEAD and app/fuse.py is present.
    Else, HEAD descends from BASELINE and the baseline diff shows fuse present.
    Neither path may name outside-project / private-repo paths. No force-push of main.
    """
    assert (ROOT / "app" / "fuse.py").is_file()
    branch = subprocess.check_output(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=ROOT,
        text=True,
    ).strip()
    if branch == "main":
        ancestor = subprocess.call(
            ["git", "merge-base", "--is-ancestor", POST_MERGE_TIP, "HEAD"],
            cwd=ROOT,
        )
        assert ancestor == 0
        changed = subprocess.check_output(
            ["git", "diff", f"{POST_MERGE_TIP}...HEAD", "--name-only"],
            cwd=ROOT,
            text=True,
        )
        if not changed.strip():
            changed = subprocess.check_output(
                ["git", "diff", POST_MERGE_TIP, "--name-only"],
                cwd=ROOT,
                text=True,
            )
        names = changed.splitlines()
    else:
        merge_base = subprocess.check_output(
            ["git", "merge-base", "HEAD", BASELINE],
            cwd=ROOT,
            text=True,
        ).strip()
        assert merge_base.startswith(BASELINE[:12]) or merge_base == BASELINE
        # HEAD must be at or ahead of baseline (feature branch lineage).
        ancestor = subprocess.call(
            ["git", "merge-base", "--is-ancestor", BASELINE, "HEAD"],
            cwd=ROOT,
        )
        assert ancestor == 0
        changed = subprocess.check_output(
            ["git", "diff", f"{BASELINE}...HEAD", "--name-only"],
            cwd=ROOT,
            text=True,
        )
        # Uncommitted work still counts for D12 if fuse present; prefer name-only vs baseline working tree.
        if not changed.strip():
            changed = subprocess.check_output(
                ["git", "diff", BASELINE, "--name-only"],
                cwd=ROOT,
                text=True,
            )
        names = changed.splitlines()
        assert "app/fuse.py" in names or (ROOT / "app" / "fuse.py").is_file()
    assert not any(n.startswith("ssd") for n in names)


# --- ENGSPEC-015 A15-03..06: Check behind the AI 檢查率 on /api/score ---


def _fixed_check(monkeypatch: pytest.MonkeyPatch, label: str, *, sufficient: bool) -> None:
    report = {"check_overall_label": label, "coverage": {"sufficient": sufficient}}
    monkeypatch.setattr("app.main.run_check", lambda *_args, **_kwargs: dict(report))


def _component_ids(body: dict[str, object]) -> set[str]:
    return {str(item["id"]) for item in body["headline_components"]}


@pytest.mark.parametrize(("label", "percent"), [("low", 25), ("mid_uncertain", 55), ("high", 85)])
def test_a15_03_sufficient_check_joins_e_http(monkeypatch: pytest.MonkeyPatch, label: str, percent: int) -> None:
    _fixed_check(monkeypatch, label, sufficient=True)
    body = _score(_client()).json()
    raw_l0 = float(body["score"]["independent_ai_risk_percent"])
    assert body["headline_mode"] == "weighted"
    assert body["headline_percent"] == int(round(W_L0 * raw_l0 + EXTERNAL_MASS * percent))
    assert body["weights"] == {"l0": W_L0, "check_v2": EXTERNAL_MASS}
    assert "check_v2" in _component_ids(body)
    assert body["check_v2"]["check_overall_label"] == label


@pytest.mark.parametrize(("label", "sufficient"), [("insufficient_signals", False), ("high", False)])
def test_a15_04_insufficient_check_stays_out_of_e_http(
    monkeypatch: pytest.MonkeyPatch, label: str, sufficient: bool
) -> None:
    _fixed_check(monkeypatch, label, sufficient=sufficient)
    body = _score(_client()).json()
    assert body["headline_mode"] == "l0_only"
    assert body["headline_percent"] == body["score"]["independent_ai_risk_percent"]
    assert body["failures"] == []
    assert "check_v2" not in _component_ids(body)


def test_a15_05_check_hard_error_is_whole_fail_http(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_args: object, **_kwargs: object) -> dict[str, object]:
        raise RuntimeError("check down")

    monkeypatch.setattr("app.main.run_check", boom)
    response = _score(_client())
    assert response.status_code == 200
    body = response.json()
    assert body["headline_mode"] == "fail"
    assert body["headline_percent"] is None
    assert [item["id"] for item in body["failures"]] == ["check_v2"]
    assert body["score"]["independent_ai_risk_percent"] is not None


def test_a15_05_lane_a_and_check_weights_sum_one_without_adjudication_http(monkeypatch: pytest.MonkeyPatch) -> None:
    _fixed_check(monkeypatch, "mid_uncertain", sufficient=True)
    body = _score(
        TestClient(create_app(GptZeroCaller(_near_l0_prob()))),
        lane_a={"sources": ["gptzero"], "min_chars": 40, "gptzero_api_key": "gz-key"},
    ).json()
    assert body["headline_mode"] in {"weighted", "pro_override"}
    assert {"gptzero", "check_v2"} <= _component_ids(body)
    assert abs(sum(body["weights"].values()) - 1.0) < 1e-12
    assert body["lane_a"]["fused_percent"] is None
    assert body["lane_b"]["is_adjudication"] is False
    assert body["score"].get("is_adjudication") is False


def test_a15_06_verify_never_writes_headline_percent() -> None:
    source = {"source_id": "gov-1", "text": "The library opened in 2019.", "kind": "official", "date": "2024-05-01", "url": ""}
    response = _client().post("/api/v2/verify", json={"text": "The library opened in 2019.", "sources": [source]})
    assert response.status_code == 200
    assert "headline" not in response.text
    assert "independent_ai_risk_percent" not in response.text


# --- D13 / usable ---


def test_d13_usable_numeric_bounds() -> None:
    """D13 / ES7-IR-01: usable iff numeric AI% in [0,100]; null/binoculars not usable."""
    assert is_usable(FuseComponent(id="a", role="lane_a", percent=0.0))
    assert is_usable(FuseComponent(id="a", role="lane_a", percent=100.0))
    assert is_usable(FuseComponent(id="a", role="lane_a", percent=0.42))  # probability → 42
    assert not is_usable(FuseComponent(id="binoculars", role="lane_a", percent=None))
    assert not is_usable(FuseComponent(id="a", role="lane_a", percent=-0.1))
    assert not is_usable(FuseComponent(id="a", role="lane_a", percent=100.1))


@pytest.mark.parametrize(
    "demo_id",
    ["D0", "D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D9", "D10", "D11", "D12", "D13"],
)
def test_d_matrix_ids_documented(demo_id: str) -> None:
    """Meta: every D0–D13 id appears in this module's coverage map docstring."""
    assert demo_id in __doc__


# --- A17-10: highlight / verify_judge fields do not move H1–H4 ---

_HEADLINE_KEYS = (
    "headline_mode",
    "headline_percent",
    "fuse_rule_id",
    "weights",
    "conflict",
    "headline_percent_weighted",
    "detection_status",
    "failures",
    "headline_components",
)

_REQUEST_NOISE = {
    "highlights": {
        "schema": "ai-check-highlights-v0",
        "replay_text": "noise",
        "sources": [
            {
                "source_id": "gptzero",
                "evidence_status": "ok",
                "spans": [{"start": 0, "end": 4, "text": "I ke", "paint": "fluorescent"}],
            }
        ],
    },
    "verify_judge": {"used": True, "status": "failed", "label": "有支援", "score": 0},
}


def _headline_slice(body: dict[str, object]) -> dict[str, object]:
    return {key: body[key] for key in _HEADLINE_KEYS}


def _assert_h4(body: dict[str, object]) -> None:
    assert body["lane_a"]["fused_percent"] is None
    assert body["score"]["is_adjudication"] is False
    assert body["lane_b"]["is_adjudication"] is False
    assert body["score"]["independent_ai_risk_percent"] is not None


def test_a17_10_http_l0_only_ignores_highlight_and_verify_judge() -> None:
    """A17-10: L0-only score keeps headline_* / H1–H4 when the request also carries highlight and verify_judge."""
    plain = _score(_client()).json()
    noisy = _score(_client(), **_REQUEST_NOISE).json()
    assert plain["headline_mode"] == "l0_only"
    assert plain["headline_percent"] == plain["score"]["independent_ai_risk_percent"]
    assert _headline_slice(plain) == _headline_slice(noisy)
    assert plain["score"]["independent_ai_risk_percent"] == noisy["score"]["independent_ai_risk_percent"]
    _assert_h4(plain)
    _assert_h4(noisy)


def test_a17_10_http_usable_lane_a_ignores_highlight_and_verify_judge() -> None:
    """A17-10: usable GPTZero (Check stays out of E) is unchanged by highlight / verify_judge fields."""
    lane = {"sources": ["gptzero"], "min_chars": 40, "gptzero_api_key": "gz-key"}
    probability = _near_l0_prob(10.0)
    plain = _score(TestClient(create_app(GptZeroCaller(probability))), lane_a=lane).json()
    noisy = _score(TestClient(create_app(GptZeroCaller(probability))), lane_a=lane, **_REQUEST_NOISE).json()
    raw_l0 = float(plain["score"]["independent_ai_risk_percent"])
    assert plain["headline_mode"] == "weighted"
    assert plain["headline_percent"] == int(round(W_L0 * raw_l0 + EXTERNAL_MASS * (probability * 100.0)))
    assert "check_v2" not in _component_ids(plain)
    assert _headline_slice(plain) == _headline_slice(noisy)
    _assert_h4(plain)
    _assert_h4(noisy)


def test_a17_10_http_check_in_e_ignores_highlight_and_verify_judge(monkeypatch: pytest.MonkeyPatch) -> None:
    """A17-10: a sufficient Check band in E is unchanged by highlight / verify_judge fields."""
    _fixed_check(monkeypatch, "mid_uncertain", sufficient=True)
    plain = _score(_client()).json()
    noisy = _score(_client(), **_REQUEST_NOISE).json()
    raw_l0 = float(plain["score"]["independent_ai_risk_percent"])
    assert plain["headline_mode"] == "weighted"
    assert plain["headline_percent"] == int(round(W_L0 * raw_l0 + EXTERNAL_MASS * 55))
    assert plain["weights"] == {"l0": W_L0, "check_v2": EXTERNAL_MASS}
    assert _headline_slice(plain) == _headline_slice(noisy)
    _assert_h4(plain)
    _assert_h4(noisy)


def test_a17_10_build_headline_fields_ignore_highlight_and_verify_judge() -> None:
    """A17-10: assembler inputs may carry highlight / verify_judge; H1–H4 stay on the lane numbers.

    attach_highlights copies the headline and does not recompute it. A verify_judge sibling is not an input.
    """
    insufficient = {"check_overall_label": "insufficient_signals", "coverage": {"sufficient": False}}
    sufficient = {"check_overall_label": "mid_uncertain", "coverage": {"sufficient": True}}
    off = {"status": "off", "sources": []}
    lane = {
        "status": "ok",
        "sources": [{"provider": "gptzero", "status": "ok", "ai_probability": 0.8}],
    }
    failed = {
        "status": "error",
        "sources": [{"provider": "gptzero", "status": "error", "ai_probability": None}],
    }
    shapes = {
        "l0_only": (42.0, off, insufficient, "l0_only", 42.0),
        "lane_a": (70.0, lane, insufficient, "weighted", 79),
        "check_in_e": (45.0, off, sufficient, "weighted", 54),
        "selected_fail": (42.0, failed, insufficient, "fail", None),
    }
    for name, (l0, lane_a, check, mode, percent) in shapes.items():
        bare = build_headline_fields(l0, lane_a, None, lane_b_on=False, check_v2_report=check)
        dirty_lane = {
            **lane_a,
            "highlights": _REQUEST_NOISE["highlights"],
            "verify_judge": _REQUEST_NOISE["verify_judge"],
            "sources": [
                {**item, "highlight": _REQUEST_NOISE["highlights"], "verify_judge": _REQUEST_NOISE["verify_judge"]}
                for item in lane_a["sources"]
            ],
        }
        dirty_check = {**check, "highlights": _REQUEST_NOISE["highlights"], "verify_judge": _REQUEST_NOISE["verify_judge"]}
        dirty = build_headline_fields(l0, dirty_lane, None, lane_b_on=False, check_v2_report=dirty_check)
        assert bare["headline_mode"] == mode, name
        assert bare["headline_percent"] == percent, name
        assert _headline_slice(bare) == _headline_slice(dirty), name
        attached = attach_highlights(bare, _REQUEST_NOISE["highlights"])
        attached["verify_judge"] = _REQUEST_NOISE["verify_judge"]
        assert _headline_slice(attached) == _headline_slice(bare), name
        assert attached["highlights"] == _REQUEST_NOISE["highlights"]
        if mode == "fail":
            assert bare["failures"]
            assert bare["fuse_rule_id"] is None
        elif mode == "weighted":
            assert bare["weights"]["l0"] == W_L0
            assert abs(sum(bare["weights"].values()) - 1.0) < 1e-12
