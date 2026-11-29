/**
 * Genflow DocAudit Local Dashboard Controller (Vanilla ES Module).
 * Consumes BatchAuditReport JSON verbatim without recomputing policy or metrics.
 * Uses safe DOM creation (.textContent) only — never innerHTML for report data.
 */

import {
  MESSAGES,
  formatBytes,
  formatDateTime,
  formatDuration,
  formatNumber,
  formatScore,
  getLocale,
} from "/static/i18n.js";

const STATE_ORDER = {
  FAIL: 0,
  REVIEW: 1,
  NOT_ASSESSED: 2,
  PASS: 3,
};

const PAGE_SIZE = 200;

const appState = {
  report: null,
  artifacts: null,
  evaluation: null,
  evaluationByKey: new Map(),
  evaluationError: null,
  allDocs: [],
  filteredDocs: [],
  flaggedDocs: [],
  activeView: "queue", // "queue" | "all" | "rejected" | "evaluation"
  selectedIndex: -1, // index into allDocs
  currentPage: 1,
  filters: {
    search: "",
    state: "",
    status: "",
    reason: "",
    sort: "priority_asc",
  },
  lastTriggerEl: null,
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) {
    node.className = className;
  }
  if (text !== undefined && text !== null) {
    node.textContent = String(text);
  }
  return node;
}

function createStatusSvg(state) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("width", "14");
  svg.setAttribute("height", "14");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.6");
  svg.setAttribute("aria-hidden", "true");

  if (state === "FAIL") {
    const poly = document.createElementNS(ns, "polygon");
    poly.setAttribute("points", "5,1.5 11,1.5 14.5,5 14.5,11 11,14.5 5,14.5 1.5,11 1.5,5");
    const l1 = document.createElementNS(ns, "line");
    l1.setAttribute("x1", "5.5");
    l1.setAttribute("y1", "5.5");
    l1.setAttribute("x2", "10.5");
    l1.setAttribute("y2", "10.5");
    const l2 = document.createElementNS(ns, "line");
    l2.setAttribute("x1", "10.5");
    l2.setAttribute("y1", "5.5");
    l2.setAttribute("x2", "5.5");
    l2.setAttribute("y2", "10.5");
    svg.append(poly, l1, l2);
  } else if (state === "REVIEW") {
    const poly = document.createElementNS(ns, "polygon");
    poly.setAttribute("points", "8,1.5 14.8,13.5 1.2,13.5");
    const l1 = document.createElementNS(ns, "line");
    l1.setAttribute("x1", "8");
    l1.setAttribute("y1", "6");
    l1.setAttribute("x2", "8");
    l1.setAttribute("y2", "9.5");
    const dot = document.createElementNS(ns, "circle");
    dot.setAttribute("cx", "8");
    dot.setAttribute("cy", "11.5");
    dot.setAttribute("r", "0.6");
    dot.setAttribute("fill", "currentColor");
    svg.append(poly, l1, dot);
  } else if (state === "NOT_ASSESSED") {
    const circle = document.createElementNS(ns, "circle");
    circle.setAttribute("cx", "8");
    circle.setAttribute("cy", "8");
    circle.setAttribute("r", "6");
    circle.setAttribute("stroke-dasharray", "2.5 2");
    const line = document.createElementNS(ns, "line");
    line.setAttribute("x1", "5");
    line.setAttribute("y1", "8");
    line.setAttribute("x2", "11");
    line.setAttribute("y2", "8");
    svg.append(circle, line);
  } else {
    const circle = document.createElementNS(ns, "circle");
    circle.setAttribute("cx", "8");
    circle.setAttribute("cy", "8");
    circle.setAttribute("r", "6");
    const poly = document.createElementNS(ns, "polyline");
    poly.setAttribute("points", "5,8.2 7.2,10.4 11.2,5.8");
    svg.append(circle, poly);
  }
  return svg;
}

function createStatusBadge(state) {
  const clsMap = {
    FAIL: "fail",
    REVIEW: "review",
    NOT_ASSESSED: "not_assessed",
    PASS: "pass",
  };
  const cls = clsMap[state] || "not_assessed";
  const badge = el("span", `gf-badge gf-badge--${cls}`);
  badge.appendChild(createStatusSvg(state));
  badge.appendChild(el("span", "", MESSAGES.en.statusLabels[state] || state));
  return badge;
}

function addKvItem(dl, label, value, isMono = false, dirAuto = false) {
  const row = el("div", "gf-kv-item");
  const dt = el("dt", "", label);
  const dd = el("dd", isMono ? "gf-mono" : "", value);
  if (dirAuto) {
    dd.setAttribute("dir", "auto");
  }
  row.append(dt, dd);
  dl.appendChild(row);
}

function setupBrandMarkFallback() {
  const img = document.getElementById("brand-mark-img");
  const wrap = document.getElementById("brand-mark-wrap");
  if (!img || !wrap) return;
  img.addEventListener("error", () => {
    wrap.hidden = true;
  });
}

