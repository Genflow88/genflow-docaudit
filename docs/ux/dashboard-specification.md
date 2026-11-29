# Local Web Dashboard Specification

**Module Boundary (Future):** `src/genflow_docaudit/dashboard/`  
**Input Contract:** Existing `BatchAuditReport` JSON (`schema_version = "1.0.0"`)  
**Scope:** UX & architecture specification only — no frontend framework selected and no dashboard implemented in Stage 3.

---

## 1. Architectural Guardrails

1. **Consumer Only**: The dashboard reads an existing `BatchAuditReport` JSON file (or receives one from `AuditEngine`). It must **never** implement its own conversion pipeline, metric extractor, or policy evaluator.
2. **Strictly Optional**: CLI and static HTML exports remain 100% functional without running or installing the dashboard.
3. **Local-Only & Zero-External-State**:
   - Binds strictly to loopback (`127.0.0.1`, ephemeral or configured local port).
   - Zero database, zero user accounts/authentication, zero telemetry, zero external network requests.
   - Displays a persistent **`Local Session (127.0.0.1) · Offline`** privacy badge and clean shutdown instructions (`Ctrl+C` or explicit `"Stop local server"` action if served locally).

---

## 2. Dashboard Layout & Workflow Wireframe

```text
+------------------------------------------------------------------------------+
| [TOP BAR] Genflow DocAudit — powered by Docling                              |
| Bundle: audit-report.json (Run c223490a)   [Export HTML] [Export CSV] [Info] |
| Status: Local Session (127.0.0.1) · Offline · Body Text Excluded             |
+------------------------------------------------------------------------------+
| [BATCH OVERVIEW STRIP]                                                       |
|  [FAIL: 1]   [REVIEW: 2]   [NOT ASSESSED: 4]   [PASS: 3]   [REJECTED: 1]     |
|  [================= Distribution Bar =================]  Run: 4.2s | 2.154.0 |
+------------------------------------------------------------------------------+
| [FILTER & SEARCH BAR]                                                        |
|  Search: [path, name, or sha256...]  State: [All v]  Format: [All v]         |
|  Reason: [All v]  [ ] Warnings only   [Reset filters]   "Showing 10 of 10"   |
+------------------------------------------------------------------------------+
| [DOCUMENT TABLE (Master)]              | [DOCUMENT INSPECTOR (Detail Drawer)]|
|  > corrupt.pdf  | PDF  | FAIL          |  corrupt.pdf           [Prev][Next] |
|    empty.csv    | CSV  | REVIEW        |  State: [X] FAIL                    |
|    scan_low.pdf | PDF  | REVIEW        |  Reasons:                           |
|    contract.pdf | PDF  | PASS          |   - CONVERSION_FAILURE              |
|    notes.docx   | DOCX | NOT ASSESSED  |  Errors (1):                        |
|                                        |   - [backend_failure] ...           |
|                                        |  Metrics | Confidence | Timings     |
+----------------------------------------+-------------------------------------+
```

---

## 3. Core Capabilities

1. **Load Audit Result**: Open via CLI launch command pointing to a JSON report file (or browse/select another local `BatchAuditReport` JSON file). Validates `schema_version` cleanly and displays `role="alert"` on malformed/incompatible JSON.
2. **Batch Overview & Environment Panel**: Identical 4-state summary strip, distribution bar, pre-conversion rejection count, and expandable Environment & Privacy drawer (`EnvironmentMetadata`).
3. **Search, Faceted Filtering & Sorting**:
   - Instant client-side or local-loopback filtering by `quality_state`, `input_format`, `ReasonCode`, `warning_count > 0`, and substring search on `source_path`, `source_name`, or `source_sha256`.
   - Sortable columns (`quality_state` severity order, `source_path`, `input_format`, `text_character_count`, `table_count`, `confidence.mean_score`) with accessible `aria-sort`.
4. **Master-Detail Review Workflow**:
   - Selecting any document row opens the synchronized Document Inspector pane (`>= 1024px` split view; `< 1024px` accessible slide-over dialog with focus trap and `Escape` close).
   - **Triage Stepping**: `"Previous Flagged"` / `"Next Flagged"` buttons step sequentially through `FAIL` and `REVIEW` documents without losing filter state.
   - **No Policy Recomputation**: Every state, `review_required` flag, and `ReasonCode` comes verbatim from `BatchAuditReport`.
5. **Report Export & Navigation**:
   - Buttons to generate/open the complementary **Static HTML Report** (for offline sharing/printing) or download the **CSV Review Queue** from the active `BatchAuditReport`.
6. **Rejected Inputs Tab / View**: Dedicated accessible tab or section listing `rejected_inputs[]` so pre-conversion blocks (`FILE_SIZE_LIMIT_EXCEEDED`, `ZIP_ARCHIVE_REJECTED`, `SYMLINK_ESCAPE_REJECTED`, `REMOTE_SOURCE_REJECTED`) are inspectable alongside processed documents.

---

## 4. Frontend Implementation Options & Trade-Offs (Deferred Decision)

No frontend framework is selected in Stage 3. Future Stage 4+ evaluation should compare these three local-first options:

| Option | Architecture | Pros | Cons / Trade-Offs |
| :--- | :--- | :--- | :--- |
| **A. Python Server + Minimal Vanilla JS/ES Modules** | Python stdlib/Starlette/FastAPI local server serving static HTML + clean modular vanilla JS (or Web Components) consuming `/api/report` JSON. | Zero Node.js build step; zero npm supply-chain footprint; tiny package size; shares Jinja/Python helpers with HTML report. | Manual DOM state management if interactive complexity grows significantly. |
| **B. Server-Rendered Templates + Local HTMX** | Python renders HTML partials directly from `BatchAuditReport`; local vendored HTMX (~14 KB, no CDN) handles filter/sort/drawer requests. | Very simple Python-first codebase; near-zero custom JS; strong progressive enhancement. | Requires server round-trips for filtering; harder to make purely client-side without server. |
| **C. Pre-Built Bundled SPA (e.g., Vite + TypeScript/Svelte/Preact)** | Pre-compiled static JS/CSS bundle shipped inside Python wheel (`genflow_docaudit/dashboard/static/`) reading JSON via local endpoint. | Rich typed UI components, fast client-side filtering/sorting, crisp state management. | Adds Node build pipeline to repo; larger maintenance surface; must enforce strict zero-CDN offline bundling. |
