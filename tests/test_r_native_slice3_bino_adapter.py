"""R-Native slice 3 local Binoculars adapter contracts.

Engineering checks only. Not product Soft PASS, not an accuracy claim,
not a measurement. ACC-NEXT-5 stays undone. comparison stays unmeasured.
"""

from __future__ import annotations

import ast
import hashlib
import os
import pathlib
import subprocess
import urllib.request

import pytest
from fastapi.testclient import TestClient

from app.fuse import FuseComponent, compute_headline
from app.main import build_headline_fields, create_app
from app.r_native.lane_a_binoculars import (
    RUNTIME_ENV,
    WEIGHTS_DIR_ENV,
    probe_local_availability,
    run_lane_a,
)
from app.r_native.lane_a_stub import run_lane_a_stub
from app.r_native.lane_b_stub import apply_lane_b_annotation, run_lane_b_stub
from app.r_native.paste_text import run_paste_text
from app.r_native.profile import FLAG_AI_CHECK_R_NATIVE, PROFILE_ID, is_r_native_enabled

_ROOT = pathlib.Path(__file__).resolve().parents[1]
_APP_R_NATIVE = _ROOT / "app" / "r_native"
_TIP = "21ee2872a107929a26e546318ff54aa15be1bbb8"
_TIP_CORES = ("app/lane_a.py", "app/fuse.py", "app/lane_b.py")
# Slice5 bumped the live id. Equality checks follow current PROFILE_ID.
_PROFILE_SLICE3 = "r-native-slice5-fdgpt-adapter-001"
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
_TIP_LANE_B_KEYS = ("score", "band", "confidence", "flags")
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


def _clear_bino_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(WEIGHTS_DIR_ENV, raising=False)
    monkeypatch.delenv(RUNTIME_ENV, raising=False)


def _forbid_remote(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("network or hub")

    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    monkeypatch.setattr(urllib.request, "urlretrieve", _boom)


def _assert_stub_envelope(row: dict[str, object], text: str, reason: str) -> None:
    stub = run_lane_a_stub(text)
    for key, value in stub.items():
        assert row[key] == value
    assert row["adapter"] == "official_binoculars_stub"
    assert row["status"] == "FAIL/HOLD"
    assert row["result_status"] == "HOLD"
    assert row["raw_score"] is None
    assert row["ai_percent"] is None
    assert row["ai_probability"] is None
    assert row["network"] is False
    assert row["weight_io"] is False
    assert row["applies_tip_h2_binoculars_whole_fail"] is False
    assert row["tip_fuse_applied"] is False
    assert row["score_direction"] is None
    assert row["unavailable_reason"] == reason


def _write_pair(root: pathlib.Path, observer_name: str, performer_name: str) -> tuple[pathlib.Path, pathlib.Path]:
    observer = root / observer_name
    performer = root / performer_name
    observer.mkdir(parents=True)
    performer.mkdir(parents=True)
    (observer / "w.bin").write_bytes(b"abc")
    (performer / "w.bin").write_bytes(b"zzzz")
    return observer, performer


def _ready_weights(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
    *,
    observer_name: str = "observer",
    performer_name: str = "performer",
) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]:
    root = tmp_path / "weights"
    observer, performer = _write_pair(root, observer_name, performer_name)
    monkeypatch.setenv(WEIGHTS_DIR_ENV, str(root))
    monkeypatch.setattr(
        "app.r_native.lane_a_binoculars._import_named_runtime",
        lambda _name: None,
    )
    return root, observer, performer