function renderHeaderAndArtifacts() {
  const { report, artifacts } = appState;
  document.getElementById("header-attribution").textContent =
    report.attribution || "Genflow DocAudit — powered by Docling";
  document.getElementById("schema-pill").textContent = `Schema v${report.schema_version}`;
  document.getElementById("header-run-meta").textContent =
    `Run ${report.run_id} · Completed ${formatDateTime(report.completed_at)}`;

  const bar = document.getElementById("artifact-bar");
  bar.replaceChildren();
  if (!artifacts) return;

  if (artifacts.brand_mark_available === false) {
    const wrap = document.getElementById("brand-mark-wrap");
    if (wrap) wrap.hidden = true;
  }

  let anyLink = false;
  if (artifacts.html_available) {
    const openLink = el("a", "gf-btn gf-btn-primary", MESSAGES.en.openHtmlReport);
    openLink.href = "/artifacts/report.html";
    openLink.target = "_blank";
    openLink.rel = "noopener";
    bar.appendChild(openLink);
    anyLink = true;
  }
  if (artifacts.csv_available) {
    const csvLink = el("a", "gf-btn gf-btn-secondary", MESSAGES.en.downloadCsvQueue);
    csvLink.href = "/artifacts/review-queue.csv";
    csvLink.download = "review-queue.csv";
    bar.appendChild(csvLink);
    anyLink = true;
  }
  if (artifacts.evaluation_available) {
    const evalLink = el("a", "gf-btn gf-btn-secondary", MESSAGES.en.downloadEvalJson);
    evalLink.href = "/artifacts/evaluation.json";
    evalLink.download = "evaluation.json";
    bar.appendChild(evalLink);
    anyLink = true;
  }
  if (!anyLink) {
    bar.appendChild(el("span", "gf-artifact-note", MESSAGES.en.artifactsUnavailable));
  }
}

function renderOverview() {
  const { report } = appState;
  const s = report.summary;
  const started = new Date(report.started_at).getTime();
  const completed = new Date(report.completed_at).getTime();
  const batchSeconds =
    !Number.isNaN(started) && !Number.isNaN(completed)
      ? Math.max(0, (completed - started) / 1000)
      : null;

  document.getElementById("overview-meta").textContent =
    `Total Inputs: ${formatNumber(s.input_count)} · ` +
    `Processed: ${formatNumber(s.processed_count)} · ` +
    `Rejected Pre-Conversion: ${formatNumber(s.rejected_count)} · ` +
    `Batch Duration: ${formatDuration(batchSeconds)}`;

  const kpiGrid = document.getElementById("kpi-grid");
  kpiGrid.replaceChildren();

  const cards = [
    ["FAIL", s.fail_count, "fail"],
    ["REVIEW", s.review_count, "review"],
    ["NOT_ASSESSED", s.not_assessed_count, "not_assessed"],
    ["PASS", s.pass_count, "pass"],
  ];

  for (const [state, count, cls] of cards) {
    const card = el("div", `gf-kpi-card gf-kpi-card--${cls}`);
    const label = el("div", "gf-kpi-label");
    label.appendChild(createStatusSvg(state));
    label.appendChild(el("span", "", MESSAGES.en.statusLabels[state]));
    const val = el("div", "gf-kpi-value", formatNumber(count));
    const desc = el("p", "gf-kpi-desc", MESSAGES.en.statusDescriptions[state]);
    card.append(label, val, desc);
    kpiGrid.appendChild(card);
  }

  const distBar = document.getElementById("dist-bar");
  const distLegend = document.getElementById("dist-legend");
  distBar.replaceChildren();
  distLegend.replaceChildren();

  const total = s.processed_count || 0;
  if (total > 0) {
    distBar.setAttribute(
      "aria-label",
      `Quality distribution across ${total} processed documents: ` +
        `FAIL ${s.fail_count}, REVIEW ${s.review_count}, ` +
        `NOT ASSESSED ${s.not_assessed_count}, PASS ${s.pass_count}.`
    );
    for (const [state, count, cls] of cards) {
      const pct = ((count / total) * 100).toFixed(1);
      if (count > 0) {
        const seg = el("div", `gf-dist-seg--${cls}`);
        seg.style.flexGrow = String(count);
        seg.style.flexBasis = "0";
        seg.title = `${MESSAGES.en.statusLabels[state]}: ${count} (${pct}%)`;
        distBar.appendChild(seg);
      }
      const li = el("li");
      li.appendChild(el("strong", "", `${MESSAGES.en.statusLabels[state]}: `));
      li.appendChild(el("span", "gf-num", `${formatNumber(count)} (${pct}%)`));
      distLegend.appendChild(li);
    }
  } else {
    distLegend.appendChild(el("li", "gf-muted", MESSAGES.en.emptyNoDocs));
  }

  // Environment & config snapshot
  const env = report.environment;
  const envDl = document.getElementById("env-kv");
  envDl.replaceChildren();
  addKvItem(envDl, "Docling Version", `${env.docling_version} (${env.docling_distribution})`, true);
  addKvItem(envDl, "Docling Core", env.docling_core_version, true);
  addKvItem(envDl, "PDF Pipeline / Backend", `${env.pdf_pipeline} / ${env.pdf_backend}`, true);
  addKvItem(envDl, "Python Version", env.python_version, true);
  addKvItem(envDl, "Platform", env.platform, true);
  addKvItem(envDl, "Offline Mode", String(env.offline_mode));

  const cfgContainer = document.getElementById("config-kv-container");
  cfgContainer.replaceChildren();
  const cfg = report.config_snapshot;
  if (!cfg) {
    cfgContainer.appendChild(el("p", "gf-muted", MESSAGES.en.noConfigSnapshot));
  } else {
    const cfgDl = el("dl", "gf-kv-grid");
    addKvItem(cfgDl, "Max File Size", formatBytes(cfg.max_file_size_bytes));
    addKvItem(cfgDl, "Max Pages", formatNumber(cfg.max_num_pages));
    addKvItem(
      cfgDl,
      "Document Timeout",
      cfg.document_timeout_seconds !== null ? `${cfg.document_timeout_seconds} s` : "None"
    );
    addKvItem(cfgDl, "Min Mean / Low Grade", `${cfg.min_mean_grade} / ${cfg.min_low_grade}`);
    addKvItem(cfgDl, "Near-Empty Threshold", `${cfg.near_empty_text_char_threshold} chars`);
    addKvItem(cfgDl, "Review on Warnings", String(cfg.review_on_warnings));
    cfgContainer.appendChild(cfgDl);
  }
}

