(function () {
  const UI = JSON.parse(document.getElementById("ui-pack").textContent);
  const ACK_KEY = "ai_check_ack_v1";
  const modal = document.getElementById("ack-modal");
  const scoreBtn = document.getElementById("score-btn");
  const ackBtn = document.getElementById("ack-btn");
  const essay = document.getElementById("essay");
  const rules = document.getElementById("rules");
  const percent = document.getElementById("ai-percent");
  const headlineBadge = document.getElementById("headline-badge");
  const shortTextCaution = document.getElementById("short-text-caution");
  const shortTextCautionPrimary = document.getElementById("short-text-caution-primary");
  const shortTextCautionSupporting = document.getElementById("short-text-caution-supporting");
  const headlineFail = document.getElementById("headline-fail");
  const conflictPanel = document.getElementById("conflict-panel");
  const headlineBreakdown = document.getElementById("headline-breakdown");
  const tipsBody = document.getElementById("tips-body");
  const confidence = document.getElementById("confidence-note");
  const methodLine = document.getElementById("method-line");
  const alertBox = document.getElementById("alert");
  const extractStatus = document.getElementById("extract-status");
  const fileInput = document.getElementById("rules-file");
  const essayFile = document.getElementById("essay-file");
  const essayExtractStatus = document.getElementById("essay-extract-status");
  const essayChips = document.getElementById("essay-chips");
  const rulesChips = document.getElementById("rules-chips");
  const checkResult = document.getElementById("check-result");
  const aiReplay = document.getElementById("ai-replay");
  const aiReasons = document.getElementById("ai-reasons");
  const layoutNote = document.getElementById("ai-layout-note");
  const verifyBtn = document.getElementById("verify-btn");
  const verifyResult = document.getElementById("verify-result");
  const verifyText = document.getElementById("verify-text");
  const verifySources = document.getElementById("verify-sources");
  const verifySourceKind = document.getElementById("verify-source-kind");
  const verifySourceDate = document.getElementById("verify-source-date");
  const MAX_VERIFY_SOURCES = 20;
  const MAX_ATTACHMENTS = 8;
  const MAX_JOINED_CHARS = 100000;
  const essayAttachments = [];
  const rulesAttachments = [];
  let attachmentSeq = 0;
  let essayQueue = Promise.resolve();
  let rulesQueue = Promise.resolve();

  const KIND = {
    homework_process: UI.kind_process,
    homework_structure: UI.kind_structure,
    rubric_alignment: UI.kind_alignment,
  };

  function formatPercent(value) {
    const number = Number(value);
    if (!Number.isFinite(number)) {
      return "—";
    }
    if (number === 100) {
      return "100";
    }
    return number.toFixed(1);
  }

  function t(key, values) {
    let text = UI[key] || "";
    if (!values) {
      return text;
    }
    Object.keys(values).forEach(function (name) {
      text = text.split("{" + name + "}").join(values[name]);
    });
    return text;
  }

  function acked() {
    try {
      return window.localStorage.getItem(ACK_KEY) === "1";
    } catch (err) {
      return false;
    }
  }

  function requirementsText() {
    return rulesAttachments.length ? joinedText(rulesAttachments) : rules.value;
  }

  function selectedPreference() {
    const picked = document.getElementById("preference");
    return picked ? picked.value : "L0";
  }

  function laneBOn() {
    return selectedPreference() !== "L0";
  }

  function selectedDetectors() {
    const picked = document.getElementById("lane-a-source");
    return picked && picked.value ? [picked.value] : [];
  }

  function laneAModelValue(kind) {
    const source = selectedDetectors()[0] || "";
    if (source === "L1") {
      return document.getElementById(kind === "key" ? "lane-a-l1-key" : "lane-a-l1-name").value;
    }
    if (source === "openai" || source === "anthropic" || source === "google" || source === "nvidia") {
      const suffix = kind === "key" ? "key" : "model";
      return document.getElementById("lane-a-" + source + "-" + suffix).value;
    }
    return "";
  }

  function aiModelChosen() {
    return laneBOn();
  }

  function syncPanels() {
    const chosen = selectedPreference();
    document.querySelectorAll("[data-provider]").forEach(function (panel) {
      panel.hidden = panel.getAttribute("data-provider") !== chosen;
    });
    const detector = selectedDetectors()[0] || "";
    ["gptzero", "copyleaks", "L1", "openai", "anthropic", "google", "nvidia"].forEach(function (id) {
      const fields = document.getElementById("lane-a-" + id + "-fields");
      if (fields) {
        fields.hidden = id !== detector;
      }
    });
    syncScoreButton();
  }

  function syncScoreButton() {
    const allowed = acked() && (!aiModelChosen() || requirementsText().trim().length >= 40);
    scoreBtn.disabled = !allowed;
    verifyBtn.disabled = !acked();
  }

  function syncAck() {
    const ok = acked();
    modal.hidden = ok;
    document.body.style.overflow = ok ? "" : "hidden";
    syncScoreButton();
    if (!ok) {
      ackBtn.focus();
    }
  }

  ackBtn.addEventListener("click", function () {
    try {
      window.localStorage.setItem(ACK_KEY, "1");
    } catch (err) {
      modal.hidden = false;
      return;
    }
    syncAck();
    essay.focus();
  });

  function showAlert(text) {
    if (!text) {
      alertBox.hidden = true;
      alertBox.textContent = "";
      return;
    }
    alertBox.hidden = false;
    alertBox.textContent = text;
  }

  function loadSettings() {
    try {
      const pref = window.localStorage.getItem("ai_check_pref");
      const allowed = { L0: 1, L1: 1, openai: 1, anthropic: 1, google: 1, nvidia: 1 };
      if (allowed[pref]) {
        document.getElementById("preference").value = pref;
      }
      document.getElementById("openai-override").checked = window.localStorage.getItem("ai_check_openai_override") === "1";
      const minChars = window.localStorage.getItem("ai_check_lane_a_min");
      if (minChars) {
        document.getElementById("lane-a-min").value = minChars;
      }
      const savedSource = window.localStorage.getItem("ai_check_lane_a_sources") || "";
      const source = savedSource.split(",")[0];
      const allowedSources = { gptzero: 1, copyleaks: 1, L1: 1, openai: 1, anthropic: 1, google: 1, nvidia: 1 };
      if (allowedSources[source]) {
        document.getElementById("lane-a-source").value = source;
      }
      syncOpenAIBase();
      syncPanels();
    } catch (err) {
      return;
    }
  }

  function saveSettings() {
    try {
      window.localStorage.setItem("ai_check_pref", selectedPreference());
      window.localStorage.setItem("ai_check_openai_override", document.getElementById("openai-override").checked ? "1" : "0");
      window.localStorage.setItem("ai_check_lane_a_min", document.getElementById("lane-a-min").value);
      window.localStorage.setItem("ai_check_lane_a_sources", selectedDetectors().join(","));
    } catch (err) {
      return;
    }
  }

  function roleLabel(role) {
    if (role === "lane_a") {
      return t("role_lane_a");
    }
    if (role === "assist") {
      return t("role_assist");
    }
    if (role === "check_v2") {
      return t("role_check_v2");
    }
    return t("role_l0");
  }

  function appendComponentRows(host, components) {
    (components || []).forEach(function (item) {
      const row = document.createElement("p");
      const label = roleLabel(item.role);
      const name = item.id && item.id !== item.role ? " · " + item.id : "";
      if (typeof item.percent === "number") {
        row.textContent = label + name + ": " + formatPercent(item.percent);
      } else {
        row.textContent = label + name + ": —";
      }
      host.appendChild(row);
    });
  }

  function renderConflictPanel(conflict, mode) {
    conflictPanel.replaceChildren();
    if (!conflict || conflict.severe !== true) {
      conflictPanel.hidden = true;
      return;
    }
    conflictPanel.hidden = false;
    const title = document.createElement("h3");
    title.textContent = t("conflict_title");
    conflictPanel.appendChild(title);
    const note = document.createElement("p");
    note.textContent = mode === "pro_override" ? t("conflict_pro_override") : t("conflict_gap_note");
    conflictPanel.appendChild(note);
    appendComponentRows(conflictPanel, conflict.components || []);
  }

  function renderHeadlineBreakdown(components) {
    headlineBreakdown.replaceChildren();
    const list = components || [];
    const hasLane = list.some(function (item) {
      return item.role === "lane_a" || item.role === "assist";
    });
    if (!hasLane) {
      headlineBreakdown.hidden = true;
      return;
    }
    headlineBreakdown.hidden = false;
    const title = document.createElement("h3");
    title.textContent = t("breakdown_title");
    headlineBreakdown.appendChild(title);
    appendComponentRows(headlineBreakdown, list);
  }

  function renderShortTextCaution(data) {
    if (!shortTextCaution || !shortTextCautionPrimary || !shortTextCautionSupporting) {
      return;
    }
    const show = data && data.short_text_caution === true;
    if (!show) {
      shortTextCaution.hidden = true;
      shortTextCautionPrimary.textContent = "";
      shortTextCautionSupporting.textContent = "";
      return;
    }
    const primary = typeof data.short_text_caution_primary === "string" && data.short_text_caution_primary
      ? data.short_text_caution_primary
      : t("short_text_caution_primary");
    const supporting = typeof data.short_text_caution_supporting === "string" && data.short_text_caution_supporting
      ? data.short_text_caution_supporting
      : t("short_text_caution_supporting");
    shortTextCautionPrimary.textContent = primary;
    shortTextCautionSupporting.textContent = supporting;
    shortTextCaution.hidden = false;
  }

  function renderHeadline(data) {
    const mode = data.headline_mode || "l0_only";
    const conflict = data.conflict || {};
    percent.classList.remove("is-fail");
    if (mode === "fail") {
      percent.textContent = "—";
      percent.classList.add("is-empty", "is-fail");
      headlineFail.hidden = false;
      headlineFail.textContent = t("headline_fail");
      headlineBadge.hidden = true;
      methodLine.textContent = t("headline_fail");
      renderShortTextCaution({ short_text_caution: false });
    } else {
      percent.textContent = formatPercent(data.headline_percent);
      percent.classList.remove("is-empty", "is-fail");
      headlineFail.hidden = true;
      headlineFail.textContent = "";
      headlineBadge.hidden = false;
      headlineBadge.textContent = t("headline_badge");
      if (mode === "pro_override") {
        methodLine.textContent = t("method_pro_override");
      } else if (mode === "weighted") {
        methodLine.textContent = t("method_weighted");
      } else {
        methodLine.textContent = t("method_plain");
      }
      renderShortTextCaution(data);
    }
    renderConflictPanel(conflict, mode);
    renderHeadlineBreakdown(data.headline_components || []);
  }

  function clearReplay() {
    aiReplay.replaceChildren();
    aiReplay.hidden = true;
    aiReasons.replaceChildren();
    aiReasons.hidden = true;
    layoutNote.hidden = true;
    layoutNote.textContent = "";
  }

  function replaySurface(highlights) {
    if (!highlights || typeof highlights.replay_text !== "string") {
      return "";
    }
    return highlights.replay_text;
  }

  function uploadOrigin(highlights, fromUpload) {
    if (fromUpload === true) {
      return true;
    }
    if (!highlights || typeof highlights !== "object") {
      return false;
    }
    return highlights.replay_origin === "extract" || highlights.layout_may_differ === true;
  }

  function namedSources(highlights) {
    if (!highlights || !Array.isArray(highlights.sources)) {
      return [];
    }
    return highlights.sources.filter(function (source) {
      return !!source && typeof source === "object";
    });
  }

  function sourceLabel(source) {
    const id = source && source.source_id ? String(source.source_id) : "";
    if (id && UI["src_" + id]) {
      return t("src_" + id);
    }
    if (id === "local_heuristic_v0") {
      return t("role_l0");
    }
    return id;
  }

  function certifiedSpans(replayText, spans) {
    if (!Array.isArray(spans)) {
      return [];
    }
    return spans.filter(function (span) {
      if (!span || typeof span.text !== "string" || span.text === "") {
        return false;
      }
      const start = span.start;
      const end = span.end;
      if (!Number.isInteger(start) || !Number.isInteger(end)) {
        return false;
      }
      if (start < 0 || end <= start || end > replayText.length) {
        return false;
      }
      return replayText.slice(start, end) === span.text;
    });
  }

  function spanReason(span) {
    if (!span || typeof span !== "object") {
      return "";
    }
    if (typeof span.reason === "string" && span.reason.trim()) {
      return span.reason;
    }
    if (typeof span.reason_code === "string" && UI["reason_" + span.reason_code]) {
      return t("reason_" + span.reason_code);
    }
    return "";
  }

  function reasonNote(reason) {
    if (reason === "unlocatable" || reason === "證據不足" || reason === "insufficient" || reason === "fail_closed") {
      return t("vlabel_insufficient");
    }
    if (typeof reason === "string" && UI["reason_" + reason]) {
      return t("reason_" + reason);
    }
    return typeof reason === "string" ? reason : "";
  }

  function renderPainted(replayText, source) {
    const spans = source ? certifiedSpans(replayText, source.spans) : [];
    if (!spans.length) {
      return document.createTextNode(replayText);
    }
    const label = sourceLabel(source);
    const cuts = [0, replayText.length];
    spans.forEach(function (span) {
      cuts.push(span.start, span.end);
    });
    const points = Array.from(new Set(cuts)).sort(function (left, right) {
      return left - right;
    });
    const frag = document.createDocumentFragment();
    for (let index = 0; index < points.length - 1; index += 1) {
      const start = points[index];
      const end = points[index + 1];
      if (end <= start) {
        continue;
      }
      const chunk = replayText.slice(start, end);
      const hit = spans.some(function (span) {
        return span.start <= start && span.end >= end;
      });
      if (!hit) {
        frag.appendChild(document.createTextNode(chunk));
        continue;
      }
      const mark = document.createElement("mark");
      mark.className = "ai-hl";
      mark.appendChild(document.createTextNode(chunk));
      const hidden = document.createElement("span");
      hidden.className = "visually-hidden";
      hidden.textContent = t("hl_suspicious", { source: label });
      mark.appendChild(hidden);
      frag.appendChild(mark);
    }
    return frag;
  }

  function reasonBlock(source, current) {
    const block = document.createElement("section");
    const id = source && source.source_id ? String(source.source_id) : "";
    if (id) {
      block.dataset.sourceId = id;
    }
    if (current) {
      block.setAttribute("aria-current", "true");
    }
    const heading = document.createElement("h3");
    heading.textContent = sourceLabel(source);
    block.appendChild(heading);
    const lines = [];
    (source.spans || []).forEach(function (span) {
      const text = spanReason(span);
      if (text) {
        lines.push(text);
      }
    });
    (source.reasons || []).forEach(function (reason) {
      const text = reasonNote(reason);
      if (text) {
        lines.push(text);
      }
    });
    const insufficient = t("vlabel_insufficient");
    if (source.evidence_status && source.evidence_status !== "ok" && lines.indexOf(insufficient) < 0) {
      lines.push(insufficient);
    }
    lines.forEach(function (text) {
      addLine(block, text);
    });
    return block;
  }

  function renderReplay(data, fromUpload) {
    clearReplay();
    const mode = data.headline_mode || "l0_only";
    if (mode === "fail") {
      return;
    }
    const replayText = replaySurface(data.highlights);
    if (!replayText) {
      return;
    }
    const sources = namedSources(data.highlights);
    let activeId = sources.length ? String(sources[0].source_id || "") : "";
    aiReplay.hidden = false;
    aiReasons.hidden = false;
    if (uploadOrigin(data.highlights, fromUpload)) {
      layoutNote.hidden = false;
      layoutNote.textContent = t("layout_may_differ");
    }
    const title = document.createElement("h3");
    title.textContent = t("replay_reasons_title");
    aiReasons.appendChild(title);
    const switcher = document.createElement("div");
    switcher.setAttribute("role", "radiogroup");
    switcher.setAttribute("aria-label", t("replay_reasons_title"));
    if (sources.length > 1) {
      sources.forEach(function (source) {
        const id = String(source.source_id || "");
        const button = document.createElement("button");
        button.type = "button";
        button.setAttribute("role", "radio");
        button.dataset.sourceId = id;
        button.textContent = sourceLabel(source);
        button.addEventListener("click", function () {
          activeId = id;
          paint();
        });
        switcher.appendChild(button);
      });
      aiReasons.appendChild(switcher);
    }
    const list = document.createElement("div");
    aiReasons.appendChild(list);
    function paint() {
      const active = sources.find(function (source) {
        return String(source.source_id || "") === activeId;
      }) || null;
      aiReplay.replaceChildren(renderPainted(replayText, active));
      Array.from(switcher.querySelectorAll("[role='radio']")).forEach(function (button) {
        const on = button.dataset.sourceId === activeId;
        button.setAttribute("aria-checked", on ? "true" : "false");
      });
      list.replaceChildren();
      sources.forEach(function (source) {
        list.appendChild(reasonBlock(source, String(source.source_id || "") === activeId));
      });
    }
    paint();
  }

  function renderLanes(data) {
    renderLaneA(data.lane_a || {});
    renderDetection(data);
    renderLaneB(data.lane_b || {}, data.advice || null);
  }

  function renderDetection(data) {
    const lane = data.lane_a || {};
    if (!lane.status || lane.status === "off") {
      return;
    }
    const detection = data.detection || {};
    const host = document.getElementById("lane-a");
    const line = document.createElement("p");
    const reasons = detection.reasons || [];
    line.textContent = t("verdict_uncertain") + (reasons.length ? " " + reasons.join(" ") : "");
    host.insertBefore(line, host.firstChild);
  }

  function renderLaneA(lane) {
    const host = document.getElementById("lane-a");
    host.replaceChildren();
    if (!lane.status || lane.status === "off") {
      return;
    }
    const title = document.createElement("h3");
    title.textContent = t("lane_a_title");
    host.appendChild(title);
    const status = document.createElement("p");
    status.textContent = t("lane_status_" + lane.status);
    host.appendChild(status);
    if (lane.status === "insufficient_evidence") {
      const scope = document.createElement("p");
      scope.className = "quiet";
      scope.textContent = t("lane_a_scope");
      host.appendChild(scope);
    }
    (lane.sources || []).forEach(function (source) {
      const block = document.createElement("section");
      const heading = document.createElement("h4");
      heading.textContent = t("src_" + source.provider);
      block.appendChild(heading);
      if (source.status && source.status !== "ok") {
        const line = document.createElement("p");
        line.textContent = t("lane_status_" + source.status);
        block.appendChild(line);
      }
      (source.paragraphs || []).forEach(function (paragraph) {
        const row = document.createElement("p");
        const reason = t("reason_" + paragraph.reason_code);
        row.textContent = paragraph.excerpt ? paragraph.excerpt + " — " + reason : reason;
        block.appendChild(row);
      });
      if (typeof source.percent_note === "number") {
        const note = document.createElement("p");
        note.className = "quiet";
        note.textContent = t("percent_note", { percent: formatPercent(source.percent_note) });
        block.appendChild(note);
      }
      host.appendChild(block);
    });
  }

  function renderLaneB(lane, advice) {
    const host = document.getElementById("lane-b");
    host.replaceChildren();
    if ((!lane.status || lane.status === "off") && !advice) {
      return;
    }
    const title = document.createElement("h3");
    title.textContent = t("lane_b_notes");
    host.appendChild(title);
    const check = lane.check || null;
    if (check) {
      const reading = document.createElement("p");
      const bits = [];
      if (check.label === "human" || check.label === "mixed" || check.label === "ai") {
        bits.push(t("label_" + check.label));
      }
      if (typeof check.percent_note === "number") {
        bits.push(t("percent_note", { percent: formatPercent(check.percent_note) }));
      }
      reading.textContent = bits.join(" ");
      if (reading.textContent) {
        host.appendChild(reading);
      }
    }
    const adj = document.createElement("p");
    adj.textContent = t("lane_b_not_adjudication");
    host.appendChild(adj);
    if (advice) {
      appendList(host, advice.strengths);
      (advice.issues || []).forEach(function (issue) {
        const row = document.createElement("p");
        row.textContent = [issue.location, issue.explanation, issue.suggestion].filter(Boolean).join(" ");
        host.appendChild(row);
      });
      appendList(host, advice.revision_plan);
      appendList(host, advice.questions);
      appendList(host, advice.limitations);
      return;
    }
    (lane.notes || []).forEach(function (note) {
      const row = document.createElement("p");
      row.textContent = note;
      host.appendChild(row);
    });
  }

  function appendList(host, items) {
    (items || []).forEach(function (item) {
      const row = document.createElement("p");
      row.textContent = item;
      host.appendChild(row);
    });
  }

  function renderTips(payload) {
    tipsBody.replaceChildren();
    if (payload.refusal) {
      const p = document.createElement("p");
      p.textContent = payload.refusal.text || payload.refusal.text_zh || "";
      tipsBody.appendChild(p);
      return;
    }
    if (payload.tips_blocked || !payload.tips || payload.tips.length === 0) {
      const p = document.createElement("p");
      const gate = payload.gate || {};
      p.textContent = gate.message || gate.message_zh || "";
      tipsBody.appendChild(p);
      return;
    }
    const list = document.createElement("ol");
    payload.tips.forEach(function (tip) {
      if (!Object.prototype.hasOwnProperty.call(KIND, tip.kind)) {
        return;
      }
      if (tip.targets_detector_score !== false) {
        return;
      }
      const item = document.createElement("li");
      item.className = "tip";
      item.dataset.kind = tip.kind;
      const kind = document.createElement("div");
      kind.className = "kind";
      kind.textContent = KIND[tip.kind];
      const body = document.createElement("p");
      body.textContent = tip.text || tip.text_zh || "";
      item.appendChild(kind);
      item.appendChild(body);
      list.appendChild(item);
    });
    tipsBody.appendChild(list);
  }

  const VERIFY_LABEL_KEYS = {
    "有支援": "vlabel_supported",
    "有反證": "vlabel_countered",
    "證據不足": "vlabel_insufficient",
    "有爭議": "vlabel_disputed",
    "非事實主張": "vlabel_non_factual",
    ambiguous_stop: "vlabel_ambiguous",
  };

  function addLine(host, text, className) {
    if (!text) {
      return null;
    }
    const row = document.createElement("p");
    if (className) {
      row.className = className;
    }
    row.textContent = text;
    host.appendChild(row);
    return row;
  }

  function addHeading(host, text) {
    const heading = document.createElement("h3");
    heading.textContent = text;
    host.appendChild(heading);
  }

  function addCodes(host, title, prefix, codes) {
    addHeading(host, title);
    (codes || []).forEach(function (code) {
      addLine(host, t(prefix + code) || code, "quiet");
    });
  }

  const CHECK_BAND_CLASS = {
    insufficient_signals: "v2-band v2-band-neutral",
    low: "v2-band v2-band-low",
    mid_uncertain: "v2-band v2-band-mid",
    high: "v2-band v2-band-high",
  };

  function renderCheckTail(report) {
    const details = document.createElement("details");
    details.setAttribute("data-testid", "check-details");
    const summary = document.createElement("summary");
    summary.textContent = t("details_title");
    details.appendChild(summary);
    addHeading(details, t("check_votes_title"));
    (report.votes || []).forEach(function (vote) {
      const status = vote.status === "ok" ? t("vstatus_ok", { score: String(vote.score) }) : t("vstatus_" + vote.status);
      addLine(details, t("vote_" + vote.id) + ": " + status);
    });
    addCodes(details, t("check_cannot_title"), "cannot_", report.cannot_do);
    checkResult.appendChild(details);
  }

  function renderCheck(report) {
    checkResult.replaceChildren();
    addHeading(checkResult, t("check_signals_row"));
    const label = report.check_overall_label;
    if (label === "insufficient_signals" || !Object.prototype.hasOwnProperty.call(CHECK_BAND_CLASS, label)) {
      addLine(checkResult, t("check_label_insufficient_signals"), CHECK_BAND_CLASS.insufficient_signals);
      addLine(checkResult, t("check_coverage_insufficient"), "phase-note");
      renderCheckTail(report);
      return;
    }
    addLine(checkResult, t("check_label_" + label), CHECK_BAND_CLASS[label]);
    addLine(checkResult, t("check_conf_" + report.confidence));
    addLine(checkResult, t("check_stability_" + report.stability), "quiet");
    const coverage = report.check_coverage || {};
    const gaps = (coverage.stub_votes || []).concat(coverage.missing_votes || []);
    if (gaps.length) {
      addLine(checkResult, t("check_partial", { ids: gaps.join(", ") }), "phase-note");
    }
    renderCheckTail(report);
  }

  function verifyLabel(label) {
    return VERIFY_LABEL_KEYS[label] ? t(VERIFY_LABEL_KEYS[label]) : label;
  }

  function renderVerify(report) {
    verifyResult.replaceChildren();
    addHeading(verifyResult, t("verify_claims_title"));
    const claims = report.claims || [];
    if (!claims.length) {
      addLine(verifyResult, t("verify_none"));
    }
    claims.forEach(function (claim) {
      addLine(verifyResult, claim.text + " — " + verifyLabel(claim.label));
      const refs = (claim.supports || []).concat(claim.counters || []).map(function (ref) {
        return ref.source_id;
      });
      if (refs.length) {
        addLine(verifyResult, refs.join(", "), "quiet");
      }
    });
    const counts = report.verify_label_counts || {};
    addHeading(verifyResult, t("verify_counts_title"));
    Object.keys(counts).forEach(function (label) {
      if (counts[label] > 0) {
        addLine(verifyResult, verifyLabel(label) + ": " + counts[label]);
      }
    });
    addCodes(verifyResult, t("verify_cannot_title"), "vcannot_", report.verify_cannot_do);
  }

  function pastedSources() {
    const kind = (verifySourceKind && verifySourceKind.value) || "unknown";
    const date = (verifySourceDate && verifySourceDate.value) || "";
    return verifySources.value
      .split(/^\s*---\s*$/m)
      .map(function (block) {
        return block.trim();
      })
      .filter(Boolean)
      .slice(0, MAX_VERIFY_SOURCES)
      .map(function (block, index) {
        return { source_id: "s" + (index + 1), text: block, kind: kind, date: date };
      });
  }

  function v2ErrorText(detail) {
    const zh = (document.documentElement.lang || "").toLowerCase().startsWith("zh");
    return (zh ? detail.message_zh : detail.message_en) || t("alert_fail");
  }

  async function runV2(host, endpoint, body, render) {
    host.hidden = false;
    host.replaceChildren();
    if (!body.text.trim()) {
      addLine(host, t("v2_text_empty"));
      return;
    }
    host.setAttribute("aria-busy", "true");
    try {
      const response = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await response.json();
      if (!response.ok) {
        const detail = data.detail || {};
        addLine(host, v2ErrorText(detail));
        return;
      }
      render(data);
    } catch (err) {
      addLine(host, t("alert_offline"));
    } finally {
      host.removeAttribute("aria-busy");
    }
  }

  verifyBtn.addEventListener("click", async function () {
    if (!acked()) {
      syncAck();
      return;
    }
    verifyBtn.disabled = true;
    await runV2(verifyResult, "/api/v2/verify", {
      text: verifyText.value,
      sources: pastedSources(),
      l1: {
        endpoint: document.getElementById("l1-endpoint").value,
        model_name: document.getElementById("l1-name").value,
        api_key: document.getElementById("l1-key").value,
      },
    }, renderVerify);
    syncScoreButton();
  });

  function joinedText(items) {
    return items.map(function (item) {
      return item.text;
    }).join("\n\n");
  }

  function renderChips(listEl, items, onRemove) {
    listEl.replaceChildren();
    const composer = listEl.closest(".composer");
    if (composer) {
      composer.classList.toggle("has-chips", items.length > 0);
    }
    items.forEach(function (item) {
      const chip = document.createElement("span");
      chip.className = "chip";
      const name = document.createElement("span");
      name.className = "chip-name";
      name.textContent = item.name;
      name.title = item.name;
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "chip-x";
      remove.setAttribute("aria-label", t("remove", { name: item.name }));
      remove.textContent = "×";
      remove.addEventListener("click", function () {
        onRemove(item.id);
      });
      chip.appendChild(name);
      chip.appendChild(remove);
      listEl.appendChild(chip);
    });
    syncScoreButton();
  }

  function failureText(fileName, data) {
    const detail = (data && data.detail) || {};
    return fileName + "：" + (detail.message_zh || t("no_text"));
  }

  async function readFile(endpoint, file) {
    const body = new FormData();
    body.append("file", file);
    const response = await fetch(endpoint, { method: "POST", body: body });
    let data = {};
    try {
      data = await response.json();
    } catch (err) {
      data = {};
    }
    if (!response.ok || !data.text || !String(data.text).trim()) {
      return { ok: false, message: failureText(file.name, data) };
    }
    return { ok: true, text: String(data.text).trim() };
  }

  function removeAttachment(items, id, listEl, onRemove) {
    const index = items.findIndex(function (item) {
      return item.id === id;
    });
    if (index >= 0) {
      items.splice(index, 1);
    }
    renderChips(listEl, items, onRemove);
  }

  async function attachBatch(files, zone) {
    const notes = [];
    for (let index = 0; index < files.length; index += 1) {
      const file = files[index];
      zone.statusEl.textContent = t("reading", { name: file.name });
      if (zone.items.length >= MAX_ATTACHMENTS) {
        notes.push(t("file_limit", { name: file.name }));
        continue;
      }
      let result;
      try {
        result = await readFile(zone.endpoint, file);
      } catch (err) {
        notes.push(t("upload_fail", { name: file.name }));
        continue;
      }
      if (!result.ok) {
        notes.push(result.message);
        continue;
      }
      const current = joinedText(zone.items);
      const nextLength = current.length === 0 ? result.text.length : current.length + 2 + result.text.length;
      if (nextLength > MAX_JOINED_CHARS) {
        notes.push(t("too_long", { name: file.name }));
        continue;
      }
      attachmentSeq += 1;
      zone.items.push({ id: attachmentSeq, name: file.name, text: result.text });
      renderChips(zone.chipsEl, zone.items, zone.remove);
    }
    zone.finish(notes);
  }

  function removeEssay(id) {
    removeAttachment(essayAttachments, id, essayChips, removeEssay);
  }

  function removeRules(id) {
    removeAttachment(rulesAttachments, id, rulesChips, removeRules);
    finishRules([]);
  }

  function finishRules(notes) {
    const lines = notes.slice();
    if (rulesAttachments.length && joinedText(rulesAttachments).length < 40) {
      lines.push(t("rules_short"));
    }
    extractStatus.textContent = lines.join(" ");
  }

  essayFile.addEventListener("change", function () {
    const batch = Array.from(essayFile.files || []);
    essayFile.value = "";
    if (!batch.length) {
      return;
    }
    showAlert("");
    essayQueue = essayQueue.then(function () {
      return attachBatch(batch, {
        items: essayAttachments,
        chipsEl: essayChips,
        statusEl: essayExtractStatus,
        endpoint: "/api/essay/extract",
        remove: removeEssay,
        finish: function (notes) {
          essayExtractStatus.textContent = notes.join(" ");
        },
      });
    });
  });

  fileInput.addEventListener("change", function () {
    const batch = Array.from(fileInput.files || []);
    fileInput.value = "";
    if (!batch.length) {
      return;
    }
    showAlert("");
    rulesQueue = rulesQueue.then(function () {
      return attachBatch(batch, {
        items: rulesAttachments,
        chipsEl: rulesChips,
        statusEl: extractStatus,
        endpoint: "/api/requirements/extract",
        remove: removeRules,
        finish: finishRules,
      });
    });
  });

  scoreBtn.addEventListener("click", async function () {
    if (!acked()) {
      syncAck();
      return;
    }
    saveSettings();
    showAlert("");
    clearReplay();
    scoreBtn.disabled = true;
    percent.setAttribute("aria-busy", "true");
    const essayFromUpload = essayAttachments.length > 0;
    const essayText = essayAttachments.length ? joinedText(essayAttachments) : essay.value;
    const checkRun = runV2(checkResult, "/api/v2/check", { text: essayText }, renderCheck);
    const preference = laneBOn() && selectedPreference() !== "L0" ? selectedPreference() : "L0";
    const detectorSources = selectedDetectors();
    const openaiOverride = document.getElementById("openai-override").checked;
    const filledProviders = {
      openai: {
        api_key: document.getElementById("openai-key").value,
        model: document.getElementById("openai-model").value,
        base_url: openaiOverride ? document.getElementById("openai-base").value : "",
        override_base_url: openaiOverride,
      },
      anthropic: {
        api_key: document.getElementById("anthropic-key").value,
        model: document.getElementById("anthropic-model").value,
      },
      google: {
        api_key: document.getElementById("google-key").value,
        model: document.getElementById("google-model").value,
      },
      nvidia: {
        api_key: document.getElementById("nvidia-key").value,
        model: document.getElementById("nvidia-model").value,
      },
    };
    const providers = {
      openai: { api_key: "", model: "", base_url: "", override_base_url: false },
      anthropic: { api_key: "", model: "" },
      google: { api_key: "", model: "" },
      nvidia: { api_key: "", model: "" },
    };
    if (preference === "auto" || preference === "L2") {
      Object.keys(filledProviders).forEach(function (name) {
        providers[name] = filledProviders[name];
      });
    } else if (filledProviders[preference]) {
      providers[preference] = filledProviders[preference];
    }
    const sendLocal = preference === "auto" || preference === "L1" || preference === "L2";
    const payload = {
      essay: essayText,
      requirements_text: rulesAttachments.length ? joinedText(rulesAttachments) : rules.value,
      acknowledged: true,
      preference: preference,
      ui_lang: document.getElementById("lang-select").value,
      l1: {
        endpoint: sendLocal ? document.getElementById("l1-endpoint").value : "",
        model_name: sendLocal ? document.getElementById("l1-name").value : "",
        api_key: sendLocal ? document.getElementById("l1-key").value : "",
      },
      providers: providers,
      lane_a: {
        sources: detectorSources,
        min_chars: Number(document.getElementById("lane-a-min").value) || 255,
        gptzero_api_key: detectorSources.indexOf("gptzero") >= 0 ? document.getElementById("gptzero-key").value : "",
        copyleaks_email: detectorSources.indexOf("copyleaks") >= 0 ? document.getElementById("copyleaks-email").value : "",
        copyleaks_api_key: detectorSources.indexOf("copyleaks") >= 0 ? document.getElementById("copyleaks-key").value : "",
        model_api_key: laneAModelValue("key"),
        model_name: laneAModelValue("model"),
        model_endpoint: detectorSources[0] === "L1" ? document.getElementById("lane-a-l1-endpoint").value : "",
        model_base_url: "",
        model_override: false,
      },
      lane_b: { enabled: laneBOn() && preference !== "L0" },
    };
    try {
      const response = await fetch("/api/score", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await response.json();
      if (!response.ok) {
        const detail = data.detail || {};
        showAlert(detail.message_zh || t("alert_fail"));
        return;
      }
      renderHeadline(data);
      renderReplay(data, essayFromUpload);
      if (data.score.confidence_label && data.score.confidence_label !== "standard") {
        confidence.hidden = false;
        const key = data.score.confidence_label === "low" ? "confidence_low" : "confidence_mid";
        confidence.textContent = t(key, { band: String(data.score.confidence_band) });
      } else {
        confidence.hidden = true;
        confidence.textContent = "";
      }
      renderLanes(data);
      renderTips(data);
    } catch (err) {
      showAlert(t("alert_offline"));
    } finally {
      percent.removeAttribute("aria-busy");
      await checkRun;
      syncAck();
    }
  });

  function syncOpenAIBase() {
    document.getElementById("openai-base-row").hidden = !document.getElementById("openai-override").checked;
  }

  document.getElementById("openai-override").addEventListener("change", syncOpenAIBase);
  document.getElementById("lane-a-source").addEventListener("change", syncPanels);
  document.getElementById("preference").addEventListener("change", syncPanels);
  rules.addEventListener("input", syncScoreButton);
  ["openai-key", "anthropic-key", "google-key", "nvidia-key", "l1-name", "l1-endpoint"].forEach(function (id) {
    document.getElementById(id).addEventListener("input", syncScoreButton);
  });
  document.getElementById("lang-select").addEventListener("change", function () {
    const chosen = document.getElementById("lang-select").value;
    document.cookie = "ai_check_lang=" + encodeURIComponent(chosen) + ";path=/;max-age=31536000;samesite=lax";
    const url = new URL(window.location.href);
    url.searchParams.set("lang", chosen);
    window.location.href = url.toString();
  });

  const TAB_KEY = "ai_check_tab_v1";
  // #score-entry / #check-entry are old deep links kept as aliases for about 30 days.
  const TAB_ALIASES = {
    "ai-check-rate": "ai-check-rate",
    "score-entry": "ai-check-rate",
    "check-entry": "ai-check-rate",
    "verify-entry": "verify-entry",
  };
  const tabs = Array.from(document.querySelectorAll("[data-tab]"));

  function showTab(id) {
    tabs.forEach(function (tab) {
      const on = tab.getAttribute("data-tab") === id;
      tab.setAttribute("aria-selected", on ? "true" : "false");
      tab.tabIndex = on ? 0 : -1;
      document.getElementById(tab.getAttribute("data-tab")).hidden = !on;
    });
    try {
      window.sessionStorage.setItem(TAB_KEY, id);
    } catch (err) {
      // Tab memory is optional.
    }
  }

  function tabFromHash() {
    return TAB_ALIASES[window.location.hash.slice(1)] || "";
  }

  function storedTab() {
    try {
      return TAB_ALIASES[window.sessionStorage.getItem(TAB_KEY)] || "";
    } catch (err) {
      return "";
    }
  }

  tabs.forEach(function (tab, index) {
    tab.addEventListener("click", function (event) {
      event.preventDefault();
      const id = tab.getAttribute("data-tab");
      showTab(id);
      history.replaceState(null, "", "#" + id);
    });
    tab.addEventListener("keydown", function (event) {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") {
        return;
      }
      event.preventDefault();
      const next = tabs[(index + (event.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
      next.click();
      next.focus();
    });
  });
  window.addEventListener("hashchange", function () {
    const id = tabFromHash();
    if (id) {
      showTab(id);
    }
  });

  showTab(tabFromHash() || storedTab() || "ai-check-rate");
  loadSettings();
  syncAck();
})();
