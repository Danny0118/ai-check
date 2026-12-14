"""R-Native slice 5 Fast-DetectGPT adapter contracts.

Engineering checks only. Not product Soft PASS, not an accuracy claim,
not a measurement. ACC-NEXT-5 stays undone. comparison stays unmeasured.
Prefer mocked local scorer; no Falcon dual-load in unit tests.
"""

from __future__ import annotations

import ast
import os
import pathlib
import subprocess
import urllib.request

import pytest
from fastapi.testclient import TestClient

from app.fuse import FuseComponent, compute_headline
from app.main import build_headline_fields, create_app
from app.r_native.lane_a_binoculars import (
    RUNTIME_ENV as BINO_RUNTIME_ENV,
    WEIGHTS_DIR_ENV as BINO_WEIGHTS_DIR_ENV,
    run_lane_a as run_lane_a_bino,
)
from app.r_native.lane_a_fastdetectgpt import (
    ADAPTER_SELECTOR_ENV,
    MODEL_PAIR_ENV,
    REQUESTED_ADAPTER,
    RUNTIME_ENV,
    SAMPLING_REV,
    SCORING_REV,
    SRC_ENV,
    UPSTREAM_SRC_TIP,
    WEIGHTS_DIR_ENV,
    probe_local_availability,
    run_lane_a_fdgpt,
)
from app.r_native.lane_a_stub import run_lane_a_stub
from app.r_native.paste_text import run_paste_text
from app.r_native.profile import FLAG_AI_CHECK_R_NATIVE, PROFILE_ID, is_r_native_enabled

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_APP_R_NATIVE = _ROOT / "app" / "r_native"
_TIP = "0a56484f3fd013fbf1795ef7f711324655b6eaa1"
_TIP_CORES = ("app/lane_a.py", "app/fuse.py", "app/lane_b.py")
_PROFILE = "r-native-slice5-fdgpt-adapter-001"
_DOWNLOAD_TOKENS = (
    "urlopen",
    "urlretrieve",
    "hf_hub_download",
    "snapshot_download",
    "huggingface_hub",
    "import requests",
    "import httpx",
    "from requests",
    "from httpx",
    "urllib.request",
    "PdfReader",
    "pypdf",
    "pdfminer",
)
_DOWNLOAD_CALLS = frozenset(
    {
        "urlopen",
        "urlretrieve",
        "hf_hub_download",
        "snapshot_download",
    }
)
_INSUFFICIENT_CHECK = {
    "check_overall_label": "insufficient_signals",
    "coverage": {"sufficient": False},
}
_ESSAY = (
    "I kept the lab notebook open on the bench. The first reading was 12.4, "
    "then the heater clicked off, and the second reading fell to 9.1. "
    "I wrote the times in the margin because the worksheet asked for them. "
    "My partner checked the scale. We did not agree about the third trial."
)
_RULES = (
    "Write 500 words. Include an introduction, a method section, and a conclusion. "
    "Marks: clarity 10, evidence 10. Use two observations from your own lab notes. "
    "不得代寫。"
)


def _clear_fdgpt_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(WEIGHTS_DIR_ENV, raising=False)
    monkeypatch.delenv(SRC_ENV, raising=False)
    monkeypatch.delenv(MODEL_PAIR_ENV, raising=False)
    monkeypatch.delenv(RUNTIME_ENV, raising=False)
    monkeypatch.delenv(ADAPTER_SELECTOR_ENV, raising=False)


def _clear_bino_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(BINO_WEIGHTS_DIR_ENV, raising=False)
    monkeypatch.delenv(BINO_RUNTIME_ENV, raising=False)


def _forbid_remote(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("network or hub")

    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    monkeypatch.setattr(urllib.request, "urlretrieve", _boom)


def _write_role(role_dir: pathlib.Path) -> None:
    role_dir.mkdir(parents=True, exist_ok=True)
    (role_dir / "config.json").write_text('{"model_type":"falcon"}\n', encoding="utf-8")
    (role_dir / "tokenizer.json").write_text("{}\n", encoding="utf-8")
    (role_dir / "tokenizer_config.json").write_text("{}\n", encoding="utf-8")
    (role_dir / "model.safetensors.index.json").write_text("{}\n", encoding="utf-8")
    (role_dir / "model-00001-of-00002.safetensors").write_bytes(b"x")
    (role_dir / "model-00002-of-00002.safetensors").write_bytes(b"y")


def _write_src(src: pathlib.Path) -> None:
    scripts = src / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / "fast_detect_gpt.py").write_text(
        "def get_sampling_discrepancy_analytic(*_a, **_k):\n    return 0.0\n",
        encoding="utf-8",
    )