function populateDynamicFilterOptions() {
  const statuses = new Set();
  const reasons = new Set();
  for (const doc of appState.allDocs) {
    statuses.add(doc.diagnostics.conversion_status);
    for (const r of doc.policy.reasons || []) {
      reasons.add(r.code);
    }
  }

  const statusSel = document.getElementById("filter-status");
  for (const st of [...statuses].sort()) {
    statusSel.appendChild(el("option", "", st));
  }

  const reasonSel = document.getElementById("filter-reason");
  for (const rc of [...reasons].sort()) {
    reasonSel.appendChild(el("option", "", rc));
  }

  document.getElementById("tab-rejected").textContent =
    `Rejected Inputs (${formatNumber(appState.report.rejected_inputs.length)})`;
}

function applyFiltersAndSort() {
  const { search, state, status, reason, sort } = appState.filters;
  const query = search.trim().toLowerCase();
  const collator = new Intl.Collator(getLocale(), { sensitivity: "base" });

  let list = appState.allDocs.filter((doc) => {
    if (appState.activeView === "queue" && doc.policy.quality_state === "PASS") {
      return false;
    }
    if (state && doc.policy.quality_state !== state) {
      return false;
    }
    if (status && doc.diagnostics.conversion_status !== status) {
      return false;
    }
    if (reason && !(doc.policy.reasons || []).some((r) => r.code === reason)) {
      return false;
    }
    if (query) {
      const hay =
        `${doc.diagnostics.source_name}\n${doc.diagnostics.source_path}\n${doc.diagnostics.source_sha256}`.toLowerCase();
      if (!hay.includes(query)) {
        return false;
      }
    }
    return true;
  });

  list = [...list].sort((a, b) => {
    if (sort === "filename_asc") {
      return collator.compare(a.diagnostics.source_path, b.diagnostics.source_path);
    }
    if (sort === "filename_desc") {
      return collator.compare(b.diagnostics.source_path, a.diagnostics.source_path);
    }
    if (sort === "duration_desc" || sort === "duration_asc") {
      const da = a.metrics.duration_seconds;
      const db = b.metrics.duration_seconds;
      if (da === null && db === null) return 0;
      if (da === null) return 1;
      if (db === null) return -1;
      return sort === "duration_desc" ? db - da : da - db;
    }
    // priority_asc and state_asc both sort FAIL > REVIEW > NOT_ASSESSED > PASS, then path
    const sa = STATE_ORDER[a.policy.quality_state] ?? 99;
    const sb = STATE_ORDER[b.policy.quality_state] ?? 99;
    if (sa !== sb) return sa - sb;
    return collator.compare(a.diagnostics.source_path, b.diagnostics.source_path);
  });

  appState.filteredDocs = list;
  appState.currentPage = 1;
  updateSortHeaderAttributes();
  renderDocumentTable();
  updateFlaggedNavButtons();
}

function updateSortHeaderAttributes() {
  const { sort } = appState.filters;
  const thFile = document.getElementById("th-filename");
  const thState = document.getElementById("th-state");
  const thDur = document.getElementById("th-duration");

  thFile.setAttribute(
    "aria-sort",
    sort === "filename_asc" ? "ascending" : sort === "filename_desc" ? "descending" : "none"
  );
  thState.setAttribute(
    "aria-sort",
    sort === "priority_asc" || sort === "state_asc" ? "ascending" : "none"
  );
  thDur.setAttribute(
    "aria-sort",
    sort === "duration_asc" ? "ascending" : sort === "duration_desc" ? "descending" : "none"
  );
}

