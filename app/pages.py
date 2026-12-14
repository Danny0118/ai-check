"""Server-rendered pages. One display language per response."""

from __future__ import annotations

import html
import json

from app.copy import ABOUT_GUIDE_EN, ABOUT_GUIDE_ZH, ABOUT_LIMITS_EN, ABOUT_LIMITS_ZH, APP_TITLE
from app.i18n import JS_KEYS, LANGS, catalog, normalize_lang
from app.l1_local import L1_URL_PLACEHOLDER

_PAGE_TOP = """<!DOCTYPE html>
<html lang="@@HTML_LANG@@" dir="@@DIR@@">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>@@TITLE@@</title>
  <link rel="stylesheet" href="/static/app.css?v=plain">
</head>
<body>
  <div class="wrap">
"""

_PAGE_BOTTOM = """
  </div>
</body>
</html>
"""


def _fill(template: str, mapping: dict[str, str]) -> str:
    page = template
    for key, value in mapping.items():
        page = page.replace("@@" + key + "@@", value)
    return page


def render_index(lang: str | None = None) -> str:
    body = """
    <header>
      <p class="mark">ai-check</p>
      <div class="header-tools">
        <a href="/about?lang=@@LANG@@">@@ABOUT@@</a>
        <label class="lang-switch">@@LANGUAGE_LABEL@@
          <select id="lang-select" data-testid="lang-select">@@LANG_OPTIONS@@</select>
        </label>
      </div>
    </header>
    <h1>@@TITLE@@</h1>
    <p class="lede">@@LEDE@@</p>
    <nav class="entries" data-testid="v2-entries" role="tablist" aria-label="@@ENTRIES_LABEL@@">
      <a class="entry" href="#ai-check-rate" id="tab-ai-check-rate" role="tab" aria-controls="ai-check-rate" aria-selected="true" data-tab="ai-check-rate" data-testid="entry-ai-check-rate"><strong>@@AI_CHECK_RATE_TITLE@@</strong><span>@@AI_CHECK_RATE_BLURB@@</span></a>
      <a class="entry" href="#verify-entry" id="tab-verify-entry" role="tab" aria-controls="verify-entry" aria-selected="false" tabindex="-1" data-tab="verify-entry" data-testid="entry-verify"><strong>@@VERIFY_TITLE@@</strong><span>@@VERIFY_BLURB@@</span></a>
    </nav>
    <noscript><p>@@NOSCRIPT@@</p></noscript>
    <p id="alert" role="alert" hidden></p>
    <section class="card">
      <label for="essay">@@ESSAY_LABEL@@</label>
      <div class="composer" id="essay-composer">
        <div id="essay-chips" class="chips" data-testid="essay-chips"></div>
        <textarea id="essay" name="essay"></textarea>
      </div>
      <div class="row">
        <label class="file-btn">@@UPLOAD_ESSAY@@
          <input id="essay-file" data-testid="essay-file" type="file" multiple accept=".pdf,.doc,.docx,.ppt,.pptx,application/pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/vnd.ms-powerpoint,application/vnd.openxmlformats-officedocument.presentationml.presentation,.txt,.md,text/plain,text/markdown">
        </label>
      </div>
      <p id="essay-extract-status" class="quiet" data-testid="essay-extract-status" role="status"></p>
      <p class="quiet">@@ESSAY_LEGACY@@</p>
    </section>
    <section class="card">
      <label for="rules">@@RULES_LABEL@@</label>
      <div class="composer" id="rules-composer">
        <div id="rules-chips" class="chips" data-testid="rules-chips"></div>
        <textarea id="rules" name="rules"></textarea>
      </div>
      <div class="row">
        <label class="file-btn">@@UPLOAD_RULES@@
          <input id="rules-file" data-testid="rules-file" type="file" multiple accept=".txt,.md,.pdf,text/plain,text/markdown,application/pdf">
        </label>
      </div>
      <p id="extract-status" class="quiet" data-testid="rules-extract-status" role="status"></p>
    </section>
    <section class="card tab-panel" id="ai-check-rate" data-testid="ai-check-rate" role="tabpanel" aria-labelledby="tab-ai-check-rate">
      <h2 class="kicker">@@AI_CHECK_RATE_TITLE@@</h2>
      <p id="ai-percent" class="percent is-empty" data-testid="ai-percent" aria-live="polite">—</p>
      <div id="short-text-caution" class="short-text-caution-primary" data-testid="short-text-caution" hidden role="status" aria-live="polite">
        <p id="short-text-caution-primary" class="short-text-caution-primary-line" data-testid="short-text-caution-primary"></p>
        <p id="short-text-caution-supporting" class="short-text-caution-supporting-line" data-testid="short-text-caution-supporting"></p>
      </div>
      <p id="headline-badge" class="headline-badge" data-testid="headline-badge">@@HEADLINE_BADGE@@</p>
      <p class="oneliner" data-testid="nonschool-oneliner">@@ONE@@</p>
      <div class="caution" data-testid="bilingual-caution">@@CAUTION@@</div>
      <p id="headline-fail" class="headline-fail" data-testid="headline-fail" hidden role="status"></p>
      <div id="conflict-panel" class="conflict-panel" data-testid="conflict-panel" hidden></div>
      <div id="headline-breakdown" class="headline-breakdown" data-testid="headline-breakdown" hidden></div>
      <p id="ai-layout-note" class="quiet" data-testid="ai-layout-note" hidden></p>
      <div id="ai-replay" data-testid="ai-replay" hidden></div>
      <div id="ai-reasons" data-testid="ai-reasons" hidden></div>
      <p id="confidence-note" class="quiet" hidden></p>
      <div id="check-result" class="v2-result" data-testid="check-result" hidden aria-live="polite"></div>
      <div id="lane-a" data-testid="lane-a"></div>
      <div id="lane-b" data-testid="lane-b"></div>
      <div class="row">
        <button type="button" id="score-btn" disabled>@@SCORE_BTN@@</button>
      </div>
    </section>
    <section class="card tab-panel" id="verify-entry" data-testid="verify-entry" role="tabpanel" aria-labelledby="tab-verify-entry" hidden>
      <h2 id="verify-heading">@@VERIFY_TITLE@@</h2>
      <label for="verify-text">@@VERIFY_TEXT_LABEL@@</label>
      <textarea id="verify-text" name="verify-text"></textarea>
      <label for="verify-sources" class="v2-gap">@@VERIFY_SOURCES_LABEL@@</label>
      <textarea id="verify-sources" name="verify-sources"></textarea>
      <div class="v2-source-meta">
        <div>
          <label for="verify-source-kind">@@VERIFY_KIND_LABEL@@</label>
          <select id="verify-source-kind" name="verify-source-kind">
            <option value="unknown" selected>@@VERIFY_KIND_UNKNOWN@@</option>
            <option value="official">@@VERIFY_KIND_OFFICIAL@@</option>
            <option value="primary">@@VERIFY_KIND_PRIMARY@@</option>
            <option value="named_media">@@VERIFY_KIND_NAMED_MEDIA@@</option>
            <option value="community_post">@@VERIFY_KIND_COMMUNITY_POST@@</option>
            <option value="ai_answer">@@VERIFY_KIND_AI_ANSWER@@</option>
          </select>
        </div>
        <div>
          <label for="verify-source-date">@@VERIFY_DATE_LABEL@@</label>
          <input type="date" id="verify-source-date" name="verify-source-date">
        </div>
      </div>
      <p class="v2-help" id="verify-kind-help">@@VERIFY_KIND_HELP@@</p>
      <div class="row">
        <button type="button" id="verify-btn" disabled>@@VERIFY_BTN@@</button>
      </div>
      <div id="verify-result" class="v2-result" data-testid="verify-result" hidden aria-live="polite"></div>
    </section>
    <section class="card" id="tips" data-testid="tips" aria-labelledby="tips-heading">
      <h2 id="tips-heading">@@TIPS_HEADING@@</h2>
      <div id="tips-body">
        <p>@@GATE@@</p>
      </div>
    </section>
    <details class="card" id="settings">
      <summary>@@SETTINGS@@</summary>
      <p>@@COST@@</p>
      <div class="provider" data-testid="lane-a-settings">
        <h3>@@LANE_A_TITLE@@</h3>
        <p>@@LANE_A_HELP@@</p>
        <div class="kv">
          <label for="lane-a-source">@@LANE_A_PICK@@</label>
          <select id="lane-a-source">
            <option value="" selected>@@LANE_A_NONE@@</option>
            <option value="gptzero">GPTZero</option>
            <option value="copyleaks">Copyleaks</option>
            <option value="L1">@@OPT_L1@@</option>
            <option value="openai">OpenAI</option>
            <option value="anthropic">Anthropic</option>
            <option value="google">Google</option>
            <option value="nvidia">NVIDIA</option>
          </select>
        </div>
        <div id="lane-a-gptzero-fields" hidden>
          <div class="kv">
            <label for="gptzero-key">@@API_KEY@@</label>
            <input id="gptzero-key" type="password" autocomplete="off" spellcheck="false">
          </div>
        </div>
        <div id="lane-a-copyleaks-fields" hidden>
          <div class="kv">
            <label for="copyleaks-email">@@LANE_A_EMAIL@@</label>
            <input id="copyleaks-email" type="text" autocomplete="off" spellcheck="false">
          </div>
          <div class="kv">
            <label for="copyleaks-key">@@API_KEY@@</label>
            <input id="copyleaks-key" type="password" autocomplete="off" spellcheck="false">
          </div>
        </div>
        <div id="lane-a-L1-fields" hidden>
          <div class="kv">
            <label for="lane-a-l1-endpoint">@@L1_ENDPOINT@@</label>
            <input id="lane-a-l1-endpoint" type="url" autocomplete="off" placeholder="@@L1_URL_PLACEHOLDER@@">
          </div>
          <div class="kv">
            <label for="lane-a-l1-name">@@L1_NAME@@</label>
            <input id="lane-a-l1-name" type="text" autocomplete="off" placeholder="@@L1_NAME_PH@@">
          </div>
          <div class="kv">
            <label for="lane-a-l1-key">@@L1_KEY@@</label>
            <input id="lane-a-l1-key" type="password" autocomplete="off" spellcheck="false">
          </div>
        </div>
        <div id="lane-a-openai-fields" hidden>
          <div class="kv">
            <label for="lane-a-openai-key">@@API_KEY@@</label>
            <input id="lane-a-openai-key" type="password" autocomplete="off" spellcheck="false">
          </div>
          <div class="kv">
            <label for="lane-a-openai-model">@@MODEL@@</label>
            <input id="lane-a-openai-model" type="text" autocomplete="off">
          </div>
        </div>
        <div id="lane-a-anthropic-fields" hidden>
          <div class="kv">
            <label for="lane-a-anthropic-key">@@API_KEY@@</label>
            <input id="lane-a-anthropic-key" type="password" autocomplete="off" spellcheck="false">
          </div>
          <div class="kv">
            <label for="lane-a-anthropic-model">@@MODEL@@</label>
            <input id="lane-a-anthropic-model" type="text" autocomplete="off">
          </div>
        </div>
        <div id="lane-a-google-fields" hidden>
          <div class="kv">
            <label for="lane-a-google-key">@@API_KEY@@</label>
            <input id="lane-a-google-key" type="password" autocomplete="off" spellcheck="false">
          </div>
          <div class="kv">
            <label for="lane-a-google-model">@@MODEL@@</label>
            <input id="lane-a-google-model" type="text" autocomplete="off">
          </div>
        </div>
        <div id="lane-a-nvidia-fields" hidden>
          <div class="kv">
            <label for="lane-a-nvidia-key">@@API_KEY@@</label>
            <input id="lane-a-nvidia-key" type="password" autocomplete="off" spellcheck="false">
          </div>
          <div class="kv">
            <label for="lane-a-nvidia-model">@@MODEL@@</label>
            <input id="lane-a-nvidia-model" type="text" autocomplete="off">
          </div>
        </div>
        <p class="quiet">@@LANE_A_SCOPE@@</p>
        <div class="kv">
          <label for="lane-a-min">@@LANE_A_MIN@@</label>
          <input id="lane-a-min" type="number" min="20" max="5000" value="255">
        </div>
      </div>
      <div class="provider estimate-choice" data-testid="estimate-choice">
        <h3>@@LANE_B_ON@@</h3>
        <p>@@LANE_B_HELP@@</p>
        <div class="kv">
          <label for="preference">@@CHOOSE_TITLE@@</label>
          <select id="preference">
            <option value="L0" selected>@@OPT_L0@@</option>
            <option value="L1">@@OPT_L1@@</option>
            <option value="openai">OpenAI</option>
            <option value="anthropic">Anthropic</option>
            <option value="google">Google</option>
            <option value="nvidia">NVIDIA</option>
          </select>
        </div>
      </div>
      <p class="quiet">@@KEY_NOTE@@</p>
      <div class="provider" data-testid="provider-local" data-provider="L1" hidden>
        <h3>@@LOCAL_TITLE@@</h3>
        <p>@@LOCAL_HELP@@</p>
        <div class="kv">
          <label for="l1-endpoint">@@L1_ENDPOINT@@</label>
          <input id="l1-endpoint" type="url" autocomplete="off" placeholder="@@L1_URL_PLACEHOLDER@@">
        </div>
        <div class="kv">
          <label for="l1-name">@@L1_NAME@@</label>
          <input id="l1-name" type="text" autocomplete="off" placeholder="@@L1_NAME_PH@@">
        </div>
        <div class="kv">
          <label for="l1-key">@@L1_KEY@@</label>
          <input id="l1-key" type="password" autocomplete="off" spellcheck="false">
        </div>
      </div>
      <div class="provider" data-testid="provider-openai" data-provider="openai" hidden>
        <h3>OpenAI</h3>
        <p>@@OPENAI_HELP@@</p>
        <div class="kv">
          <label for="openai-key">@@API_KEY@@</label>
          <input id="openai-key" type="password" autocomplete="off" spellcheck="false">
        </div>
        <div class="kv">
          <div>
            <label for="openai-override">@@OVERRIDE@@</label>
            <p class="quiet">@@OVERRIDE_HELP@@</p>
          </div>
          <label class="switch"><input id="openai-override" type="checkbox"><span class="switch-ui"></span></label>
        </div>
        <div class="kv" id="openai-base-row" hidden>
          <label for="openai-base">Base URL</label>
          <input id="openai-base" type="url" autocomplete="off">
        </div>
        <div class="kv">
          <label for="openai-model">@@MODEL@@</label>
          <input id="openai-model" type="text" autocomplete="off">
        </div>
      </div>
      <div class="provider" data-testid="provider-anthropic" data-provider="anthropic" hidden>
        <h3>Anthropic</h3>
        <p>@@ANTHROPIC_HELP@@</p>
        <div class="kv">
          <label for="anthropic-key">@@API_KEY@@</label>
          <input id="anthropic-key" type="password" autocomplete="off" spellcheck="false">
        </div>
        <div class="kv">
          <label for="anthropic-model">@@MODEL@@</label>
          <input id="anthropic-model" type="text" autocomplete="off">
        </div>
      </div>
      <div class="provider" data-testid="provider-google" data-provider="google" hidden>
        <h3>Google</h3>
        <p>@@GOOGLE_HELP@@</p>
        <div class="kv">
          <label for="google-key">@@API_KEY@@</label>
          <input id="google-key" type="password" autocomplete="off" spellcheck="false">
        </div>
        <div class="kv">
          <label for="google-model">@@MODEL@@</label>
          <input id="google-model" type="text" autocomplete="off">
        </div>
      </div>
      <div class="provider" data-testid="provider-nvidia" data-provider="nvidia" hidden>
        <h3>NVIDIA</h3>
        <p>@@NVIDIA_HELP@@</p>
        <div class="kv">
          <label for="nvidia-key">@@API_KEY@@</label>
          <input id="nvidia-key" type="password" autocomplete="off" spellcheck="false">
        </div>
        <div class="kv">
          <label for="nvidia-model">@@MODEL@@</label>
          <input id="nvidia-model" type="text" autocomplete="off">
        </div>
      </div>
      <p id="method-line" class="quiet" data-testid="method-line"></p>
    </details>
    <footer>
      <a href="/about?lang=@@LANG@@">@@ABOUT@@</a>
    </footer>
    <div id="ack-modal" class="modal" data-testid="ack-modal" hidden role="dialog" aria-modal="true" aria-labelledby="ack-title">
      <div class="modal-card">
        <h2 id="ack-title">@@ACK_TITLE@@</h2>
        <p>@@ACK_BODY@@</p>
        <button type="button" id="ack-btn">@@ACK_BTN@@</button>
      </div>
    </div>
    <!-- ack-modal-end -->
    <script type="application/json" id="ui-pack">@@UI_PACK@@</script>
    <script src="/static/app.js?v=ai-check"></script>
"""
    text = catalog(lang)
    options = []
    for code, name in LANGS:
        selected = " selected" if code == normalize_lang(lang) else ""
        options.append(f'<option value="{html.escape(code)}"{selected}>{html.escape(name)}</option>')
    ui_pack = json.dumps({key: text[key] for key in JS_KEYS}, ensure_ascii=False).replace("<", "\\u003c")
    mapping = {
        "HTML_LANG": html.escape(text["html_lang"]),
        "DIR": html.escape(text.get("dir", "ltr")),
        "LANG": html.escape(normalize_lang(lang)),
        "TITLE": html.escape(APP_TITLE),
        "ABOUT": html.escape(text["about"]),
        "LANGUAGE_LABEL": html.escape(text["language_label"]),
        "LANG_OPTIONS": "".join(options),
        "LEDE": html.escape(text["lede"]),
        "NOSCRIPT": html.escape(text["noscript"]),
        "ESSAY_LABEL": html.escape(text["essay_label"]),
        "UPLOAD_ESSAY": html.escape(text["upload_essay"]),
        "ESSAY_LEGACY": html.escape(text.get("essay_legacy") or "Legacy .doc (1997–2003) and .ppt (1997–2003) are not supported."),
        "RULES_LABEL": html.escape(text["rules_label"]),
        "UPLOAD_RULES": html.escape(text["upload_rules"]),
        "HEADLINE_BADGE": html.escape(text["headline_badge"]),
        "ONE": html.escape(text["one"]),
        "CAUTION": html.escape(text["caution"]),
        "SCORE_BTN": html.escape(text["score_btn"]),
        "ENTRIES_LABEL": html.escape(text["entries_label"]),
        "AI_CHECK_RATE_TITLE": html.escape(text["ai_check_rate_title"]),
        "AI_CHECK_RATE_BLURB": html.escape(text["ai_check_rate_blurb"]),
        "VERIFY_TITLE": html.escape(text["verify_title"]),
        "VERIFY_BLURB": html.escape(text["verify_blurb"]),
        "VERIFY_TEXT_LABEL": html.escape(text["verify_text_label"]),
        "VERIFY_SOURCES_LABEL": html.escape(text["verify_sources_label"]),
        "VERIFY_KIND_LABEL": html.escape(text["verify_kind_label"]),
        "VERIFY_KIND_UNKNOWN": html.escape(text["verify_kind_unknown"]),
        "VERIFY_KIND_OFFICIAL": html.escape(text["verify_kind_official"]),
        "VERIFY_KIND_PRIMARY": html.escape(text["verify_kind_primary"]),
        "VERIFY_KIND_NAMED_MEDIA": html.escape(text["verify_kind_named_media"]),
        "VERIFY_KIND_COMMUNITY_POST": html.escape(text["verify_kind_community_post"]),
        "VERIFY_KIND_AI_ANSWER": html.escape(text["verify_kind_ai_answer"]),
        "VERIFY_DATE_LABEL": html.escape(text["verify_date_label"]),
        "VERIFY_KIND_HELP": html.escape(text["verify_kind_help"]),
        "VERIFY_BTN": html.escape(text["verify_btn"]),
        "TIPS_HEADING": html.escape(text["tips_heading"]),
        "GATE": html.escape(text["gate"]),
        "SETTINGS": html.escape(text["settings"]),
        "COST": html.escape(text["cost"]),
        "LANE_A_PICK": html.escape(text["lane_a_pick"]),
        "LANE_A_NONE": html.escape(text["lane_a_none"]),
        "LANE_A_TITLE": html.escape(text["lane_a_title"]),
        "LANE_A_HELP": html.escape(text["lane_a_help"]),
        "LANE_A_SCOPE": html.escape(text["lane_a_scope"]),
        "LANE_A_MIN": html.escape(text["lane_a_min"]),
        "LANE_A_EMAIL": html.escape(text["lane_a_email"]),
        "LANE_B_ON": html.escape(text["lane_b_on"]),
        "LANE_B_HELP": html.escape(text["lane_b_help"]),
        "CHOOSE_TITLE": html.escape(text["choose_title"]),
        "CHOOSE_HELP": html.escape(text["choose_help"]),
        "OPT_AUTO": html.escape(text["opt_auto"]),
        "OPT_L0": html.escape(text["opt_l0"]),
        "OPT_L1": html.escape(text["opt_l1"]),
        "KEY_NOTE": html.escape(text["key_note"]),
        "LOCAL_TITLE": html.escape(text["local_title"]),
        "LOCAL_HELP": html.escape(text["local_help"]),
        "L1_ENDPOINT": html.escape(text["l1_endpoint"]),
        "L1_URL_PLACEHOLDER": html.escape(L1_URL_PLACEHOLDER),
        "L1_NAME": html.escape(text["l1_name"]),
        "L1_NAME_PH": html.escape(text["l1_name_ph"]),
        "L1_KEY": html.escape(text["l1_key"]),
        "L1_KEY_PH": html.escape(text["l1_key_ph"]),
        "API_KEY": html.escape(text["api_key"]),
        "API_KEY_PH": html.escape(text["api_key_ph"]),
        "MODEL": html.escape(text["model"]),
        "OPENAI_HELP": html.escape(text["openai_help"]),
        "OVERRIDE": html.escape(text["override"]),
        "OVERRIDE_HELP": html.escape(text["override_help"]),
        "ANTHROPIC_HELP": html.escape(text["anthropic_help"]),
        "GOOGLE_HELP": html.escape(text["google_help"]),
        "NVIDIA_HELP": html.escape(text["nvidia_help"]),
        "ACK_TITLE": html.escape(text["ack_title"]),
        "ACK_BODY": html.escape(text["ack_body"]),
        "ACK_BTN": html.escape(text["ack_btn"]),
        "UI_PACK": ui_pack,
    }
    return _fill(_PAGE_TOP, mapping) + _fill(body, mapping) + _PAGE_BOTTOM


