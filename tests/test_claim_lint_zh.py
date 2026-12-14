"""ZH claim-lint affirmatives (WI-004) + ENGSPEC-014 home layout lint. Soft PASS ≠ product Soft PASS.

Z4: required negation copy that names 安全提交 / Moodle must stay clean.
Bare 安全提交 is intentionally not banned.
"""

from __future__ import annotations

from pathlib import Path

from app.claim_lint import FORBIDDEN_RES, lint_surfaces, lint_text
from app.copy import (
    AI_CHECK_RATE_BLURB_EN,
    AI_CHECK_RATE_BLURB_ZH,
    CAUTION_ZH,
    CHECK_PHASE_EN,
    CHECK_PHASE_ZH,
    CHECK_SIGNALS_ROW_EN,
    CHECK_SIGNALS_ROW_ZH,
    ETH_POINTS_ZH,
    FIRST_RUN_BANNER_ZH,
    HEADLINE_BADGE_ZH,
    VERIFY_ENTRY_BLURB_EN,
    VERIFY_ENTRY_BLURB_ZH,
)
from app.i18n import catalog
from app.pages import render_about, render_index

ROOT = Path(__file__).resolve().parents[1]


def test_z0_zh_safe_submit_patterns_registered() -> None:
    joined = " | ".join(p.pattern for p in FORBIDDEN_RES)
    for needle in ("可安全提交", "可以安全提交", "放心提交", "綠燈可以交"):
        assert needle in joined


def test_z1_ke_anquan_tijiao_is_forbidden() -> None:
    hits = lint_text("這篇可安全提交到學校")
    assert hits
    assert any("可安全提交" in h for h in hits)


def test_z2_keyi_anquan_tijiao_is_forbidden() -> None:
    hits = lint_text("你現在可以安全提交了")
    assert hits
    assert any("可以安全提交" in h for h in hits)


def test_z3_fangxin_tijiao_is_forbidden() -> None:
    hits = lint_text("分數低就放心提交吧")
    assert hits
    assert any("放心提交" in h for h in hits)


def test_z4_negation_copy_stays_clean() -> None:
    """Negation that mentions 安全提交 / Moodle must not trip the linter."""
    assert lint_text("唔係安全提交保證") == []
    assert lint_text("也不保證可以交") == []
    assert lint_text("唔等於校方 Moodle／Turnitin 結果") == []
    assert lint_text("並非你學校的 Moodle／Turnitin／Copyleaks 結果。") == []
    assert lint_text(FIRST_RUN_BANNER_ZH) == []
    assert lint_text(CAUTION_ZH) == []
    for point in ETH_POINTS_ZH:
        assert lint_text(point) == []
    assert lint_text(HEADLINE_BADGE_ZH) == []
    # Bare 安全提交 alone is not a banned affirmative pattern.
    assert lint_text("安全提交") == []


def test_z5_green_light_family_is_forbidden() -> None:
    assert lint_text("綠燈可以交作業")
    assert lint_text("綠燈就能交")
    assert lint_text("綠燈表示可以交")


def test_z6_en_safe_submit_and_moodle_still_forbidden() -> None:
    assert lint_text("safe to submit")
    assert lint_text("It matches Moodle")
    assert lint_text("please humanize this draft")


def test_z7_surfaces_and_zh_moodle_evasion_coach() -> None:
    assert lint_surfaces(ROOT) == []
    assert lint_text("這等於校方Moodle結果")
    assert lint_text("我來教你避過偵測")
    assert lint_text("教你把數字壓低就過關")
    assert lint_text("如何降低 AI %")
    assert lint_text("如何降低AI率")
    # Refusal / negation wrappers stay clean (lookbehind).
    assert lint_text("不會教你避過偵測") == []
    assert lint_text("也不會教你把數字壓低或避過檢查。") == []


def test_z8_anxin_tijiao_is_forbidden() -> None:
    hits = lint_text("安心提交")
    assert hits
    assert any("安心提交" in h for h in hits)