function renderDocumentTable() {
  const tbody = document.getElementById("docs-tbody");
  const tableWrap = document.getElementById("docs-table-wrap");
  const emptyEl = document.getElementById("docs-empty-state");
  const countEl = document.getElementById("result-count");
  const pageBar = document.getElementById("pagination-bar");

  const totalAll = appState.allDocs.length;
  const totalFiltered = appState.filteredDocs.length;
  countEl.textContent =
    appState.activeView === "rejected"
      ? `Showing ${formatNumber(appState.report.rejected_inputs.length)} rejected input(s)`
      : `Showing ${formatNumber(totalFiltered)} of ${formatNumber(totalAll)} document(s)`;

  tbody.replaceChildren();
  if (totalFiltered === 0) {
    tableWrap.hidden = true;
    pageBar.hidden = true;
    emptyEl.hidden = false;
    emptyEl.replaceChildren();
    emptyEl.appendChild(
      el("p", "", totalAll === 0 ? MESSAGES.en.emptyNoDocs : MESSAGES.en.emptyNoMatch)
    );
    if (totalAll > 0) {
      const btn = el("button", "gf-btn gf-btn-secondary", "Reset Filters");
      btn.type = "button";
      btn.addEventListener("click", resetFilters);
      emptyEl.appendChild(btn);
    }
    return;
  }

  tableWrap.hidden = false;
  emptyEl.hidden = true;

  const totalPages = Math.max(1, Math.ceil(totalFiltered / PAGE_SIZE));
  const page = Math.min(appState.currentPage, totalPages);
  appState.currentPage = page;
  const start = (page - 1) * PAGE_SIZE;
  const slice = appState.filteredDocs.slice(start, start + PAGE_SIZE);

  if (totalPages > 1) {
    pageBar.hidden = false;
    document.getElementById("page-info").textContent = `Page ${page} of ${totalPages}`;
    document.getElementById("page-prev-btn").disabled = page <= 1;
    document.getElementById("page-next-btn").disabled = page >= totalPages;
  } else {
    pageBar.hidden = true;
  }

  const frag = document.createDocumentFragment();
  for (const doc of slice) {
    const tr = el("tr", "gf-doc-row");
    const isSelected = doc._idx === appState.selectedIndex;
    tr.setAttribute("aria-selected", isSelected ? "true" : "false");

    const th = el("th");
    th.setAttribute("scope", "row");
    th.setAttribute("data-label", "Document");
    const btn = el("button", "gf-row-select-btn gf-path", doc.diagnostics.source_path);
    btn.type = "button";
    btn.setAttribute("dir", "auto");
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      selectDocument(doc._idx, btn, true);
    });
    th.appendChild(btn);

    const tdFmt = el("td", "", (doc.diagnostics.input_format || "unrecognized").toUpperCase());
    tdFmt.setAttribute("data-label", "Format");

    const tdState = el("td");
    tdState.setAttribute("data-label", "State");
    tdState.appendChild(createStatusBadge(doc.policy.quality_state));

    const tdStatus = el("td", "gf-mono", doc.diagnostics.conversion_status);
    tdStatus.setAttribute("data-label", "Status");

    const tdReason = el("td");
    tdReason.setAttribute("data-label", "Primary Reason");
    if (doc.policy.reasons && doc.policy.reasons.length > 0) {
      tdReason.appendChild(el("span", "gf-code-tag", doc.policy.reasons[0].code));
    } else {
      tdReason.appendChild(el("span", "gf-muted", MESSAGES.en.noIssuesDetected));
    }

    const tdDur = el("td", "gf-num", formatDuration(doc.metrics.duration_seconds));
    tdDur.setAttribute("data-label", "Duration");

    tr.append(th, tdFmt, tdState, tdStatus, tdReason, tdDur);
    tr.addEventListener("click", () => selectDocument(doc._idx, btn, true));
    frag.appendChild(tr);
  }
  tbody.appendChild(frag);
}

function renderRejectedTable() {
  const rejected = appState.report.rejected_inputs || [];
  const wrap = document.getElementById("rejected-table-wrap");
  const empty = document.getElementById("rejected-empty-state");
  const tbody = document.getElementById("rejected-tbody");
  tbody.replaceChildren();

  if (rejected.length === 0) {
    wrap.hidden = true;
    empty.hidden = false;
    return;
  }

  wrap.hidden = false;
  empty.hidden = true;
  const frag = document.createDocumentFragment();
  for (const item of rejected) {
    const tr = el("tr");
    const th = el("th", "gf-path", item.source_path);
    th.setAttribute("scope", "row");
    th.setAttribute("dir", "auto");
    th.setAttribute("data-label", "Source Path");

    const tdName = el("td", "", item.source_name);
    tdName.setAttribute("dir", "auto");
    tdName.setAttribute("data-label", "Filename");

    const tdCode = el("td");
    tdCode.setAttribute("data-label", "Reason Code");
    tdCode.appendChild(el("span", "gf-code-tag", item.reason_code));

    const tdReason = el("td", "", item.reason);
    tdReason.setAttribute("data-label", "Explanation");

    tr.append(th, tdName, tdCode, tdReason);
    frag.appendChild(tr);
  }
  tbody.appendChild(frag);
}

function selectDocument(docIndex, triggerEl = null, focusDetail = false) {
  appState.selectedIndex = docIndex;
  if (triggerEl) {
    appState.lastTriggerEl = triggerEl;
  }
  renderDocumentTable();
  renderDetailInspector(focusDetail);
  updateFlaggedNavButtons();
}

