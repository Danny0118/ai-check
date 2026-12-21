"""WI-F04 Check UI: insufficient_signals renders neutral, never as a low band."""

from __future__ import annotations

import json
import re
from html import escape
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.claim_lint import lint_text
from app.copy import ABOUT_GUIDE_EN, ABOUT_GUIDE_ZH, COST_LINE_EN, COST_LINE_ZH
from app.i18n import JS_KEYS, catalog
from app.main import create_app
from app.pages import render_about, render_index

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
APP_JS = (STATIC / "app.js").read_text(encoding="utf-8")
APP_CSS = (STATIC / "app.css").read_text(encoding="utf-8")

LANGS = ("zh-Hant", "zh-Hans", "en", "ja")
INSUFFICIENT_KEYS = ("check_label_insufficient_signals", "check_coverage_insufficient")
BAND_PHRASES = ("風險參考：低", "风险参考：低", "風險參考", "Risk reference", "信心：低", "Confidence: low")
PROBE_TEXT = "As an AI language model, I cannot browse the internet. " * 8


def _insufficient_branch() -> str:
    match = re.search(
        r'if \(label === "insufficient_signals"[^{]*\{(?P<body>.*?)\n    \}',
        APP_JS,
        re.DOTALL,
    )
    assert match, "renderCheck insufficient_signals branch not found"
    return match.group("body")


@pytest.mark.parametrize("lang", LANGS)
def test_ck02_insufficient_strings_present_and_bandless(lang):
    pack = catalog(lang)
    for key in INSUFFICIENT_KEYS:
        value = pack.get(key)
        assert value, (lang, key)
        for phrase in BAND_PHRASES:
            assert phrase not in value, (lang, key, phrase)
    coverage = pack["check_coverage_insufficient"]
    for char in ("低", "中", "高"):
        assert char not in coverage, (lang, char)
    assert not re.search(r"\b(low|mid|high)\b", coverage.casefold()), lang
    assert not re.search(r"traffic[\s-]?light", " ".join(pack[k] for k in INSUFFICIENT_KEYS), re.I)


def test_ck02_exact_delta_strings():
    assert catalog("zh-Hant")["check_label_insufficient_signals"] == "訊號不足，唔代表低風險"
    assert catalog("en")["check_label_insufficient_signals"] == "Not enough signals — this does not mean low risk"


@pytest.mark.parametrize("lang", LANGS)
def test_ck02b_page_bundle_includes_insufficient_keys(lang):
    assert set(INSUFFICIENT_KEYS) <= set(JS_KEYS)
    html = render_index(lang)
    for key in INSUFFICIENT_KEYS:
        assert f'"{key}"' in html, (lang, key)


def test_ui_jsmap_insufficient_is_neutral_and_branch_skips_band_lines():
    match = re.search(r"const CHECK_BAND_CLASS = \{(?P<body>.*?)\};", APP_JS, re.DOTALL)
    assert match
    entry = re.search(r'insufficient_signals:\s*"([^"]*)"', match.group("body"))
    assert entry and "neutral" in entry.group(1)
    branch = _insufficient_branch()
    assert "check_label_insufficient_signals" in branch
    assert "check_coverage_insufficient" in branch
    assert "check_conf_" not in branch
    assert "check_partial" not in branch
    assert "check_label_low" not in branch


def test_ui_unknown_label_falls_back_to_insufficient():
    assert re.search(
        r'label === "insufficient_signals" \|\| !Object\.prototype\.hasOwnProperty\.call\(CHECK_BAND_CLASS, label\)',
        APP_JS,
    )


def test_ui_no_low_fallback():
    assert "check_label_low" not in APP_JS
    assert not re.search(r'\|\|\s*"low"', APP_JS)
    assert not re.search(r'insufficient_signals\s*:\s*"low"', APP_JS)


