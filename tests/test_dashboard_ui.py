"""UI, brand, accessibility, i18n, XSS, and live ES-module tests for the dashboard."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image

from genflow_docaudit.dashboard import DashboardServer
from genflow_docaudit.models import (
    BatchAuditReport,
    BatchAuditSummary,
    ConfidenceSummary,
    ConfigSnapshot,
    DocumentAuditResult,
    DocumentDiagnostics,
    DocumentMetrics,
    EnvironmentMetadata,
    PolicyReason,
    PolicyResult,
    QualityState,
    ReasonCode,
    RejectedInputRecord,
    SanitizedError,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = REPO_ROOT / "src" / "genflow_docaudit" / "dashboard" / "static"
BRAND_MARK = REPO_ROOT / "assets" / "brand" / "genflow-mark.png"


def _build_rich_report(*, schema_version: str = "1.1.0") -> dict[str, Any]:
    now = datetime(2026, 11, 29, 7, 30, 0, tzinfo=timezone.utc)
    report = BatchAuditReport(
        schema_version=schema_version,
        run_id=f"ui-test-{schema_version}",
        started_at=now,
        completed_at=now,
        environment=EnvironmentMetadata(
            python_version="3.12.16",
            platform="macOS-arm64",
            docling_version="2.154.0",
            docling_distribution="docling-slim",
            docling_core_version="2.108.0",
            pdf_pipeline="native",
            pdf_backend="pypdfium2",
            offline_mode=True,
        ),
        config_snapshot=(
            None
            if schema_version == "1.0.0"
            else ConfigSnapshot(
                max_file_size_bytes=50_000_000,
                recursive=True,
                allowed_formats=["pdf", "md"],
                reject_symlinks_outside_root=True,
                pdf_pipeline="native",
                pdf_backend="pypdfium2",
                max_num_pages=200,
                document_timeout_seconds=120.0,
                do_ocr=False,
                do_table_structure=True,
                artifacts_path_configured=False,
                capture_timings=True,
                capture_warnings=True,
                include_absolute_paths=False,
                include_extracted_text=False,
                near_empty_text_char_threshold=10,
                min_mean_grade="good",
                min_low_grade="fair",
                review_on_warnings=True,
                max_pages_for_review=None,
                min_chars_per_page_warning=40.0,
            )
        ),
        summary=BatchAuditSummary(
            input_count=5,
            discovered_count=4,
            rejected_count=1,
            processed_count=4,
            pass_count=1,
            review_count=1,
            not_assessed_count=1,
            fail_count=1,
        ),
        rejected_inputs=[
            RejectedInputRecord(
                source_path="inputs/skip_me.exe",
                source_name="skip_me.exe",
                reason_code="UNSUPPORTED_EXTENSION",
                reason="Unsupported extension.",
            )
        ],
        documents=[
            DocumentAuditResult(
                diagnostics=DocumentDiagnostics(
                    source_path='inputs/<script>alert("xss")</script>.pdf',
                    source_name='<script>alert("xss")</script>.pdf',
                    source_sha256="1" * 64,
                    source_size_bytes=1024,
                    input_format="pdf",
                    conversion_status="failure",
                    error_count=1,
                    errors=[
                        SanitizedError(
                            component_type="pdf_backend",
                            module_name="pypdfium2",
                            category="RuntimeError",
                            message="<b>Fatal</b> parser issue",
                        )
                    ],
                ),
                metrics=DocumentMetrics(
                    page_count=0,
                    page_count_semantics="paginated",
                    text_character_count=0,
                    text_item_count=0,
                    table_count=0,
                    picture_count=0,
                    item_count=0,
                    has_nonempty_output=False,
                    confidence=ConfidenceSummary(available=False),
                    timings_available=False,
                    duration_seconds=None if schema_version == "1.0.0" else 0.51,
                ),
                policy=PolicyResult(
                    quality_state=QualityState.FAIL,
                    review_required=True,
                    reasons=[
                        PolicyReason(
                            code=ReasonCode.CONVERSION_FAILURE,
                            message="Docling failed to convert document.",
                            severity="fail",
                        )
                    ],
                ),
                docling_version="2.154.0",
            ),
            DocumentAuditResult(
                diagnostics=DocumentDiagnostics(
                    source_path="inputs/日本語_résumé_ملف.pdf",
                    source_name="日本語_résumé_ملف.pdf",
                    source_sha256="2" * 64,
                    source_size_bytes=2048,
                    input_format="pdf",
                    conversion_status="partial_success",
                    error_count=1,
                    errors=[
                        SanitizedError(
                            component_type="pdf_pipeline",
                            module_name="native",
                            category="Warning",
                            page_no=2,
                            message="Partial warning",
                        )
                    ],
                ),
                metrics=DocumentMetrics(
                    page_count=2,
                    page_count_semantics="paginated",
                    text_character_count=18,
                    text_item_count=1,
                    table_count=0,
                    picture_count=1,
                    item_count=2,
                    has_nonempty_output=True,
                    confidence=ConfidenceSummary(available=False),
                    timings_available=False,
                    duration_seconds=None if schema_version == "1.0.0" else 1.40,
                ),
                policy=PolicyResult(
                    quality_state=QualityState.REVIEW,
                    review_required=True,
                    reasons=[
                        PolicyReason(
                            code=ReasonCode.NEAR_EMPTY_OUTPUT,
                            message="Extracted text per page below threshold.",
                            severity="review",
                        )
                    ],
                ),
                docling_version="2.154.0",
            ),
            DocumentAuditResult(
                diagnostics=DocumentDiagnostics(
                    source_path="inputs/notes.md",
                    source_name="notes.md",
                    source_sha256="3" * 64,
                    source_size_bytes=300,
                    input_format="md",
                    conversion_status="success",
                    error_count=0,
                ),
                metrics=DocumentMetrics(
                    page_count=None,
                    page_count_semantics="declarative_unpaginated",
                    text_character_count=240,
                    text_item_count=4,
                    table_count=1,
                    picture_count=0,
                    item_count=5,
                    has_nonempty_output=True,
                    confidence=ConfidenceSummary(available=False),
                    timings_available=False,
                    duration_seconds=None if schema_version == "1.0.0" else 0.04,
                ),
                policy=PolicyResult(
                    quality_state=QualityState.NOT_ASSESSED,
                    review_required=False,
                    reasons=[
                        PolicyReason(
                            code=ReasonCode.CONFIDENCE_UNAVAILABLE,
                            message="Confidence unavailable on native pipeline.",
                            severity="info",
                        )
                    ],
                ),
                docling_version="2.154.0",
            ),
            DocumentAuditResult(
                diagnostics=DocumentDiagnostics(
                    source_path="inputs/good.md",
                    source_name="good.md",
                    source_sha256="4" * 64,
                    source_size_bytes=512,
                    input_format="md",
                    conversion_status="success",
                    error_count=0,
                ),
                metrics=DocumentMetrics(
                    page_count=None,
                    page_count_semantics="declarative_unpaginated",
                    text_character_count=800,
                    text_item_count=12,
                    table_count=0,
                    picture_count=0,
                    item_count=12,
                    has_nonempty_output=True,
                    confidence=ConfidenceSummary(available=True, mean_score=0.92, low_score=0.80),
                    timings_available=False,
                    duration_seconds=None if schema_version == "1.0.0" else 0.05,
                ),
                policy=PolicyResult(
                    quality_state=QualityState.PASS,
                    review_required=False,
                    reasons=[],
                ),
                docling_version="2.154.0",
            ),
        ],
    )
    return json.loads(report.to_strict_json())


def _build_empty_report() -> dict[str, Any]:
    now = datetime(2026, 11, 29, 7, 30, 0, tzinfo=timezone.utc)
    report = BatchAuditReport(
        run_id="empty-ui-run",
        started_at=now,
        completed_at=now,
        environment=EnvironmentMetadata(
            python_version="3.12.16",
            platform="macOS-arm64",
            docling_version="2.154.0",
            docling_distribution="docling-slim",
            docling_core_version="2.108.0",
            pdf_pipeline="native",
            pdf_backend="pypdfium2",
            offline_mode=True,
        ),
        summary=BatchAuditSummary(
            input_count=0,
            discovered_count=0,
            rejected_count=0,
            processed_count=0,
            pass_count=0,
            review_count=0,
            not_assessed_count=0,
            fail_count=0,
        ),
        rejected_inputs=[],
        documents=[],
    )
    return json.loads(report.to_strict_json())


def test_brand_asset_integrity_and_static_security_accessibility() -> None:
    assert BRAND_MARK.is_file()
    with Image.open(BRAND_MARK) as img:
        assert img.format == "PNG"
        assert img.size == (124, 126)

    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    css = (STATIC_DIR / "styles.css").read_text(encoding="utf-8")
    app_js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    i18n_js = (STATIC_DIR / "i18n.js").read_text(encoding="utf-8")

    # Official brand mark, proportions, and attribution
    assert 'src="/assets/genflow-mark.png"' in html
    assert 'width="36"' in html and 'height="37"' in html
    assert "powered by Docling" in html
    assert "docling-logo" not in html.lower()

    # Accessibility & semantic HTML structure
    assert 'href="#main-content"' in html
    assert 'role="banner"' in html
    assert '<main id="main-content"' in html
    assert 'role="contentinfo"' in html
    assert 'scope="col"' in html
    assert 'aria-live="polite"' in html
    assert "aria-sort=" in html
    assert 'role="tablist"' in html

    # CSS tokens, logical properties, and reduced motion
    assert "--gf-brand-primary: #3730A3;" in css
    assert "--gf-brand-accent: #4F46E5;" in css
    assert "--gf-brand-tint: #EEF2FF;" in css
    assert "prefers-reduced-motion: reduce" in css
    assert "border-inline-start" in css
    assert "margin-inline-start" in css
    assert "inline-size: 36px;" in css
    assert "block-size: 37px;" in css

    # Security: no external network URLs, no inline JS/styles, no unsafe DOM sinks
    for content in (html, css, app_js, i18n_js):
        cleaned = content.replace("http://www.w3.org/2000/svg", "")
        assert not re.search(r"https?://", cleaned), "External URL found in dashboard asset"

    assert len(re.findall(r"<script\b", html)) == 1
    assert '<script type="module" src="/static/app.js"></script>' in html
    assert not re.search(r'\sstyle="', html)

    for js_src in (app_js, i18n_js):
        for unsafe_pattern in (
            r"\.\s*innerHTML\b",
            r"\.\s*outerHTML\b",
            r"\.\s*insertAdjacentHTML\b",
            r"\bdocument\.write\b",
            r"\beval\s*\(",
        ):
            assert not re.search(unsafe_pattern, js_src), f"Unsafe sink matched: {unsafe_pattern}"
    assert 'setAttribute("dir", "auto")' in app_js


def test_dashboard_es_modules_live_dom_workflows(tmp_path: Path) -> None:
    node = shutil.which("node")
    assert node is not None, "Node.js is required to verify vanilla ES modules"

    # Syntax check both JS modules
    subprocess.run([node, "--check", str(STATIC_DIR / "i18n.js")], check=True)
    subprocess.run([node, "--check", str(STATIC_DIR / "app.js")], check=True)

    # Prepare patched ES module bundle in tmp_path only resolving /static/i18n.js -> file:// URL
    i18n_dest = tmp_path / "i18n.js"
    app_dest = tmp_path / "app.js"
    i18n_dest.write_text((STATIC_DIR / "i18n.js").read_text(encoding="utf-8"), encoding="utf-8")
    app_text = (
        (STATIC_DIR / "app.js")
        .read_text(encoding="utf-8")
        .replace(
            'from "/static/i18n.js";',
            f'from "{i18n_dest.as_uri()}";',
        )
    )
    app_dest.write_text(app_text, encoding="utf-8")

    # Scenario 1: Rich v1.1.0 report with artifacts, evaluation.json, XSS filename, Unicode
    rich_dir = tmp_path / "rich"
    rich_dir.mkdir()
    rich_audit = rich_dir / "audit.json"
    rich_payload = _build_rich_report(schema_version="1.1.0")
    rich_audit.write_text(json.dumps(rich_payload), encoding="utf-8")
    (rich_dir / "report.html").write_text("<html></html>", encoding="utf-8")
    (rich_dir / "review-queue.csv").write_text("a,b\n", encoding="utf-8")
    (rich_dir / "evaluation.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0.0",
                "product": "genflow-docaudit",
                "attribution": "Genflow DocAudit — powered by Docling",
                "audit_run_id": rich_payload["run_id"],
                "audit_schema_version": "1.1.0",
                "evaluation_mode": "mixed",
                "evaluated_at": "2026-11-29T07:35:00Z",
                "environment": rich_payload["environment"],
                "config_snapshot": {
                    "ground_truth_configured": True,
                    "chunker_backend": "genflow_docling_tree_fallback",
                    "target_chunk_max_chars": 2000,
                    "tiny_chunk_min_chars": 80,
                    "near_empty_block_chars": 2,
                    "duplicate_block_min_chars": 40,
                },
                "summary": {
                    "total_documents": 1,
                    "assessed_documents": 1,
                    "not_assessed_documents": 0,
                    "unavailable_documents": 0,
                    "reference_based_documents": 0,
                    "reference_free_documents": 0,
                    "mixed_documents": 1,
                    "heuristic_warning_count": 0,
                    "reference_assessed_metric_count": 1,
                    "not_assessed_metric_count": 0,
                },
                "documents": [
                    {
                        "source_path": 'inputs/<script>alert("xss")</script>.pdf',
                        "source_name": '<script>alert("xss")</script>.pdf',
                        "source_sha256": "1" * 64,
                        "input_format": "pdf",
                        "conversion_status": "failure",
                        "evaluation_mode": "mixed",
                        "availability": "unavailable",
                        "ground_truth_doc_id": None,
                        "ground_truth_modalities": [],
                        "reason_codes": ["CONVERSION_UNUSABLE"],
                        "limitations": ["Conversion failed."],
                        "metrics": [
                            {
                                "metric_name": "text_fidelity.nid",
                                "dimension": "text_fidelity",
                                "value": None,
                                "unit": "score",
                                "availability": "unavailable",
                                "evaluation_method": "not_evaluated",
                                "evidence_source": "conversion_result",
                                "limitations": "Conversion unusable.",
                                "reason_codes": ["CONVERSION_UNUSABLE"],
                            }
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    # Scenario 2: Legacy v1.0.0 report (no config_snapshot, no evaluation.json)
    v10_dir = tmp_path / "v10"
    v10_dir.mkdir()
    v10_audit = v10_dir / "audit.json"
    v10_audit.write_text(json.dumps(_build_rich_report(schema_version="1.0.0")), encoding="utf-8")

    # Scenario 3: Empty report
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    empty_audit = empty_dir / "audit.json"
    empty_audit.write_text(json.dumps(_build_empty_report()), encoding="utf-8")

    # Scenario 4: Valid audit.json paired with malformed evaluation.json
    bad_eval_dir = tmp_path / "bad_eval"
    bad_eval_dir.mkdir()
    bad_eval_audit = bad_eval_dir / "audit.json"
    bad_eval_audit.write_text(json.dumps(rich_payload), encoding="utf-8")
    (bad_eval_dir / "evaluation.json").write_text("{corrupt-json", encoding="utf-8")
    empty_audit.write_text(json.dumps(_build_empty_report()), encoding="utf-8")

    runner_js = tmp_path / "ui_runner.mjs"
    runner_js.write_text(
        f"""