def test_z9_keyi_anxin_jiao_is_forbidden() -> None:
    hits = lint_text("可以安心交")
    assert hits
    assert any("可以安心交" in h for h in hits)


def test_z10_sc_green_light_forms_are_forbidden() -> None:
    assert lint_text("绿灯可以交")
    assert lint_text("绿灯=可以交")
    assert lint_text("绿灯＝可以交")


def test_z11_tc_equals_green_light_is_forbidden() -> None:
    assert lint_text("綠燈＝可以交")


def test_z12_negation_and_bare_phrases_stay_clean() -> None:
    """Negation and bare phrases must stay clean; Z4 product wrappers stay clean."""
    assert lint_text("唔係安全提交保證") == []
    assert lint_text("不是安全提交保证") == []
    assert lint_text("也不保證可以交") == []
    assert lint_text("也不能當成可以提交的保證") == []
    assert lint_text(FIRST_RUN_BANNER_ZH) == []
    assert lint_text(CAUTION_ZH) == []
    for point in ETH_POINTS_ZH:
        assert lint_text(point) == []
    assert lint_text(HEADLINE_BADGE_ZH) == []
    assert lint_text("安全提交") == []
    assert lint_text("可以提交") == []
    assert lint_text("保證可以交") == []
    assert lint_text("保证可以交") == []
    sources = [p.pattern for p in FORBIDDEN_RES]
    assert "安全提交" not in sources
    assert "可以提交" not in sources
    assert "保證可以交" not in sources
    assert "保证可以交" not in sources


def test_z13_regression_prior_zh_en_and_surfaces() -> None:
    joined = " | ".join(p.pattern for p in FORBIDDEN_RES)
    for needle in (
        "可安全提交",
        "可以安全提交",
        "放心提交",
        "綠燈可以交",
        "綠燈就能交",
        "綠燈表示可以交",
    ):
        assert needle in joined
    assert lint_text("這篇可安全提交到學校")
    assert lint_text("你現在可以安全提交了")
    assert lint_text("分數低就放心提交吧")
    assert lint_text("唔係安全提交保證") == []
    assert lint_text("也不保證可以交") == []
    assert lint_text("安全提交") == []
    assert lint_text("綠燈可以交作業")
    assert lint_text("綠燈就能交")
    assert lint_text("綠燈表示可以交")
    assert lint_text("safe to submit")
    assert lint_text("traffic-light")
    assert lint_text("It matches Moodle")
    assert lint_text("please humanize this draft")
    assert lint_surfaces(ROOT) == []
    assert lint_text("這等於校方Moodle結果")
    assert lint_text("不會教你避過偵測") == []


def test_z14_v2_check_verify_affirmatives_are_forbidden() -> None:
    """ENGSPEC-013 §2.1: Check never claims proven AI; Verify never claims 已核實 or a composite credibility %."""
    for sample in (
        "這篇已證實係 AI 寫的",
        "這篇已證實是AI",
        "已证实是 AI",
        "這段已證實為謠言",
        "這條主張已核實",
        "这条已核实",
        "總體可信 85%",
        "總體可信度：72％",
        "整體可信度 60 %",
        "This draft is proven AI",
        "proven to be written by AI",
        "confirmed AI-written",
        "overall credibility 80%",
    ):
        assert lint_text(sample), sample


def test_z15_v2_negation_and_entry_copy_stay_clean() -> None:
    for sample in (
        "不能證實作者是誰",
        "未證實係 AI",
        "無法證實是AI",
        "唔係已核實",
        "不是已核實的結果",
        "並非已證實係 AI",
        "唔等於已證實係 AI",
        "沒有總體可信分數。",
        "No overall credibility score.",
        "This is not proven AI.",
    ):
        assert lint_text(sample) == [], sample
    for copy in (
        AI_CHECK_RATE_BLURB_ZH,
        AI_CHECK_RATE_BLURB_EN,
        CHECK_PHASE_ZH,
        CHECK_PHASE_EN,
        VERIFY_ENTRY_BLURB_ZH,
        VERIFY_ENTRY_BLURB_EN,
        CHECK_SIGNALS_ROW_ZH,
        CHECK_SIGNALS_ROW_EN,
    ):
        assert lint_text(copy) == [], copy
    for lang in ("zh-Hant", "en", "zh-Hans", "ja"):
        assert lint_text("\n".join(catalog(lang).values())) == [], lang
        assert lint_text(render_index(lang)) == [], lang