function renderDetailInspector(focusDetail) {
  const pane = document.getElementById("detail-pane");
  const titleEl = document.getElementById("detail-title");
  const subEl = document.getElementById("detail-subtitle");
  const contentEl = document.getElementById("detail-content");
  contentEl.replaceChildren();

  const doc = appState.allDocs[appState.selectedIndex];
  if (!doc) {
    pane.classList.remove("is-open");
    titleEl.textContent = "Document Diagnostics";
    subEl.textContent = "Select a document row to inspect full evidence.";
    contentEl.appendChild(el("p", "gf-muted", "No document selected."));
    return;
  }

  pane.classList.add("is-open");
  const diag = doc.diagnostics;
  const m = doc.metrics;
  const conf = m.confidence;

  titleEl.textContent = diag.source_name;
  titleEl.setAttribute("dir", "auto");
  subEl.textContent = diag.source_path;
  subEl.setAttribute("dir", "auto");

  // Status + summary header
  const topRow = el("div", "gf-detail-block");
  const badgeRow = el("div");
  badgeRow.appendChild(createStatusBadge(doc.policy.quality_state));
  topRow.appendChild(badgeRow);
  contentEl.appendChild(topRow);

  // Reasons
  const reasonsBlock = el("div", "gf-detail-block");
  reasonsBlock.appendChild(el("h4", "", "Policy Reason Codes & Explanations"));
  if (doc.policy.reasons && doc.policy.reasons.length > 0) {
    const ul = el("ul", "gf-detail-list");
    for (const r of doc.policy.reasons) {
      const li = el("li");
      li.appendChild(el("span", "gf-code-tag", r.code));
      li.appendChild(el("span", "", ` [${r.severity.toUpperCase()}] ${r.message}`));
      ul.appendChild(li);
    }
    reasonsBlock.appendChild(ul);
  } else {
    reasonsBlock.appendChild(el("p", "gf-muted", MESSAGES.en.noIssuesDetected));
  }
  contentEl.appendChild(reasonsBlock);

  // Metrics & Identity
  const metricsBlock = el("div", "gf-detail-block");
  metricsBlock.appendChild(el("h4", "", "Metrics & Identity"));
  const dl = el("dl", "gf-kv-grid");
  const pageText =
    m.page_count_semantics === "paginated" && m.page_count !== null
      ? formatNumber(m.page_count)
      : m.page_count_semantics === "declarative_unpaginated"
      ? MESSAGES.en.unpaginated
      : MESSAGES.en.notAvailable;

  addKvItem(dl, "Conversion Status", diag.conversion_status, true);
  addKvItem(dl, "Input Format", (diag.input_format || "unrecognized").toUpperCase(), true);
  addKvItem(dl, "Page Count", pageText);
  addKvItem(dl, "Text Characters", formatNumber(m.text_character_count));
  addKvItem(
    dl,
    "Text Items / Tables / Pictures",
    `${formatNumber(m.text_item_count)} / ${formatNumber(m.table_count)} / ${formatNumber(m.picture_count)}`
  );
  addKvItem(dl, "Wall Duration", formatDuration(m.duration_seconds));
  addKvItem(dl, "File Size", formatBytes(diag.source_size_bytes));
  addKvItem(dl, "SHA-256", diag.source_sha256, true);
  addKvItem(dl, "Docling Version", doc.docling_version, true);
  metricsBlock.appendChild(dl);
  contentEl.appendChild(metricsBlock);

  // Confidence
  const confBlock = el("div", "gf-detail-block");
  confBlock.appendChild(el("h4", "", "Confidence Assessment"));
  const confDl = el("dl", "gf-kv-grid");
  addKvItem(
    confDl,
    "Confidence Available",
    conf.available
      ? `Yes (${conf.pages_assessed}/${conf.total_confidence_pages} pages)`
      : MESSAGES.en.notAvailable
  );
  addKvItem(
    confDl,
    "Mean / Low Grade",
    conf.available
      ? `${(conf.mean_grade || "unspecified").toUpperCase()} / ${(conf.low_grade || "unspecified").toUpperCase()}`
      : MESSAGES.en.notAvailable
  );
  addKvItem(confDl, "Parse Score", formatScore(conf.parse_score), true);
  addKvItem(confDl, "Layout Score", formatScore(conf.layout_score), true);
  addKvItem(confDl, "OCR Score", formatScore(conf.ocr_score), true);
  addKvItem(
    confDl,
    "Table Score",
    conf.table_score !== null && conf.table_score !== undefined
      ? formatScore(conf.table_score)
      : MESSAGES.en.tableScoreUnimplemented
  );
  confBlock.appendChild(confDl);
  contentEl.appendChild(confBlock);

  // Errors & Warnings
  const errBlock = el("div", "gf-detail-block");
  errBlock.appendChild(el("h4", "", `Errors (${diag.error_count}) & Warnings (${diag.warning_count})`));
  if (diag.errors && diag.errors.length > 0) {
    const ul = el("ul", "gf-detail-list");
    for (const err of diag.errors) {
      const li = el("li");
      li.appendChild(el("span", "gf-code-tag", err.category));
      const pg = err.page_no !== null && err.page_no !== undefined ? ` · p.${err.page_no}` : "";
      li.appendChild(el("span", "", ` [${err.component_type}${pg}] ${err.message}`));
      ul.appendChild(li);
    }
    errBlock.appendChild(ul);
  } else {
    errBlock.appendChild(el("p", "gf-muted", MESSAGES.en.noErrors));
  }

  if (diag.warnings && diag.warnings.length > 0) {
    const ul = el("ul", "gf-detail-list");
    for (const w of diag.warnings) {
      const li = el("li");
      li.appendChild(el("span", "gf-code-tag", w.category));
      li.appendChild(el("span", "", ` [${w.source}] ${w.message}`));
      ul.appendChild(li);
    }
    errBlock.appendChild(ul);
  } else {
    const note = diag.warning_attribution_note ? ` (${diag.warning_attribution_note})` : "";
    errBlock.appendChild(el("p", "gf-muted", `${MESSAGES.en.noWarnings}${note}`));
  }
  contentEl.appendChild(errBlock);

  // Timings
  const timBlock = el("div", "gf-detail-block");
  timBlock.appendChild(el("h4", "", "Docling Stage Timings"));
  if (m.timings_available && m.timings && Object.keys(m.timings).length > 0) {
    const timDl = el("dl", "gf-kv-grid");
    for (const key of Object.keys(m.timings).sort()) {
      const t = m.timings[key];
      addKvItem(timDl, key, `${formatDuration(t.total_seconds)} (${t.count}x)`, true);
    }
    timBlock.appendChild(timDl);
  } else {
    timBlock.appendChild(el("p", "gf-muted", MESSAGES.en.timingsNotCaptured));
  }
  contentEl.appendChild(timBlock);

  // Stage 7: Document Fidelity & RAG Diagnostics block (never mutates audit state)
  const evalBlock = el("div", "gf-detail-block");
  evalBlock.appendChild(el("h4", "", "Document Fidelity & RAG Diagnostics"));
  const evalRec = findEvaluationForDoc(doc);
  if (!evalRec) {
    const msg = appState.evaluationError
      ? `Evaluation artifact invalid: ${appState.evaluationError}`
      : MESSAGES.en.evaluationUnavailable;
    evalBlock.appendChild(el("p", "gf-muted", msg));
  } else {
    const metaDl = el("dl", "gf-kv-grid");
    addKvItem(
      metaDl,
      "Evaluation Mode",
      MESSAGES.en.evaluationModeLabels[evalRec.evaluation_mode] || evalRec.evaluation_mode
    );
    addKvItem(
      metaDl,
      "Availability",
      MESSAGES.en.evaluationAvailabilityLabels[evalRec.availability] || evalRec.availability
    );
    addKvItem(
      metaDl,
      "Ground Truth ID",
      evalRec.ground_truth_doc_id || MESSAGES.en.notAvailable,
      true
    );
    addKvItem(
      metaDl,
      "Reference Modalities",
      evalRec.ground_truth_modalities && evalRec.ground_truth_modalities.length > 0
        ? evalRec.ground_truth_modalities.join(", ")
        : "None (reference-free)"
    );
    evalBlock.appendChild(metaDl);

    for (const metric of evalRec.metrics || []) {
      const card = el("div", "gf-metric-card");
      const head = el("div", "gf-metric-head");
      head.appendChild(el("span", "gf-code-tag", metric.metric_name));
      const badgeCls = `gf-eval-badge gf-eval-badge--${metric.availability}`;
      const availLabel =
        MESSAGES.en.evaluationAvailabilityLabels[metric.availability] || metric.availability;
      const valText =
        metric.value === null || metric.value === undefined
          ? availLabel
          : typeof metric.value === "boolean"
          ? metric.value
            ? "Yes"
            : "No"
          : typeof metric.value === "number" && !Number.isInteger(metric.value)
          ? formatScore(metric.value)
          : formatNumber(metric.value);
      head.appendChild(el("span", badgeCls, `${valText} · ${availLabel}`));
      card.appendChild(head);

      const methodLbl =
        MESSAGES.en.evaluationMethodLabels[metric.evaluation_method] || metric.evaluation_method;
      card.appendChild(
        el(
          "div",
          "gf-metric-meta",
          `Method: ${methodLbl} · Source: ${metric.evidence_source}`
        )
      );
      if (metric.reason_codes && metric.reason_codes.length > 0) {
        card.appendChild(
          el("div", "gf-metric-meta", `Reasons: ${metric.reason_codes.join(", ")}`)
        );
      }
      card.appendChild(el("div", "gf-metric-meta", `Note: ${metric.limitations}`));
      evalBlock.appendChild(card);
    }
  }
  contentEl.appendChild(evalBlock);

  if (focusDetail) {
    pane.focus();
  }
}