import assert from "node:assert/strict";

const STATIC_ELEMENT_IDS = [
  "brand-mark-wrap", "brand-mark-img", "header-attribution", "session-pill", "schema-pill",
  "header-run-meta", "artifact-bar", "privacy-banner", "load-error", "main-content",
  "overview-meta", "kpi-grid", "dist-bar", "dist-legend", "env-kv", "config-kv-container",
  "tab-queue", "tab-all", "tab-rejected", "tab-evaluation", "filter-bar", "search-input",
  "filter-state", "filter-status", "filter-reason", "sort-select", "reset-filters-btn",
  "result-count", "prev-flagged-btn", "next-flagged-btn", "doc-workspace", "th-filename",
  "th-state", "th-duration", "docs-table-wrap", "docs-tbody", "docs-empty-state",
  "pagination-bar", "page-prev-btn", "page-next-btn", "page-info", "detail-pane",
  "detail-title", "detail-subtitle", "drawer-close-btn", "detail-content", "rejected-panel",
  "rejected-table-wrap", "rejected-tbody", "rejected-empty-state", "evaluation-panel",
  "evaluation-warning", "evaluation-summary-bar", "evaluation-table-wrap", "evaluation-tbody",
  "evaluation-empty-state"
];

class MockClassList {{
  constructor() {{ this._set = new Set(); }}
  add(...names) {{
    names.forEach((n) => n.split(/\\s+/).filter(Boolean).forEach((p) => this._set.add(p)));
  }}
  remove(...names) {{ names.forEach((n) => this._set.delete(n)); }}
  toggle(name, force) {{
    if (force === undefined) {{
      if (this._set.has(name)) {{ this._set.delete(name); return false; }}
      this._set.add(name); return true;
    }}
    if (force) {{ this._set.add(name); return true; }}
    this._set.delete(name); return false;
  }}
  contains(name) {{ return this._set.has(name); }}
}}