def _about_sections(blocks: tuple[tuple[str, tuple[str, ...]], ...]) -> str:
    parts: list[str] = []
    for title, paragraphs in blocks:
        parts.append(f"<h2>{html.escape(title)}</h2>")
        parts.extend(f"<p>{html.escape(paragraph)}</p>" for paragraph in paragraphs)
    return "\n".join(parts)


def render_about(lang: str | None = None) -> str:
    text = catalog(lang)
    code = normalize_lang(lang)
    guide = ABOUT_GUIDE_ZH if code == "zh-Hant" else ABOUT_GUIDE_EN
    limits = ABOUT_LIMITS_ZH if code == "zh-Hant" else ABOUT_LIMITS_EN
    points = "\n".join(
        f"<li><p>{html.escape(text[key])}</p></li>" for key in ("eth1", "eth2", "eth3", "eth4", "eth5")
    )
    body = f"""
    <header>
      <p class="mark">ai-check</p>
      <a href="/?lang={html.escape(code)}">{html.escape(text["back"])}</a>
    </header>
    <h1>{html.escape(text["about_title"])}</h1>
    <p>{html.escape(text["not_pass"])}</p>
    {_about_sections(guide)}
    <h2>{html.escape(text["ethics_title"])}</h2>
    <ol class="about-list">
      {points}
    </ol>
    {_about_sections(limits)}
    <h2>{html.escape(text["ack_title"])}</h2>
    <p>{html.escape(text["ack_body"])}</p>
    <p>{html.escape(text["one"])}</p>
    <p>{html.escape(text["caution"])}</p>
    <h2>{html.escape(text["essay_label"])}</h2>
    <p>{html.escape(text["essay_hint"])}</p>
    <h2>{html.escape(text["settings"])}</h2>
    <p>{html.escape(text["cost"])}</p>
    <footer>
      <a href="/about?lang={html.escape(code)}">{html.escape(text["about"])}</a>
    </footer>
"""
    top = {
        "HTML_LANG": html.escape(text["html_lang"]),
        "DIR": html.escape(text.get("dir", "ltr")),
        "TITLE": html.escape(text["about_title"] + " · " + APP_TITLE),
    }
    return _fill(_PAGE_TOP, top) + body + _PAGE_BOTTOM