function findEvaluationForDoc(doc) {
  if (!appState.evaluation || !doc) return null;
  const diag = doc.diagnostics;
  return (
    appState.evaluationByKey.get(`${diag.source_sha256}\n${diag.source_path}`) ||
    appState.evaluationByKey.get(diag.source_sha256) ||
    null
  );
}

function formatMetricBrief(evalRec) {
  const highlights = [];
  for (const m of evalRec.metrics || []) {
    if (m.availability !== "assessed") continue;
    if (
      [
        "text_fidelity.nid",
        "layout_quality.heading_recall",
        "table_integrity.record_match",
        "rag_readiness.chunk_count",
        "layout_quality.heading_count",
      ].includes(m.metric_name)
    ) {
      const val =
        typeof m.value === "number" && !Number.isInteger(m.value)
          ? formatScore(m.value)
          : formatNumber(m.value);
      highlights.push(`${m.metric_name.split(".")[1]}=${val}`);
    }
  }
  return highlights.length > 0 ? highlights.slice(0, 4).join(" · ") : "No assessed metrics";
}

function renderEvaluationPanel() {
  const warningEl = document.getElementById("evaluation-warning");
  const summaryBar = document.getElementById("evaluation-summary-bar");
  const tableWrap = document.getElementById("evaluation-table-wrap");
  const tbody = document.getElementById("evaluation-tbody");
  const emptyEl = document.getElementById("evaluation-empty-state");

  warningEl.hidden = true;
  warningEl.textContent = "";
  summaryBar.replaceChildren();
  tbody.replaceChildren();

  if (appState.evaluationError) {
    warningEl.hidden = false;
    warningEl.textContent = `Invalid sibling evaluation.json ignored: ${appState.evaluationError}`;
  } else if (appState.artifacts && appState.artifacts.evaluation_run_mismatch) {
    warningEl.hidden = false;
    warningEl.textContent =
      "Warning: sibling evaluation.json audit_run_id does not match this audit.json run_id.";
  }

  const ev = appState.evaluation;
  if (!ev) {
    tableWrap.hidden = true;
    emptyEl.hidden = false;
    emptyEl.textContent = appState.evaluationError
      ? `Unable to display evaluation results: ${appState.evaluationError}`
      : MESSAGES.en.evaluationUnavailable;
    return;
  }

  tableWrap.hidden = false;
  emptyEl.hidden = true;

  const s = ev.summary;
  const kpis = [
    ["Evaluation Mode", MESSAGES.en.evaluationModeLabels[ev.evaluation_mode] || ev.evaluation_mode],
    ["Assessed Documents", `${formatNumber(s.assessed_documents)} / ${formatNumber(s.total_documents)}`],
    ["Reference Metrics", formatNumber(s.reference_assessed_metric_count)],
    ["Heuristic Flags", formatNumber(s.heuristic_warning_count)],
  ];
  for (const [label, val] of kpis) {
    const card = el("div", "gf-kpi-card");
    card.appendChild(el("div", "gf-kpi-label", label));
    card.appendChild(el("div", "gf-kpi-value gf-num", val));
    card.appendChild(el("div", "gf-kpi-sub", `Chunker: ${ev.config_snapshot.chunker_backend}`));
    summaryBar.appendChild(card);
  }

  const frag = document.createDocumentFragment();
  for (const docEv of ev.documents || []) {
    const tr = el("tr", "gf-table-row");
    const th = el("th");
    th.setAttribute("scope", "row");
    th.setAttribute("data-label", "Document");
    const nameEl = el("div", "gf-doc-name", docEv.source_name);
    nameEl.setAttribute("dir", "auto");
    const pathEl = el("div", "gf-doc-path gf-mono", docEv.source_path);
    pathEl.setAttribute("dir", "auto");
    th.append(nameEl, pathEl);

    const tdMode = el(
      "td",
      "",
      MESSAGES.en.evaluationModeLabels[docEv.evaluation_mode] || docEv.evaluation_mode
    );
    tdMode.setAttribute("data-label", "Mode");

    const tdAvail = el("td");
    tdAvail.setAttribute("data-label", "Availability");
    tdAvail.appendChild(
      el(
        "span",
        `gf-eval-badge gf-eval-badge--${docEv.availability}`,
        MESSAGES.en.evaluationAvailabilityLabels[docEv.availability] || docEv.availability
      )
    );

    const tdMetrics = el("td", "gf-mono", formatMetricBrief(docEv));
    tdMetrics.setAttribute("data-label", "Key Metrics");

    const reasonsTxt =
      docEv.reason_codes && docEv.reason_codes.length > 0
        ? docEv.reason_codes.join(", ")
        : "No heuristic warnings";
    const tdReasons = el("td", "", reasonsTxt);
    tdReasons.setAttribute("data-label", "Reasons & Limitations");

    tr.append(th, tdMode, tdAvail, tdMetrics, tdReasons);
    frag.appendChild(tr);
  }
  tbody.appendChild(frag);
}