class MockNode {{
  constructor(tag, id = "") {{
    this.tagName = tag.toUpperCase();
    this.id = id;
    this.children = [];
    this.attrs = {{}};
    this.style = {{}};
    this.dataset = {{}};
    this.listeners = {{}};
    this.classList = new MockClassList();
    this._className = "";
    this._text = "";
    this.hidden = false;
    this.disabled = false;
    this.value = "";
    this.href = "";
    this.target = "";
    this.rel = "";
    this.tabIndex = 0;
  }}
  set className(val) {{
    this._className = String(val || "");
    this.classList = new MockClassList();
    this.classList.add(this._className);
  }}
  get className() {{ return this._className; }}
  set textContent(val) {{
    this._text = val === null || val === undefined ? "" : String(val);
    this.children = [];
  }}
  get textContent() {{
    if (this.children.length === 0) return this._text;
    return this._text + this.children.map((c) => c.textContent).join(" ");
  }}
  setAttribute(k, v) {{
    this.attrs[k] = String(v);
    if (k === "aria-selected") this.ariaSelected = String(v);
  }}
  getAttribute(k) {{ return this.attrs[k] ?? null; }}
  appendChild(child) {{
    if (child && child._isFragment) {{
      const items = [...child.children];
      child.children = [];
      for (const item of items) this.appendChild(item);
      return child;
    }}
    this.children.push(child);
    return child;
  }}
  append(...nodes) {{ nodes.forEach((n) => this.appendChild(n)); }}
  replaceChildren(...nodes) {{
    this.children = [];
    for (const n of nodes) this.appendChild(n);
  }}
  addEventListener(type, fn) {{
    if (!this.listeners[type]) this.listeners[type] = [];
    this.listeners[type].push(fn);
  }}
  dispatch(type, eventObj = {{}}) {{
    for (const fn of (this.listeners[type] || [])) {{
      fn({{ target: this, preventDefault() {{}}, ...eventObj }});
    }}
  }}
  focus() {{}}
  scrollIntoView() {{}}
}}