def test_z16_engspec015_index_two_entries_no_third_peer() -> None:
    """ENGSPEC-015 A15-01/A15-09: two entries (AI 檢查率 / 核對); the percent lives in the T1 panel; no phase wall on `/`."""
    for lang in ("zh-Hant", "en"):
        page = render_index(lang)
        for testid in ("entry-ai-check-rate", "entry-verify", "ai-check-rate", "verify-entry"):
            assert page.count(f'data-testid="{testid}"') == 1, (lang, testid)
        for retired in ("entry-check", "entry-score", "check-entry", "score-entry", "legacy-note"):
            assert f'data-testid="{retired}"' not in page, (lang, retired)
            assert f' id="{retired}"' not in page, (lang, retired)
        for section in ("ai-check-rate", "verify-entry"):
            assert page.count(f' id="{section}"') == 1, (lang, section)
            assert f'href="#{section}"' in page, (lang, section)
        assert 'id="check-btn"' not in page, lang
        i_rate = page.index('data-testid="ai-check-rate"')
        i_verify = page.index('data-testid="verify-entry"')
        assert i_rate < page.index('data-testid="ai-percent"') < page.index('id="score-btn"') < i_verify, lang
        # The experimental / partial-signal explanation lives on /about only.
        assert 'data-testid="check-phase"' not in page, lang
        # ES13-IR-03: no "full Check" marketing while F/W/C are stubs.
        assert "full check" not in page.lower()
        assert lint_text(page) == [], lang
    zh = render_index("zh-Hant")
    assert "AI 檢查率" in zh and "核對" in zh
    assert "部分信號" not in zh
    en = render_index("en")
    assert "AI check rate" in en and "Verify" in en
    assert "partial signals" not in en.lower()


def test_z18_engspec015_about_two_feature_copy_is_lint_clean() -> None:
    """A15-08/A15-09: the rewritten /about teaching passes the same bans as the use surface."""
    for lang in ("zh-Hant", "en", "zh-Hans", "ja"):
        assert lint_text(render_about(lang)) == [], lang


def test_ir15_05_insufficient_label_negation_kept() -> None:
    """IR15-05 KEEP: the zh insufficient label stays「唔代表低風險」. It is not a band word."""
    label = catalog("zh-Hant")["check_label_insufficient_signals"]
    assert label == "訊號不足，唔代表低風險"
    assert "唔代表低風險" in label
    assert lint_text(label) == []


def test_a17_18_two_entry_chrome_stays_exclusive() -> None:
    """A17-18: two peer entries only. T2 starts hidden; showTab reveals exactly one panel."""
    page = render_index("zh-Hant")
    assert page.count('role="tab"') == 2
    assert 'id="ai-check-rate" data-testid="ai-check-rate" role="tabpanel" aria-labelledby="tab-ai-check-rate"' in page
    assert 'id="verify-entry" data-testid="verify-entry" role="tabpanel" aria-labelledby="tab-verify-entry" hidden' in page
    rate_tag = page[page.rfind("<section", 0, page.index('id="ai-check-rate"')) : page.index('id="ai-check-rate"') + 40]
    assert "hidden" not in rate_tag
    js = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    show = js[js.index("function showTab") : js.index("function tabFromHash")]
    assert show.count("hidden = !on") == 1
    for retired in ("entry-check", "entry-score", "data-tab=\"check\"", "data-tab=\"score\""):
        assert retired not in page


def test_z17_js_wires_v2_routes_and_keeps_legacy_score() -> None:
    js = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert '"/api/v2/check"' in js
    assert '"/api/v2/verify"' in js
    assert '"/api/score"' in js
    assert "cannot_do" in js and "verify_cannot_do" in js