def test_t1_flag_off_does_not_probe_or_leave_tip_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(FLAG_AI_CHECK_R_NATIVE, raising=False)
    _clear_bino_env(monkeypatch)
    assert is_r_native_enabled() is False

    def _boom(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("adapter invoked")

    monkeypatch.setattr("app.r_native.lane_a_binoculars.probe_local_availability", _boom)
    monkeypatch.setattr("app.r_native.lane_a_binoculars.run_lane_a", _boom)
    with pytest.raises(RuntimeError, match="off"):
        run_paste_text("paste text that is long enough")

    wired = build_headline_fields(
        42.0,
        {"status": "off", "sources": []},
        None,
        lane_b_on=False,
        check_v2_report=_INSUFFICIENT_CHECK,
    )
    assert wired["headline_mode"] == "l0_only"
    assert wired["headline_percent"] == 42

    monkeypatch.setattr("app.main.run_paste_text", _boom)
    client = TestClient(create_app())
    response = client.post(
        "/api/score",
        json={
            "essay": _ESSAY,
            "requirements_text": _RULES,
            "acknowledged": True,
            "preference": "auto",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert "headline_percent" in body
    assert body.get("profile_id") != _PROFILE_SLICE3
    assert "tip_fuse_applied" not in body


def test_t2_weights_unset_does_not_touch_filesystem(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    _clear_bino_env(monkeypatch)
    _forbid_remote(monkeypatch)

    def _no_score(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("scorer")

    def _no_exists(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("filesystem")

    monkeypatch.setattr("app.lane_a.score_with_library", _no_score)
    monkeypatch.setattr("app.r_native.lane_a_binoculars._compute_raw_score", _no_score)
    monkeypatch.setattr(pathlib.Path, "exists", _no_exists)
    text = "貼上的草稿沒有本地權重。"
    _assert_stub_envelope(run_lane_a(text), text, "weights_dir_unset")


def test_t2_weights_missing_unreadable_or_incomplete(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    _forbid_remote(monkeypatch)

    def _no_score(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("scorer")

    monkeypatch.setattr("app.lane_a.score_with_library", _no_score)
    monkeypatch.setattr("app.r_native.lane_a_binoculars._compute_raw_score", _no_score)
    text = "貼上的草稿沒有本地權重。"

    missing = tmp_path / "missing-weights"
    monkeypatch.setenv(WEIGHTS_DIR_ENV, str(missing))
    _assert_stub_envelope(run_lane_a(text), text, "weights_dir_missing")

    unreadable = tmp_path / "unreadable-weights"
    unreadable.mkdir()
    monkeypatch.setenv(WEIGHTS_DIR_ENV, str(unreadable))

    def _os_error(_path: pathlib.Path) -> list[pathlib.Path]:
        raise OSError("unreadable")

    monkeypatch.setattr("app.r_native.lane_a_binoculars._list_dir", _os_error)
    _assert_stub_envelope(run_lane_a(text), text, "weights_unreadable")

    incomplete = tmp_path / "incomplete-weights"
    (incomplete / "observer").mkdir(parents=True)
    (incomplete / "performer").mkdir(parents=True)
    monkeypatch.setenv(WEIGHTS_DIR_ENV, str(incomplete))
    monkeypatch.setattr(
        "app.r_native.lane_a_binoculars._list_dir",
        lambda path: list(pathlib.Path(path).iterdir()),
    )
    _assert_stub_envelope(run_lane_a(text), text, "weights_incomplete")
    pasted = run_paste_text(text)
    assert pasted["profile_id"] == _PROFILE_SLICE3
    assert pasted["lane_a"]["network"] is False
    assert pasted["lane_a"]["weight_io"] is False
    assert pasted["tip_fuse_applied"] is False


def test_t2_runtime_missing_or_rejected_does_not_score(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    _forbid_remote(monkeypatch)
    root = tmp_path / "weights"
    _write_pair(root, "observer", "performer")
    monkeypatch.setenv(WEIGHTS_DIR_ENV, str(root))

    def _no_score(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("scorer")

    monkeypatch.setattr("app.r_native.lane_a_binoculars._compute_raw_score", _no_score)
    monkeypatch.setenv(RUNTIME_ENV, "ai_check_bino_runtime_missing_probe")
    text = "runtime package is not installed here"
    _assert_stub_envelope(run_lane_a(text), text, "runtime_missing")

    def _broken(_name: str) -> None:
        raise ImportError("local package failed")

    monkeypatch.setattr("app.r_native.lane_a_binoculars._import_named_runtime", _broken)
    _assert_stub_envelope(run_lane_a(text), text, "runtime_import_error")

    def _must_not_import(name: str) -> None:
        raise AssertionError(name)

    monkeypatch.setattr("app.r_native.lane_a_binoculars._import_named_runtime", _must_not_import)
    monkeypatch.setenv(RUNTIME_ENV, "https://example.invalid/weights")
    _assert_stub_envelope(run_lane_a(text), text, "runtime_import_error")


def test_t3_mocked_local_weights_return_raw_score(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    _forbid_remote(monkeypatch)
    _root, observer, performer = _ready_weights(monkeypatch, tmp_path)
    seen: dict[str, object] = {}

    def _fake(text: str, observer_path: str, performer_path: str) -> tuple[float, str]:
        seen["text"] = text
        seen["observer"] = observer_path
        seen["performer"] = performer_path
        return (0.42, "label")

    monkeypatch.setattr("app.r_native.lane_a_binoculars._compute_raw_score", _fake)
    text = "這是一段用來檢查 adapter 的貼上草稿。"
    result = run_paste_text(text)
    lane_a = result["lane_a"]
    assert isinstance(lane_a, dict)
    assert lane_a["adapter"] == "official_binoculars"
    assert lane_a["status"] == "OK"
    assert lane_a["result_status"] == "OK"
    assert lane_a["raw_score"] == 0.42
    assert isinstance(lane_a["raw_score"], float)
    assert lane_a["score_direction"] == "UNKNOWN"
    assert lane_a["ai_percent"] is None
    assert lane_a["ai_probability"] is None
    assert lane_a["network"] is False
    assert lane_a["weight_io"] is True
    assert lane_a["applies_tip_h2_binoculars_whole_fail"] is False
    assert lane_a["tip_fuse_applied"] is False
    provenance = lane_a["provenance"]
    assert isinstance(provenance, dict)
    assert provenance["load_mode"] == "local_files_only"
    assert provenance["profile_id"] == PROFILE_ID
    assert pathlib.Path(str(provenance["observer_path"])) == observer
    assert pathlib.Path(str(provenance["performer_path"])) == performer
    digest = provenance["manifest_sha256"]
    assert isinstance(digest, str) and len(digest) == 64
    assert digest != hashlib.sha256(b"abc").hexdigest()
    assert seen == {
        "text": text,
        "observer": str(observer),
        "performer": str(performer),
    }
    assert result["profile_id"] == _PROFILE_SLICE3
    assert result["tip_fuse_applied"] is False
    assert result["applies_tip_h2_binoculars_whole_fail"] is False
    assert result["ingest"]["kind"] == "paste-text"
    assert result["ingest"]["pdf_worker"] is False
    headline = result["headline"]
    assert isinstance(headline, dict)
    assert headline["headline_band"] is None
    assert headline["ai_percent"] is None
    assert headline["hk_zh_hant_cal"] is None


def test_probe_accepts_name_or_path_children(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    _root, observer, performer = _ready_weights(
        monkeypatch,
        tmp_path,
        observer_name="observer_name_or_path",
        performer_name="performer_name_or_path",
    )
    monkeypatch.delenv(RUNTIME_ENV, raising=False)
    seen: list[str] = []

    def _record(name: str) -> None:
        seen.append(name)

    monkeypatch.setattr("app.r_native.lane_a_binoculars._import_named_runtime", _record)
    probe = probe_local_availability()
    assert probe["available"] is True
    assert probe["reason"] == "ok"
    assert pathlib.Path(str(probe["observer_path"])) == observer
    assert pathlib.Path(str(probe["performer_path"])) == performer
    assert seen == ["binoculars"]


def test_scorer_errors_do_not_fabricate_a_score(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    _ready_weights(monkeypatch, tmp_path)
    text = "scorer failed closed"

    def _broken(_text: str, _observer: str, _performer: str) -> tuple[float, str]:
        raise RuntimeError("local score failed")

    monkeypatch.setattr("app.r_native.lane_a_binoculars._compute_raw_score", _broken)
    held = run_lane_a(text)
    assert held["adapter"] == "official_binoculars"
    assert held["status"] == "FAIL/HOLD"
    assert held["result_status"] == "HOLD"
    assert held["raw_score"] is None
    assert held["ai_percent"] is None
    assert held["ai_probability"] is None
    assert held["network"] is False
    assert held["weight_io"] is False

    def _importerror(_text: str, _observer: str, _performer: str) -> tuple[float, str]:
        raise ImportError("runtime")

    monkeypatch.setattr("app.r_native.lane_a_binoculars._compute_raw_score", _importerror)
    _assert_stub_envelope(run_lane_a(text), text, "runtime_import_error")

    monkeypatch.setattr(
        "app.r_native.lane_a_binoculars._compute_raw_score",
        lambda _text, _observer, _performer: ("0.42", "label"),
    )
    not_numeric = run_lane_a(text)
    assert not_numeric["raw_score"] is None
    assert not_numeric["status"] == "FAIL/HOLD"


def test_run_lane_a_rejects_non_str(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("probe")

    monkeypatch.setattr("app.r_native.lane_a_binoculars.probe_local_availability", _boom)
    with pytest.raises(TypeError, match="paste text required"):
        run_lane_a(None)  # type: ignore[arg-type]


def test_t4_paste_text_has_no_pdf_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    _clear_bino_env(monkeypatch)
    result = run_paste_text("paste text only, no document worker")
    assert result["ingest"]["kind"] == "paste-text"
    assert result["ingest"]["pdf_worker"] is False
    source = "\n".join(path.read_text(encoding="utf-8") for path in _APP_R_NATIVE.glob("*.py"))
    for token in ("PdfReader", "pypdf", "pdfminer", "python-docx"):
        assert token not in source


def test_t5_lane_b_annotation_does_not_write_tip_score_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    _clear_bino_env(monkeypatch)
    result = run_paste_text("annotation only")
    lane_b = result["lane_b"]
    assert isinstance(lane_b, dict)
    assert lane_b["kind"] == "annotation"
    assert lane_b["writes_tip_score_path"] is False
    for key in _TIP_LANE_B_KEYS:
        assert key not in lane_b
    direct = run_lane_b_stub("annotation only")
    for key in _TIP_LANE_B_KEYS:
        assert key not in direct
    components = [
        FuseComponent(id="l0", role="l0", percent=40.0, status="ok"),
        FuseComponent(id="gptzero", role="lane_a", percent=50.0, status="ok", selected=True),
    ]
    hostile = {
        "kind": "annotation",
        "score": 99,
        "band": "high",
        "confidence": "high",
        "flags": ["ai"],
    }
    returned = apply_lane_b_annotation(components, hostile)
    assert [item.percent for item in returned] == [40.0, 50.0]


def test_t6_profile_id_bumped_and_flag_name_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    assert PROFILE_ID == _PROFILE_SLICE3
    assert FLAG_AI_CHECK_R_NATIVE == "AI_CHECK_R_NATIVE"
    monkeypatch.delenv(FLAG_AI_CHECK_R_NATIVE, raising=False)
    assert is_r_native_enabled() is False
    monkeypatch.setenv(FLAG_AI_CHECK_R_NATIVE, "1")
    _clear_bino_env(monkeypatch)
    result = run_paste_text("profile identity")
    assert result["profile_id"] == _PROFILE_SLICE3
    assert result["lane_a"]["adapter"] == "official_binoculars_stub"


def test_t7_flag_off_headline_still_matches_tip(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(FLAG_AI_CHECK_R_NATIVE, raising=False)
    _clear_bino_env(monkeypatch)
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
    assert wired["headline_mode"] == "l0_only"


def test_t8_tip_cores_unchanged_and_r_native_has_no_download_hooks() -> None:
    diff = subprocess.run(
        ["git", "diff", "--exit-code", "--quiet", _TIP, "--", *_TIP_CORES],
        cwd=_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert diff.returncode == 0, diff.stderr
    hits: list[str] = []
    for path in sorted(_APP_R_NATIVE.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        for token in _DOWNLOAD_TOKENS:
            if token in source:
                hits.append(f"{path.name}:{token}")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name in {"requests", "httpx", "binoculars", "huggingface_hub"}:
                        hits.append(f"{path.name}:import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                if node.module in {"requests", "httpx", "binoculars", "huggingface_hub", "urllib.request"}:
                    hits.append(f"{path.name}:from {node.module}")
            elif isinstance(node, ast.Attribute) and node.attr in _DOWNLOAD_CALLS:
                hits.append(f"{path.name}:{node.attr}")
            elif isinstance(node, ast.Name) and node.id in _DOWNLOAD_CALLS:
                hits.append(f"{path.name}:{node.id}")
    assert hits == []
    assert "AI_CHECK_R_NATIVE_BINO_WEIGHTS_DIR" in (
        _APP_R_NATIVE / "lane_a_binoculars.py"
    ).read_text(encoding="utf-8")


def test_offline_env_is_restored_when_scorer_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    monkeypatch.delenv("TRANSFORMERS_OFFLINE", raising=False)
    monkeypatch.delenv("HF_DATASETS_OFFLINE", raising=False)

    def _inner(_text: str, _observer: str, _performer: str) -> tuple[float, str]:
        assert os.environ["HF_HUB_OFFLINE"] == "1"
        assert os.environ["TRANSFORMERS_OFFLINE"] == "1"
        assert os.environ["HF_DATASETS_OFFLINE"] == "1"
        raise RuntimeError("stop")

    monkeypatch.setattr("app.lane_a.score_with_library", _inner)
    from app.r_native.lane_a_binoculars import _compute_raw_score

    with pytest.raises(RuntimeError, match="stop"):
        _compute_raw_score("text", "observer", "performer")
    assert os.environ.get("HF_HUB_OFFLINE") is None
    assert os.environ.get("TRANSFORMERS_OFFLINE") is None
    assert os.environ.get("HF_DATASETS_OFFLINE") is None