function createDom(baseUrl) {{
  const byId = new Map();
  for (const id of STATIC_ELEMENT_IDS) {{
    byId.set(id, new MockNode("div", id));
  }}
  for (const hiddenId of [
    "load-error",
    "docs-empty-state",
    "pagination-bar",
    "rejected-panel",
    "rejected-empty-state",
    "evaluation-panel",
    "evaluation-warning",
    "evaluation-empty-state",
  ]) {{
    byId.get(hiddenId).hidden = true;
  }}
  byId.get("tab-queue").dataset.view = "queue";
  byId.get("tab-all").dataset.view = "all";
  byId.get("tab-rejected").dataset.view = "rejected";
  byId.get("tab-evaluation").dataset.view = "evaluation";
  byId.get("sort-select").value = "priority_asc";

  const sortBtns = ["filename", "state", "duration"].map((col) => {{
    const btn = new MockNode("button");
    btn.dataset.sortCol = col;
    return btn;
  }});
  const tabs = [
    byId.get("tab-queue"),
    byId.get("tab-all"),
    byId.get("tab-rejected"),
    byId.get("tab-evaluation"),
  ];
  const flaggedNav = new MockNode("div");
  const docListeners = {{}};

  function walk(node, predicate, out = []) {{
    if (predicate(node)) out.push(node);
    for (const c of node.children) walk(c, predicate, out);
    return out;
  }}

  globalThis.window = {{ innerWidth: 1280 }};
  Object.defineProperty(globalThis, "navigator", {{
    value: {{ language: "en-US" }},
    configurable: true,
  }});
  globalThis.document = {{
    getElementById: (id) => byId.get(id) || null,
    createElement: (tag) => new MockNode(tag),
    createElementNS: (_ns, tag) => new MockNode(tag),
    createDocumentFragment: () => {{
      const frag = new MockNode("#fragment");
      frag._isFragment = true;
      return frag;
    }},
    querySelector: (sel) => {{
      if (sel === ".gf-flagged-nav") return flaggedNav;
      return null;
    }},
    querySelectorAll: (sel) => {{
      if (sel === ".gf-tab") return tabs;
      if (sel === ".gf-sort-btn") return sortBtns;
      return [];
    }},
    addEventListener: (type, fn) => {{
      if (!docListeners[type]) docListeners[type] = [];
      docListeners[type].push(fn);
    }},
    dispatch: (type, ev) => (docListeners[type] || []).forEach((fn) => fn(ev)),
  }};

  const nativeFetch = globalThis.fetch;
  globalThis.fetch = (input, init) => {{
    const url = typeof input === "string" && input.startsWith("/")
      ? baseUrl.replace(/\\/$/, "") + input
      : input;
    return nativeFetch(url, init);
  }};

  return {{ byId, walk, sortBtns }};
}}