def _ready_fdgpt(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path, pathlib.Path]:
    root = tmp_path / "fdgpt"
    sampling = root / "sampling"
    scoring = root / "scoring"
    src = root / "src"
    _write_role(sampling)
    _write_role(scoring)
    _write_src(src)
    monkeypatch.setenv(WEIGHTS_DIR_ENV, str(root))
    monkeypatch.delenv(SRC_ENV, raising=False)
    monkeypatch.delenv(MODEL_PAIR_ENV, raising=False)
    monkeypatch.delenv(RUNTIME_ENV, raising=False)
    return root, sampling, scoring, src


def _assert_fdgpt_stub(row: dict[str, object], text: str, reason: str) -> None:
    stub = run_lane_a_stub(text)
    for key, value in stub.items():
        assert row[key] == value
    assert row["adapter"] == "official_binoculars_stub"
    assert row["requested_adapter"] == REQUESTED_ADAPTER
    assert row["unavailable_reason"] == reason
    assert row["raw_score"] is None
    assert row["network"] is False
    assert row["weight_io"] is False
    assert row["tip_fuse_applied"] is False


def test_t1_flag_off_bit_identical_and_no_fdgpt_probe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(FLAG_AI_CHECK_R_NATIVE, raising=False)
    _clear_fdgpt_env(monkeypatch)
    _clear_bino_env(monkeypatch)
    probed: list[str] = []

    def _boom(*_a: object, **_k: object) -> None:
        probed.append("probe")
        raise AssertionError("fdgpt probe")

    monkeypatch.setattr(
        "app.r_native.lane_a_fastdetectgpt.probe_local_availability",
        _boom,
    )
    monkeypatch.setattr(
        "app.r_native.lane_a_fastdetectgpt.run_lane_a_fdgpt",
        _boom,
    )
    l0 = FuseComponent(id="l0", role="l0", percent=42.0, status="ok")
    direct = compute_headline(l0, [])
    wired = build_headline_fields(
        42.0,
        {"status": "off", "sources": []},
        None,
        lane_b_on=False,
        check_v2_report=_INSUFFICIENT_CHECK,
    )
    assert wired["headline_mode"] == direct["headline_mode"]
    assert wired["headline_percent"] == direct["headline_percent"]
    client = TestClient(create_app())
    response = client.post(
        "/api/score",
        json={"essay": _ESSAY, "requirements_text": _RULES, "acknowledged": True, "preference": "auto"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body.get("profile_id") != _PROFILE
    assert "r-native-slice5-fdgpt-adapter-001" not in response.text
    assert probed == []
    with pytest.raises(RuntimeError, match="AI_CHECK_R_NATIVE is off"):
        run_paste_text("flag off")


def test_t2_fastdetectgpt_absent_fail_closed_no_network(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    monkeypatch.setenv(ADAPTER_SELECTOR_ENV, "fastdetectgpt")
    _forbid_remote(monkeypatch)
    _clear_bino_env(monkeypatch)

    def _no_score(*_a: object, **_k: object) -> None:
        raise AssertionError("scorer")

    monkeypatch.setattr(
        "app.r_native.lane_a_fastdetectgpt._compute_raw_score",
        _no_score,
    )
    text = "FDGPT weights absent fail closed"

    monkeypatch.delenv(WEIGHTS_DIR_ENV, raising=False)
    _assert_fdgpt_stub(run_lane_a_fdgpt(text), text, "fdgpt_weights_dir_unset")

    missing = tmp_path / "missing-fdgpt"
    monkeypatch.setenv(WEIGHTS_DIR_ENV, str(missing))
    _assert_fdgpt_stub(run_lane_a_fdgpt(text), text, "fdgpt_weights_dir_missing")

    empty_root = tmp_path / "empty-root"
    empty_root.mkdir()
    monkeypatch.setenv(WEIGHTS_DIR_ENV, str(empty_root))
    _assert_fdgpt_stub(
        run_lane_a_fdgpt(text),
        text,
        "fdgpt_sampling_dir_missing_or_empty",
    )

    incomplete = tmp_path / "incomplete"
    (incomplete / "sampling").mkdir(parents=True)
    (incomplete / "scoring").mkdir(parents=True)
    monkeypatch.setenv(WEIGHTS_DIR_ENV, str(incomplete))
    _assert_fdgpt_stub(
        run_lane_a_fdgpt(text),
        text,
        "fdgpt_sampling_dir_missing_or_empty",
    )

    pasted = run_paste_text(text)
    assert pasted["lane_a"]["adapter"] == "official_binoculars_stub"
    assert pasted["lane_a"]["requested_adapter"] == REQUESTED_ADAPTER
    assert pasted["lane_a"]["raw_score"] is None
    assert pasted["lane_a"]["network"] is False
    assert pasted["lane_a"]["adapter"] != "official_binoculars"
    assert pasted["tip_fuse_applied"] is False


def test_t3_mocked_scorer_official_fastdetectgpt_honesty(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    monkeypatch.setenv(ADAPTER_SELECTOR_ENV, "fastdetectgpt")
    _forbid_remote(monkeypatch)
    _clear_bino_env(monkeypatch)
    root, sampling, scoring, src = _ready_fdgpt(monkeypatch, tmp_path)
    seen: dict[str, object] = {}

    def _fake(
        text: str,
        sampling_path: str,
        scoring_path: str,
        *,
        upstream_src_path: str,
    ) -> float:
        seen["text"] = text
        seen["sampling"] = sampling_path
        seen["scoring"] = scoring_path
        seen["src"] = upstream_src_path
        return 1.25

    monkeypatch.setattr(
        "app.r_native.lane_a_fastdetectgpt._compute_raw_score",
        _fake,
    )
    text = "mocked Fast-DetectGPT paste"
    result = run_paste_text(text)
    lane_a = result["lane_a"]
    assert isinstance(lane_a, dict)
    assert lane_a["adapter"] == "official_fastdetectgpt"
    assert lane_a["status"] == "OK"
    assert lane_a["result_status"] == "OK"
    assert lane_a["raw_score"] == 1.25
    assert lane_a["score_direction"] == "higher-is-more-AI-like"
    assert lane_a["ai_percent"] is None
    assert lane_a["ai_probability"] is None
    assert "upstream_display_probability" not in lane_a
    assert "ai_probability_percent" not in lane_a
    assert lane_a["network"] is False
    assert lane_a["weight_io"] is True
    assert lane_a["tip_fuse_applied"] is False
    assert lane_a["applies_tip_h2_binoculars_whole_fail"] is False
    provenance = lane_a["provenance"]
    assert isinstance(provenance, dict)
    assert provenance["adapter_id"] == "official_fastdetectgpt"
    assert provenance["method"] == "fast_detect_gpt_analytic_sampling_discrepancy"
    assert provenance["model_pair"] == "falcon-7b/falcon-7b-instruct"
    assert provenance["upstream_src_tip"] == UPSTREAM_SRC_TIP
    assert provenance["sampling_rev"] == SAMPLING_REV
    assert provenance["scoring_rev"] == SCORING_REV
    assert provenance["load_mode"] == "local_files_only"
    assert pathlib.Path(str(provenance["sampling_path"])) == sampling.resolve()
    assert pathlib.Path(str(provenance["scoring_path"])) == scoring.resolve()
    assert pathlib.Path(str(provenance["upstream_src_path"])) == src.resolve()
    assert pathlib.Path(str(provenance["weights_dir"])) == root
    assert result["profile_id"] == _PROFILE
    assert result["tip_fuse_applied"] is False
    assert "honesty_copy" not in result
    headline = result["headline"]
    assert isinstance(headline, dict)
    assert headline["headline_band"] is None
    assert headline["result_status"] == "HOLD"
    assert headline["hk_zh_hant_cal"] is None
    assert headline["claims_ai_probability"] is False
    assert seen["text"] == text
    assert pathlib.Path(str(seen["sampling"])) == sampling.resolve()
    assert pathlib.Path(str(seen["scoring"])) == scoring.resolve()


def test_t4_path_mapping_absolute_role_dirs_no_local_tiiuae(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    monkeypatch.setenv(ADAPTER_SELECTOR_ENV, "fastdetectgpt")
    _forbid_remote(monkeypatch)
    _root, sampling, scoring, _src = _ready_fdgpt(monkeypatch, tmp_path)
    captured: dict[str, object] = {}

    def _fake(
        text: str,
        sampling_path: str,
        scoring_path: str,
        *,
        upstream_src_path: str,
    ) -> float:
        captured["sampling"] = sampling_path
        captured["scoring"] = scoring_path
        assert pathlib.Path(sampling_path).is_absolute()
        assert pathlib.Path(scoring_path).is_absolute()
        assert "local.tiiuae_" not in sampling_path.replace("\\", "/")
        assert "local.tiiuae_" not in scoring_path.replace("\\", "/")
        assert pathlib.Path(sampling_path) == sampling.resolve()
        assert pathlib.Path(scoring_path) == scoring.resolve()
        return 0.5

    monkeypatch.setattr(
        "app.r_native.lane_a_fastdetectgpt._compute_raw_score",
        _fake,
    )
    # Also assert the loader helper rejects local.tiiuae_ style paths.
    from app.r_native import lane_a_fastdetectgpt as mod

    with pytest.raises(RuntimeError, match="fdgpt_runtime_requires_remote"):
        mod._load_local_causal_lm(str(tmp_path / "cache" / "local.tiiuae_falcon-7b"))
    row = run_lane_a_fdgpt("path mapping")
    assert row["adapter"] == "official_fastdetectgpt"
    assert captured["sampling"] == str(sampling.resolve())
    assert captured["scoring"] == str(scoring.resolve())
    # No junction/hardlink named local.tiiuae_* created under tmp.
    for path in tmp_path.rglob("*"):
        assert "local.tiiuae_" not in path.name


def test_t5_offline_flags_and_loader_raise_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    monkeypatch.setenv(ADAPTER_SELECTOR_ENV, "fastdetectgpt")
    _forbid_remote(monkeypatch)
    _ready_fdgpt(monkeypatch, tmp_path)
    observed: dict[str, str | None] = {}
    calls = {"n": 0}

    def _fake(
        text: str,
        sampling_path: str,
        scoring_path: str,
        *,
        upstream_src_path: str,
    ) -> float:
        calls["n"] += 1
        for key in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE"):
            observed[key] = os.environ.get(key)
        raise FileNotFoundError("missing local shard")

    monkeypatch.setattr(
        "app.r_native.lane_a_fastdetectgpt._compute_raw_score",
        _fake,
    )
    # Force the real offline context by wrapping: call run which invokes _compute.
    # Our fake already records env; but _compute is fully replaced so offline ctx
    # is inside the real _compute. Re-test via the context manager itself.
    from app.r_native.lane_a_fastdetectgpt import _offline_loaders

    with _offline_loaders():
        assert os.environ.get("HF_HUB_OFFLINE") == "1"
        assert os.environ.get("TRANSFORMERS_OFFLINE") == "1"
        assert os.environ.get("HF_DATASETS_OFFLINE") == "1"

    row = run_lane_a_fdgpt("offline raise")
    assert calls["n"] == 1
    assert row["raw_score"] is None
    assert row["status"] == "FAIL/HOLD"
    assert row["result_status"] == "HOLD"
    assert row["network"] is False
    # second call must not retry download; still fail-closed
    row2 = run_lane_a_fdgpt("offline raise again")
    assert calls["n"] == 2
    assert row2["raw_score"] is None


def test_t6_profile_id_and_flag_default_off(monkeypatch: pytest.MonkeyPatch) -> None:
    assert PROFILE_ID == _PROFILE
    assert FLAG_AI_CHECK_R_NATIVE == "AI_CHECK_R_NATIVE"
    monkeypatch.delenv(FLAG_AI_CHECK_R_NATIVE, raising=False)
    assert is_r_native_enabled() is False
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    _clear_fdgpt_env(monkeypatch)
    _clear_bino_env(monkeypatch)
    monkeypatch.setenv(ADAPTER_SELECTOR_ENV, "fastdetectgpt")
    body = run_paste_text("profile identity")
    assert body["profile_id"] == _PROFILE
    assert body["lane_a"]["adapter"] == "official_binoculars_stub"
    monkeypatch.delenv(ADAPTER_SELECTOR_ENV, raising=False)
    bino_body = run_paste_text("profile identity bino")
    assert bino_body["profile_id"] == _PROFILE


def test_t7_selector_default_bino_no_silent_fallback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    _forbid_remote(monkeypatch)
    _clear_bino_env(monkeypatch)
    _clear_fdgpt_env(monkeypatch)

    # Default unset → Binoculars path (stub when bino weights absent).
    monkeypatch.delenv(ADAPTER_SELECTOR_ENV, raising=False)
    default_row = run_paste_text("default selector")
    assert default_row["lane_a"]["adapter"] == "official_binoculars_stub"
    assert "requested_adapter" not in default_row["lane_a"]

    monkeypatch.setenv(ADAPTER_SELECTOR_ENV, "binoculars")
    bino_row = run_paste_text("explicit binoculars")
    assert bino_row["lane_a"]["adapter"] == "official_binoculars_stub"

    # Invalid → Binoculars + selector_invalid diagnostic (Chief OQ-01).
    monkeypatch.setenv(ADAPTER_SELECTOR_ENV, "not-a-real-adapter")
    invalid = run_paste_text("invalid selector")
    assert invalid["lane_a"]["adapter"] == "official_binoculars_stub"
    assert invalid["lane_a"].get("selector_invalid") is True

    # fastdetectgpt absent → FDGPT fail-closed; NOT silent Binoculars scored path.
    monkeypatch.setenv(ADAPTER_SELECTOR_ENV, "fastdetectgpt")
    monkeypatch.delenv(WEIGHTS_DIR_ENV, raising=False)
    fdgpt_missing = run_paste_text("fdgpt selected absent")
    assert fdgpt_missing["lane_a"]["adapter"] == "official_binoculars_stub"
    assert fdgpt_missing["lane_a"]["requested_adapter"] == REQUESTED_ADAPTER
    assert fdgpt_missing["lane_a"]["adapter"] != "official_binoculars"

    # Mocked FDGPT present must not also invoke Binoculars scorer.
    _ready_fdgpt(monkeypatch, tmp_path)
    bino_calls: list[str] = []

    def _bino_boom(text: str) -> dict[str, object]:
        bino_calls.append(text)
        raise AssertionError("silent binoculars fallback")

    monkeypatch.setattr(
        "app.r_native.paste_text.run_lane_a",
        _bino_boom,
    )
    monkeypatch.setattr(
        "app.r_native.lane_a_fastdetectgpt._compute_raw_score",
        lambda *_a, **_k: 0.9,
    )
    ok = run_paste_text("fdgpt only")
    assert ok["lane_a"]["adapter"] == "official_fastdetectgpt"
    assert bino_calls == []


def test_t8_tip_cores_unchanged_no_vendor_no_download_hooks() -> None:
    for rel in _TIP_CORES:
        diff = subprocess.check_output(
            ["git", "diff", _TIP, "--", rel],
            cwd=_ROOT,
            text=True,
        )
        assert diff == ""
    # No vendored Fast-DetectGPT tree under app/
    for path in (_ROOT / "app").rglob("*"):
        if "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"}:
            continue
        name = path.name.lower()
        assert "fast-detect" not in name
        if "fastdetectgpt" in name:
            assert path.suffix == ".py"
            assert path.name.startswith("lane_a_fastdetectgpt")
    # New adapter module must not call download helpers.
    source = (_APP_R_NATIVE / "lane_a_fastdetectgpt.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = ""
            if isinstance(func, ast.Name):
                name = func.id
            elif isinstance(func, ast.Attribute):
                name = func.attr
            assert name not in _DOWNLOAD_CALLS
    for token in ("PdfReader", "pypdf", "pdfminer", "fastdetect.net"):
        assert token not in source
    # paste_text still paste-only
    paste_src = (_APP_R_NATIVE / "paste_text.py").read_text(encoding="utf-8")
    for token in ("PdfReader", "pypdf", "pdfminer"):
        assert token not in paste_src


def test_probe_model_pair_mismatch(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    _ready_fdgpt(monkeypatch, tmp_path)
    monkeypatch.setenv(MODEL_PAIR_ENV, "gpt-neo-2.7B/gpt-neo-2.7B")
    probe = probe_local_availability()
    assert probe["available"] is False
    assert probe["reason"] == "model_pair_mismatch"


def test_run_lane_a_fdgpt_rejects_non_str(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(*_a: object, **_k: object) -> None:
        raise AssertionError("probe")

    monkeypatch.setattr(
        "app.r_native.lane_a_fastdetectgpt.probe_local_availability",
        _boom,
    )
    with pytest.raises(TypeError, match="paste text required"):
        run_lane_a_fdgpt(None)  # type: ignore[arg-type]