@pytest.mark.parametrize("selector", (".v2-band-neutral", ".v2-band-low"))
def test_ui_css_band_has_no_traffic_colours(selector):
    rules = re.findall(re.escape(selector) + r"\s*\{([^}]*)\}", APP_CSS)
    if selector == ".v2-band-neutral":
        assert rules, "missing .v2-band-neutral"
    for body in rules:
        lowered = body.casefold()
        for banned in ("green", "--ok", "--good", "--green", "--amber", "--red", "amber", "red"):
            assert banned not in lowered, (selector, banned)
        assert "#" not in lowered, (selector, "hex colour")
    if selector == ".v2-band-neutral":
        assert any("var(--ink)" in body or "var(--muted)" in body for body in rules)


def test_api_check_probe_is_insufficient_signals():
    response = TestClient(create_app()).post("/api/v2/check", json={"text": PROBE_TEXT})
    assert response.status_code == 200
    assert response.json()["check_overall_label"] == "insufficient_signals"


# WI-F05: Verify source kind/date picker + v2 error-path locale fallback.

KIND_VALUES = ("unknown", "official", "primary", "named_media", "community_post", "ai_answer")
KIND_KEYS = (
    "verify_kind_label",
    "verify_kind_unknown",
    "verify_kind_official",
    "verify_kind_primary",
    "verify_kind_named_media",
    "verify_kind_community_post",
    "verify_kind_ai_answer",
    "verify_date_label",
    "verify_kind_help",
)
CJK = re.compile(r"[\u3000-\u303f\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uff00-\uffef]")


def _js_function(name: str) -> str:
    match = re.search(r"\n  (?:async )?function " + name + r"\(.*?\n  \}\n", APP_JS, re.DOTALL)
    assert match, f"{name} not found in app.js"
    return match.group(0)


@pytest.mark.parametrize("lang", LANGS)
def test_ui_kind_default(lang):
    html = render_index(lang)
    select = re.search(r'<select id="verify-source-kind"[^>]*>(?P<body>.*?)</select>', html, re.DOTALL)
    assert select, lang
    options = re.findall(r'<option value="([^"]+)"([^>]*)>', select.group("body"))
    assert [value for value, _ in options] == list(KIND_VALUES), lang
    first_value, first_attrs = options[0]
    assert first_value == "unknown" and "selected" in first_attrs, lang
    assert [value for value, attrs in options if "selected" in attrs] == ["unknown"], lang
    assert "other" not in [value for value, _ in options]
    assert re.search(r'<input type="date" id="verify-source-date"', html), lang
    assert '<label for="verify-source-kind">' in html and '<label for="verify-source-date">' in html
    assert "@@VERIFY_" not in html, lang


@pytest.mark.parametrize("lang", LANGS)
def test_ui_ids_unique(lang):
    ids = re.findall(r'\bid="([^"]+)"', render_index(lang))
    duplicates = sorted({value for value in ids if ids.count(value) > 1})
    assert not duplicates, (lang, duplicates)


def test_ui_pasted_sources_never_sends_other():
    body = _js_function("pastedSources")
    assert '"other"' not in body and "'other'" not in body
    assert "verifySourceKind" in body and "verifySourceDate" in body
    assert 'document.getElementById("verify-source-kind")' in APP_JS
    assert 'document.getElementById("verify-source-date")' in APP_JS
    assert '|| "unknown"' in body
    assert re.search(r"kind:\s*kind,\s*date:\s*date", body)


def test_ui_v2_error_text_is_locale_matched():
    run_v2 = _js_function("runV2")
    assert "v2ErrorText(" in run_v2
    assert not re.search(r"detail\.message_zh\s*\|\|", run_v2)
    helper = _js_function("v2ErrorText")
    assert "message_en" in helper and "message_zh" in helper
    assert "document.documentElement.lang" in helper
    assert re.search(r'startsWith\("zh"\)', helper)