const [mode, baseUrl] = process.argv.slice(2);
const {{ byId, walk, sortBtns }} = createDom(baseUrl);
await import("{app_dest.as_uri()}");
// Allow async microtasks & fetch completion in init()
await new Promise((r) => setTimeout(r, 150));

assert.equal(
  byId.get("load-error").hidden,
  true,
  `load-error should stay hidden: ${{byId.get("load-error").textContent}}`,
);

if (mode === "rich") {{
  assert.match(byId.get("schema-pill").textContent, /1\\.1\\.0/);
  assert.match(byId.get("header-run-meta").textContent, /ui-test-1\\.1\\.0/);
  assert.match(byId.get("artifact-bar").textContent, /Open HTML Report/);
  assert.match(byId.get("artifact-bar").textContent, /Download CSV Queue/);
  assert.match(byId.get("config-kv-container").textContent, /10 chars/);
  assert.match(byId.get("config-kv-container").textContent, /good \\/ fair/);

  // Priority Queue defaults to 3 non-PASS items (excludes good.md)
  const tbody = byId.get("docs-tbody");
  assert.equal(tbody.children.length, 3);
  assert.ok(!tbody.textContent.includes("good.md"));

  // XSS check: script tag text rendered safely as textContent and ZERO <script> nodes exist
  assert.ok(tbody.textContent.includes('<script>alert("xss")</script>.pdf'));
  assert.equal(walk(tbody, (n) => n.tagName === "SCRIPT").length, 0);

  // Unicode & dir="auto" check
  assert.ok(tbody.textContent.includes("日本語_résumé_ملف.pdf"));
  const dirAutoNodes = walk(tbody, (n) => n.getAttribute("dir") === "auto");
  assert.ok(dirAutoNodes.length >= 3);

  // First flagged doc is auto-selected; check unavailable confidence/table messaging
  const detailText = byId.get("detail-content").textContent;
  assert.ok(detailText.includes("Not available"));
  assert.ok(detailText.includes("Not implemented in Docling"));
  assert.equal(walk(byId.get("detail-content"), (n) => n.tagName === "SCRIPT").length, 0);

  // Next Flagged button steps to REVIEW doc (日本語_résumé_ملف.pdf)
  byId.get("next-flagged-btn").dispatch("click");
  assert.ok(byId.get("detail-subtitle").textContent.includes("日本語_résumé_ملف.pdf"));

  // Switch to All Documents -> includes good.md (4 rows)
  byId.get("tab-all").dispatch("click");
  assert.equal(tbody.children.length, 4);
  assert.ok(tbody.textContent.includes("good.md"));

  // Search filter
  const search = byId.get("search-input");
  search.value = "日本語";
  search.dispatch("input");
  assert.equal(tbody.children.length, 1);

  // Reset filters restores all 4 rows
  byId.get("reset-filters-btn").dispatch("click");
  assert.equal(tbody.children.length, 4);

  // State filter REVIEW
  const filterState = byId.get("filter-state");
  filterState.value = "REVIEW";
  filterState.dispatch("change");
  assert.equal(tbody.children.length, 1);

  // Sort button cycles filename
  byId.get("reset-filters-btn").dispatch("click");
  sortBtns[0].dispatch("click");
  assert.equal(byId.get("th-filename").getAttribute("aria-sort"), "ascending");

  // Switch to Rejected Inputs tab
  byId.get("tab-rejected").dispatch("click");
  assert.equal(byId.get("rejected-panel").hidden, false);
  assert.ok(byId.get("rejected-tbody").textContent.includes("skip_me.exe"));

  // Switch to Fidelity & RAG tab and verify evaluation rendering + zero script tags
  byId.get("tab-evaluation").dispatch("click");
  assert.equal(byId.get("evaluation-panel").hidden, false);
  assert.equal(byId.get("evaluation-empty-state").hidden, true);
  assert.ok(byId.get("evaluation-summary-bar").textContent.includes("genflow_docling_tree_fallback"));
  assert.ok(byId.get("evaluation-tbody").textContent.includes("CONVERSION_UNUSABLE"));
  assert.equal(walk(byId.get("evaluation-tbody"), (n) => n.tagName === "SCRIPT").length, 0);
}} else if (mode === "v10") {{
  assert.match(byId.get("schema-pill").textContent, /1\\.0\\.0/);
  assert.ok(byId.get("config-kv-container").textContent.includes("v1.0.0"));
  byId.get("tab-evaluation").dispatch("click");
  assert.equal(byId.get("evaluation-empty-state").hidden, false);
  assert.ok(byId.get("evaluation-empty-state").textContent.includes("--eval"));
}} else if (mode === "empty") {{
  assert.equal(byId.get("docs-tbody").children.length, 0);
  assert.equal(byId.get("docs-empty-state").hidden, false);
}} else if (mode === "bad_eval") {{
  assert.equal(byId.get("load-error").hidden, true);
  byId.get("tab-evaluation").dispatch("click");
  assert.equal(byId.get("evaluation-warning").hidden, false);
  assert.equal(byId.get("evaluation-empty-state").hidden, false);
}}
""",
        encoding="utf-8",
    )

    for mode, audit_file in (
        ("rich", rich_audit),
        ("v10", v10_audit),
        ("empty", empty_audit),
        ("bad_eval", bad_eval_audit),
    ):
        server = DashboardServer(audit_file, host="127.0.0.1", port=0)
        server.start_background()
        try:
            proc = subprocess.run(
                [node, str(runner_js), mode, server.url],
                check=False,
                capture_output=True,
                text=True,
                timeout=15,
            )
            assert proc.returncode == 0, (
                f"Node UI runner failed for mode={mode}:\n"
                f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
            )
        finally:
            server.stop()