function updateFlaggedNavButtons() {
  const flagged = appState.flaggedDocs;
  const prevBtn = document.getElementById("prev-flagged-btn");
  const nextBtn = document.getElementById("next-flagged-btn");
  if (flagged.length === 0) {
    prevBtn.disabled = true;
    nextBtn.disabled = true;
    return;
  }
  prevBtn.disabled = false;
  nextBtn.disabled = false;
}

function stepFlagged(delta) {
  const flagged = appState.flaggedDocs;
  if (flagged.length === 0) return;

  const pos = flagged.findIndex((d) => d._idx === appState.selectedIndex);
  let targetPos = 0;
  if (pos === -1) {
    targetPos = delta > 0 ? 0 : flagged.length - 1;
  } else {
    targetPos = (pos + delta + flagged.length) % flagged.length;
  }
  selectDocument(flagged[targetPos]._idx, null, false);
}

function setActiveView(view) {
  appState.activeView = view;
  for (const id of ["tab-queue", "tab-all", "tab-rejected", "tab-evaluation"]) {
    const tab = document.getElementById(id);
    if (tab) {
      tab.setAttribute("aria-selected", tab.dataset.view === view ? "true" : "false");
    }
  }
  const isRejected = view === "rejected";
  const isEval = view === "evaluation";
  document.getElementById("filter-bar").hidden = isRejected || isEval;
  document.getElementById("doc-workspace").hidden = isRejected || isEval;
  document.getElementById("rejected-panel").hidden = !isRejected;
  document.getElementById("evaluation-panel").hidden = !isEval;
  document.querySelector(".gf-flagged-nav").hidden = isRejected || isEval;

  if (isRejected) {
    renderRejectedTable();
    document.getElementById("result-count").textContent =
      `Showing ${formatNumber(appState.report.rejected_inputs.length)} rejected input(s)`;
  } else if (isEval) {
    renderEvaluationPanel();
    const evCount = appState.evaluation ? (appState.evaluation.documents || []).length : 0;
    document.getElementById("result-count").textContent = appState.evaluation
      ? `Showing ${formatNumber(evCount)} evaluated document(s)`
      : "Document Fidelity evaluation unavailable for this run";
  } else {
    applyFiltersAndSort();
  }
}

function resetFilters() {
  appState.filters = {
    search: "",
    state: "",
    status: "",
    reason: "",
    sort: "priority_asc",
  };
  document.getElementById("search-input").value = "";
  document.getElementById("filter-state").value = "";
  document.getElementById("filter-status").value = "";
  document.getElementById("filter-reason").value = "";
  document.getElementById("sort-select").value = "priority_asc";
  applyFiltersAndSort();
}

function closeMobileDrawer() {
  const pane = document.getElementById("detail-pane");
  pane.classList.remove("is-open");
  if (appState.lastTriggerEl) {
    appState.lastTriggerEl.focus();
  }
}