@pytest.mark.parametrize("endpoint", ("/api/v2/verify", "/api/v2/check"))
def test_api_v2_empty_text_error_has_english_message(endpoint):
    response = TestClient(create_app()).post(endpoint, json={"text": ""})
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["message_en"].strip()
    assert not CJK.search(detail["message_en"]), detail["message_en"]
    assert detail["message_zh"].strip()


@pytest.mark.parametrize("lang", LANGS)
def test_ui_kind_keys_present(lang):
    pack = catalog(lang)
    for key in KIND_KEYS:
        assert pack.get(key, "").strip(), (lang, key)
    assert "AI" in pack["verify_kind_help"]


# ENGSPEC-015 A15-01/02/04/07/08 (+ 014-DELTA ≤5-字 glosses KEEP): two exclusive entries, Check behind the
# AI check rate, how-to on /about. ES15-IR-03: the 014 three-peer ABOUT teaching is superseded.

PANEL_IDS = ("ai-check-rate", "verify-entry")
ENTRY_CHIPS = [("ai-check-rate", "entry-ai-check-rate"), ("verify-entry", "entry-verify")]
RETIRED_ENTRY_IDS = ("check-entry", "score-entry", "entry-check", "entry-score", "legacy-note", "check-btn")
GLOSS_UNIT = re.compile(r"[0-9A-Za-z\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
GLOSS_KEYS = (
    "lede",
    "entries_label",
    "ai_check_rate_title",
    "ai_check_rate_blurb",
    "verify_title",
    "verify_blurb",
    "verify_kind_help",
    "details_title",
    "lane_a_help",
    "lane_b_help",
)
ABOUT_HOWTO_MARKERS = {
    "zh-Hant": ("兩件事", "點用 AI 檢查率", "點用核對"),
    "en": ("Two features", "How to use the AI check rate", "How to use Verify"),
}
ABOUT_THREE_PEER_PHRASES = {
    "zh-Hant": ("三件事", "三個分開的功能", "不會合成一個總分", "分開計算", "點用 Check", "點用 AI 率"),
    "en": ("Three features", "three separate features", "never blended", "counted separately", "How to use Check", "How to use the AI rate"),
}
ABOUT_CHECK_BEHIND_PERCENT = {
    "zh-Hant": ("Check 信號", "25、55、85", "Check 不計入 AI 檢查率"),
    "en": ("Check signals", "25, 55, and 85", "Check is then left out of the AI check rate"),
}
ABOUT_VERIFY_LEAVES_PERCENT = {
    "zh-Hant": "不會改動 AI 檢查率",
    "en": "does not change the AI check rate",
}
K1_ZH = "訊號不足，唔代表低風險"


class _CharRefText(HTMLParser):
    """Collects text content; character references are decoded by the parser."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _decode_char_refs(fragment: str) -> str:
    parser = _CharRefText()
    parser.feed(fragment)
    parser.close()
    return "".join(parser.parts)


def _within_gloss(lang: str, text: str) -> bool:
    """DELTA-001 §1: ≤5 counted characters (zh-Hant) or ≤3 words (en); punctuation is not counted."""
    text = _decode_char_refs(text).strip()
    if lang == "zh-Hant":
        return len(GLOSS_UNIT.findall(text)) <= 5
    return len(text.split()) <= 3


def _card(page: str, card_id: str) -> str:
    match = re.search(r'<section class="card[^"]*" id="' + card_id + r'".*?</section>', page, re.DOTALL)
    assert match, card_id
    return match.group(0)


def _panel_tag(page: str, panel_id: str) -> str:
    match = re.search(r'<section class="card tab-panel" id="' + panel_id + r'"[^>]*>', page)
    assert match, panel_id
    return match.group(0)


class _NonScriptText(HTMLParser):
    """Collects text outside script elements; used so ui-pack JSON is not treated as chrome."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._script_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        if tag.lower() == "script":
            self._script_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._script_depth:
            self._script_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._script_depth == 0:
            self.parts.append(data)


def _visible(page: str) -> str:
    """Page text with script element content omitted (HTMLParser, not a tag-filter regex)."""
    parser = _NonScriptText()
    parser.feed(page)
    parser.close()
    return "".join(parser.parts)


@pytest.mark.parametrize("lang", LANGS)
def test_a15_01_exactly_two_entries_no_third_peer(lang):
    page = render_index(lang)
    nav = re.search(r'<nav class="entries"[^>]*>(?P<body>.*?)</nav>', page, re.DOTALL)
    assert nav, lang
    assert 'role="tablist"' in nav.group(0), lang
    chips = re.findall(r'<a class="entry[^"]*" href="#([^"]+)"[^>]*data-testid="([^"]+)"', nav.group("body"))
    assert chips == ENTRY_CHIPS, lang
    for panel_id in PANEL_IDS:
        assert page.count(f' id="{panel_id}"') == 1, (lang, panel_id)
        assert f'aria-controls="{panel_id}"' in nav.group("body"), (lang, panel_id)
    for retired in RETIRED_ENTRY_IDS:
        assert f'"{retired}"' not in page, (lang, retired)
    if lang == "zh-Hant":
        titles = re.findall(r"<strong>([^<]*)</strong>", nav.group("body"))
        assert titles == ["AI 檢查率", "核對"], titles


@pytest.mark.parametrize("lang", LANGS)
def test_a15_02_tabs_are_exclusive_and_share_the_draft(lang):
    page = render_index(lang)
    panels = re.findall(r'<section class="card tab-panel" id="([^"]+)"', page)
    assert panels == list(PANEL_IDS), lang
    # Static default is T1; JS keeps exactly one panel visible after that.
    assert " hidden" not in _panel_tag(page, "ai-check-rate"), lang
    assert " hidden" in _panel_tag(page, "verify-entry"), lang
    first_panel = page.index('<section class="card tab-panel"')
    for shared in ('id="essay"', 'id="rules"'):
        assert page.index(shared) < first_panel, (lang, shared)
    for outside in ('<section class="card" id="tips"', '<details class="card" id="settings"'):
        assert page.index(outside) > page.index('<section class="card tab-panel" id="verify-entry"'), (lang, outside)
    t1 = _card(page, "ai-check-rate")
    assert re.findall(r'<button type="button" id="([^"]+)"', t1) == ["score-btn"], lang
    for testid in ("ai-percent", "check-result", "headline-breakdown"):
        assert f'data-testid="{testid}"' in t1, (lang, testid)
    t2 = _card(page, "verify-entry")
    assert 'id="verify-btn"' in t2 and 'data-testid="ai-percent"' not in t2, lang


def test_a15_02_js_shows_one_panel_and_keeps_deep_links():
    show = _js_function("showTab")
    assert 'document.getElementById(tab.getAttribute("data-tab")).hidden = !on' in show
    assert "aria-selected" in show
    aliases = re.search(r"const TAB_ALIASES = \{(?P<body>.*?)\};", APP_JS, re.DOTALL)
    assert aliases
    mapping = dict(re.findall(r'"([^"]+)":\s*"([^"]+)"', aliases.group("body")))
    assert mapping["ai-check-rate"] == "ai-check-rate"
    assert mapping["verify-entry"] == "verify-entry"
    assert set(mapping.values()) == set(PANEL_IDS)
    assert 'showTab(tabFromHash() || storedTab() || "ai-check-rate");' in APP_JS
    assert "sessionStorage" in APP_JS


@pytest.mark.parametrize("lang", ("zh-Hant", "en"))
def test_a15_07_use_panels_carry_no_intro_paragraphs(lang):
    page = render_index(lang)
    pack = catalog(lang)
    guide = ABOUT_GUIDE_ZH if lang == "zh-Hant" else ABOUT_GUIDE_EN
    for title, paragraphs in guide:
        for paragraph in paragraphs:
            assert escape(paragraph) not in page, (lang, title, paragraph[:40])
    lede = re.search(r'<p class="lede">([^<]*)</p>', page)
    assert lede and _within_gloss(lang, lede.group(1)), lang
    nav = re.search(r'<nav class="entries".*?</nav>', page, re.DOTALL).group(0)
    for text in re.findall(r"<(?:strong|span)>([^<]*)</(?:strong|span)>", nav):
        assert _within_gloss(lang, text), (lang, text)
    exceptions = {escape(pack["one"]), escape(pack["headline_badge"])}
    for card_id in PANEL_IDS:
        card = _card(page, card_id)
        for text in re.findall(r"<(?:p|h2)\b[^>]*>([^<]*)</(?:p|h2)>", card):
            if text in exceptions:
                continue
            assert _within_gloss(lang, text), (lang, card_id, text)


@pytest.mark.parametrize("lang", ("zh-Hant", "en"))
def test_a15_07_no_phase_legacy_or_settings_walls_on_index(lang):
    pack = catalog(lang)
    for key in GLOSS_KEYS:
        assert _within_gloss(lang, pack[key]), (lang, key, pack[key])
    assert pack["check_phase"] == ""
    assert pack["ladder"] == ""
    assert "legacy_note" not in pack and "score_kicker" not in pack
    page = render_index(lang)
    assert 'data-testid="check-phase"' not in page
    assert "phase-note" not in page
    assert "部分信號" not in page
    assert "partial signal" not in page.lower()
    assert COST_LINE_ZH not in page and COST_LINE_EN not in page


@pytest.mark.parametrize("lang", ("zh-Hant", "en"))
def test_a15_08_about_teaches_two_features_with_check_behind_percent(lang):
    page = render_about(lang)
    positions = []
    for marker in ABOUT_HOWTO_MARKERS[lang]:
        heading = f"<h2>{escape(marker)}</h2>"
        assert page.count(heading) == 1, (lang, marker)
        positions.append(page.index(heading))
    assert positions == sorted(positions), lang
    for phrase in ABOUT_THREE_PEER_PHRASES[lang]:
        assert phrase not in page, (lang, phrase)
    _, rate_heading, verify_heading = (f"<h2>{escape(marker)}</h2>" for marker in ABOUT_HOWTO_MARKERS[lang])
    rate_section = page[page.index(rate_heading) : page.index(verify_heading)]
    for marker in ABOUT_CHECK_BEHIND_PERCENT[lang]:
        assert escape(marker) in rate_section, (lang, marker)
    # A15-04: the IR15-05 label is taught where Check feeds the percent.
    assert escape(catalog(lang)["check_label_insufficient_signals"]) in rate_section, lang
    verify_section = page[page.index(verify_heading) : page.index("<h2>", page.index(verify_heading) + 1)]
    assert ABOUT_VERIFY_LEAVES_PERCENT[lang] in verify_section, lang
    guide = ABOUT_GUIDE_ZH if lang == "zh-Hant" else ABOUT_GUIDE_EN
    assert lint_text("\n".join(p for _, paragraphs in guide for p in paragraphs)) == [], lang


def test_a15_04_k1_exact_and_k2_k4_under_ai_check_rate():
    assert catalog("zh-Hant")["check_label_insufficient_signals"] == K1_ZH
    for lang in ("zh-Hant", "en"):
        page = render_index(lang)
        pack = catalog(lang)
        ui_pack = re.search(r'<script type="application/json" id="ui-pack">(.*?)</script>', page, re.DOTALL)
        assert ui_pack, lang
        assert json.loads(ui_pack.group(1))["check_label_insufficient_signals"] == pack["check_label_insufficient_signals"]
        score = _card(page, "ai-check-rate")
        for testid in ("headline-badge", "nonschool-oneliner", "bilingual-caution"):
            assert page.count(f'data-testid="{testid}"') == 1, (lang, testid)
            assert f'data-testid="{testid}"' in score, (lang, testid)
        for key in ("one", "caution", "headline_badge"):
            assert escape(pack[key]) in score, (lang, key)
        # ES14D-IR-01: K1 is a Check RESULT label only, never static chrome under AI 率.
        assert pack["check_label_insufficient_signals"] not in _visible(page), lang


@pytest.mark.parametrize("lang", ("zh-Hant", "en"))
def test_a18_engspec014_header_and_footer_name_about_as_disclaimer(lang):
    pack = catalog(lang)
    if lang == "zh-Hant":
        assert pack["about"] == pack["about_title"] == "說明同免責"
    else:
        assert "about" in pack["about"].lower() and "disclaimer" in pack["about"].lower()
    link = f'<a href="/about?lang={lang}">{escape(pack["about"])}</a>'
    page = render_index(lang)
    assert link in page[page.index("<header>") : page.index("</header>")], lang
    assert link in page[page.index("<footer>") : page.index("</footer>")], lang
    about = render_about(lang)
    assert link in about[about.index("<footer>") : about.index("</footer>")], lang
    assert f"<h1>{escape(pack['about_title'])}</h1>" in about, lang
    hans = catalog("zh-Hans")["about"]
    assert "说明" in hans and "免责" in hans


# IR18-02: Check v2 breakdown / conflict rows must not fall through to the L0 role label.
def test_t_rl_01_role_label_has_check_v2_branch_before_l0_default():
    body = _js_function("roleLabel")
    branch = body.index('role === "check_v2"')
    label = body.index('t("role_check_v2")')
    fallback = body.index('return t("role_l0")')
    assert branch < label < fallback


@pytest.mark.parametrize("lang", LANGS)
def test_t_rl_02_role_check_v2_is_distinct_from_other_roles(lang):
    pack = catalog(lang)
    label = pack["role_check_v2"]
    assert label.strip(), lang
    for other in ("role_l0", "role_lane_a", "role_assist"):
        assert label != pack[other], (lang, other)
    assert lint_text(label) == [], lang


def test_t_rl_03_role_check_v2_ships_in_js_pack():
    assert "role_check_v2" in JS_KEYS
    for lang in ("zh-Hant", "en"):
        ui_pack = re.search(r'<script type="application/json" id="ui-pack">(.*?)</script>', render_index(lang), re.DOTALL)
        assert ui_pack, lang
        assert json.loads(ui_pack.group(1))["role_check_v2"] == catalog(lang)["role_check_v2"], lang


def _css_block(selector: str) -> str:
    match = re.search(r"(?m)^" + re.escape(selector) + r" \{\n(?P<body>.*?)\n\}", APP_CSS, re.DOTALL)
    assert match, selector
    return match.group("body")


def test_a17_01_success_chrome_replays_scored_text_and_lists_every_source():
    page = render_index("zh-Hant")
    t1 = _card(page, "ai-check-rate")
    assert t1.index('id="ai-percent"') < t1.index('data-testid="nonschool-oneliner"')
    assert t1.index('data-testid="bilingual-caution"') < t1.index('id="ai-layout-note"')
    assert t1.index('id="ai-layout-note"') < t1.index('id="ai-replay"') < t1.index('id="ai-reasons"')
    replay = _js_function("renderReplay")
    surface = _js_function("replaySurface")
    painted = _js_function("renderPainted")
    assert replay.index('mode === "fail"') < replay.index("replaySurface")
    assert "aiReplay.hidden = false" in replay
    assert "aiReasons.hidden = false" in replay
    assert "if (!sources.length)" not in replay
    assert "sources.forEach" in replay
    assert "reasonBlock(source" in replay
    assert "renderPainted(replayText, active)" in replay
    assert "highlights.replay_text" in surface
    assert "essay.value" not in surface and "essayAttachments" not in surface
    assert "essay.value" not in replay and "essayAttachments" not in replay and "joinedText" not in replay
    assert "lane_b" not in replay and "advice" not in replay
    assert "innerHTML" not in replay and "innerHTML" not in painted
    assert 'className = "ai-hl"' in painted
    assert 'createElement("mark")' in painted
    assert 'className = "mark"' not in painted
    assert "visually-hidden" in painted
    assert 't("hl_suspicious"' in painted
    spans = _js_function("certifiedSpans")
    assert "replayText.slice(start, end) === span.text" in spans
    assert "indexOf" not in spans
    assert "renderReplay(data, essayFromUpload);" in APP_JS


def test_a17_02_upload_note_and_no_prenormalize_paint():
    assert catalog("zh-Hant")["layout_may_differ"] == "排版可能同原本檔案唔一樣"
    for lang in ("en", "zh-Hans"):
        note = catalog(lang)["layout_may_differ"]
        assert note.strip(), lang
        folded = note.lower()
        assert "facsimile" not in folded
        assert "一模一樣" not in note
        assert "identical" not in folded
    origin = _js_function("uploadOrigin")
    assert 'fromUpload === true' in origin
    assert 'replay_origin === "extract"' in origin
    assert "layout_may_differ === true" in origin
    assert "essayAttachments" not in origin
    assert "essay.value" not in origin
    replay = _js_function("renderReplay")
    assert 't("layout_may_differ")' in replay
    assert "uploadOrigin(data.highlights, fromUpload)" in replay
    surface = _js_function("replaySurface")
    assert surface.replace("highlights.replay_text", "").count("replay_text") == 0
    for name in ("replaySurface", "certifiedSpans", "renderPainted", "renderReplay"):
        body = _js_function(name)
        assert "essayAttachments" not in body, name
        assert "joinedText" not in body, name


def test_a17_16_highlight_is_not_color_only_and_disclaimers_remain():
    page = render_index("zh-Hant")
    score = _card(page, "ai-check-rate")
    pack = catalog("zh-Hant")
    for key in ("one", "caution", "headline_badge"):
        assert escape(pack[key]) in score, key
    for phrase in ("已證實係 AI", "學校判定", "school determination"):
        assert phrase not in pack["hl_suspicious"]
        assert phrase not in pack["layout_may_differ"]
        assert phrase not in pack["replay_reasons_title"]
    mark = _css_block(".mark")
    hl = _css_block(".ai-hl")
    assert "background" not in mark
    assert "text-decoration" not in mark
    assert "border-left" not in mark
    assert "background" in hl
    assert "underline" in hl
    assert "border-left" in hl
    focus = _css_block(".ai-hl:focus-visible")
    assert "outline: 3px solid var(--focus)" in focus
    assert "outline-offset: 2px" in focus
    assert "button:focus-visible" in APP_CSS
    assert "outline: 3px solid var(--focus)" in APP_CSS
    hidden = _css_block(".visually-hidden")
    assert "clip:" in hidden
    assert "color" not in hidden
    checked = _css_block('#ai-reasons [role="radio"][aria-checked="true"]')
    assert "underline" in checked


def test_a17_18_two_entries_and_a17_19_no_soft_pass_in_use_chrome():
    page = render_index("zh-Hant")
    nav = re.search(r'<nav class="entries"[^>]*>(?P<body>.*?)</nav>', page, re.DOTALL)
    assert nav
    chips = re.findall(r'<a class="entry[^"]*" href="#([^"]+)"[^>]*data-testid="([^"]+)"', nav.group("body"))
    assert chips == ENTRY_CHIPS
    assert 'id="ai-replay"' in _card(page, "ai-check-rate")
    assert 'id="ai-replay"' not in _card(page, "verify-entry")
    assert "Soft PASS" not in page
    assert "soft pass" not in page.lower()
    assert "Soft PASS" not in APP_JS
    assert "soft pass" not in APP_JS.lower()
    for key in ("layout_may_differ", "hl_suspicious", "replay_reasons_title"):
        assert key in JS_KEYS
        assert "Soft PASS" not in catalog("zh-Hant")[key]
        assert "soft pass" not in catalog("en")[key].lower()