function wireEvents() {
  document.getElementById("tab-queue").addEventListener("click", () => setActiveView("queue"));
  document.getElementById("tab-all").addEventListener("click", () => setActiveView("all"));
  document.getElementById("tab-rejected").addEventListener("click", () => setActiveView("rejected"));
  const evalTab = document.getElementById("tab-evaluation");
  if (evalTab) {
    evalTab.addEventListener("click", () => setActiveView("evaluation"));
  }

  document.getElementById("search-input").addEventListener("input", (e) => {
    appState.filters.search = e.target.value;
    applyFiltersAndSort();
  });
  document.getElementById("filter-state").addEventListener("change", (e) => {
    appState.filters.state = e.target.value;
    applyFiltersAndSort();
  });
  document.getElementById("filter-status").addEventListener("change", (e) => {
    appState.filters.status = e.target.value;
    applyFiltersAndSort();
  });
  document.getElementById("filter-reason").addEventListener("change", (e) => {
    appState.filters.reason = e.target.value;
    applyFiltersAndSort();
  });
  document.getElementById("sort-select").addEventListener("change", (e) => {
    appState.filters.sort = e.target.value;
    applyFiltersAndSort();
  });

  document.querySelectorAll(".gf-sort-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const col = btn.dataset.sortCol;
      if (col === "filename") {
        appState.filters.sort =
          appState.filters.sort === "filename_asc" ? "filename_desc" : "filename_asc";
      } else if (col === "duration") {
        appState.filters.sort =
          appState.filters.sort === "duration_desc" ? "duration_asc" : "duration_desc";
      } else {
        appState.filters.sort = "priority_asc";
      }
      document.getElementById("sort-select").value = appState.filters.sort;
      applyFiltersAndSort();
    });
  });

  document.getElementById("reset-filters-btn").addEventListener("click", resetFilters);
  document.getElementById("prev-flagged-btn").addEventListener("click", () => stepFlagged(-1));
  document.getElementById("next-flagged-btn").addEventListener("click", () => stepFlagged(1));
  document.getElementById("drawer-close-btn").addEventListener("click", closeMobileDrawer);

  document.getElementById("page-prev-btn").addEventListener("click", () => {
    if (appState.currentPage > 1) {
      appState.currentPage -= 1;
      renderDocumentTable();
    }
  });
  document.getElementById("page-next-btn").addEventListener("click", () => {
    appState.currentPage += 1;
    renderDocumentTable();
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      const pane = document.getElementById("detail-pane");
      if (pane.classList.contains("is-open")) {
        closeMobileDrawer();
      }
    }
  });
}

async function init() {
  setupBrandMarkFallback();
  wireEvents();

  try {
    const [reportRes, artifactsRes] = await Promise.all([
      fetch("/api/report"),
      fetch("/api/artifacts"),
    ]);
    if (!reportRes.ok) {
      throw new Error(`Failed to load audit report (HTTP ${reportRes.status}).`);
    }
    const report = await reportRes.json();
    const artifacts = artifactsRes.ok ? await artifactsRes.json() : null;

    appState.report = report;
    appState.artifacts = artifacts;
    appState.evaluation = null;
    appState.evaluationByKey = new Map();
    appState.evaluationError = artifacts ? artifacts.evaluation_error || null : null;

    if (artifacts && artifacts.evaluation_available) {
      try {
        const evalRes = await fetch("/api/evaluation");
        if (evalRes.ok) {
          const evalData = await evalRes.json();
          appState.evaluation = evalData;
          for (const item of evalData.documents || []) {
            appState.evaluationByKey.set(`${item.source_sha256}\n${item.source_path}`, item);
            if (!appState.evaluationByKey.has(item.source_sha256)) {
              appState.evaluationByKey.set(item.source_sha256, item);
            }
          }
        } else {
          appState.evaluationError = `HTTP ${evalRes.status}`;
        }
      } catch (evalErr) {
        appState.evaluationError = evalErr.message || String(evalErr);
      }
    }

    const evCount = appState.evaluation ? (appState.evaluation.documents || []).length : 0;
    const evTab = document.getElementById("tab-evaluation");
    if (evTab) {
      evTab.textContent = appState.evaluation
        ? `Fidelity & RAG (${formatNumber(evCount)})`
        : "Fidelity & RAG";
    }

    appState.allDocs = (report.documents || []).map((doc, idx) => ({ ...doc, _idx: idx }));
    appState.flaggedDocs = appState.allDocs
      .filter((d) => d.policy.quality_state === "FAIL" || d.policy.quality_state === "REVIEW")
      .sort((a, b) => {
        const sa = STATE_ORDER[a.policy.quality_state] ?? 99;
        const sb = STATE_ORDER[b.policy.quality_state] ?? 99;
        if (sa !== sb) return sa - sb;
        return a.diagnostics.source_path.localeCompare(b.diagnostics.source_path);
      });

    renderHeaderAndArtifacts();
    renderOverview();
    populateDynamicFilterOptions();

    // Default to Priority Queue when non-PASS items exist, else All Documents
    const hasQueueItems = appState.allDocs.some((d) => d.policy.quality_state !== "PASS");
    setActiveView(hasQueueItems ? "queue" : "all");

    if (appState.flaggedDocs.length > 0) {
      selectDocument(appState.flaggedDocs[0]._idx, null, false);
    } else if (appState.allDocs.length > 0) {
      selectDocument(appState.allDocs[0]._idx, null, false);
    }
  } catch (err) {
    const errBox = document.getElementById("load-error");
    errBox.hidden = false;
    errBox.textContent = `Unable to load audit report: ${err.message || err}`;
  }
}

init();
