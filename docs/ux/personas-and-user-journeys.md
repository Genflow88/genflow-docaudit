# Personas and User Journeys

**Product:** Genflow DocAudit — powered by Docling  
**Scope:** Stage 3 UX & Interface Specification (Design Only)

---

## 1. Target User Groups

| Persona | Primary Tasks | Key Information Needs | Likely Friction Points |
| :--- | :--- | :--- | :--- |
| **AI Engineer (RAG Pipelines)** | Validate document batches before chunking/embedding; catch empty or low-OCR PDFs before indexing. | `FAIL` and `REVIEW` counts, `text_character_count`, `table_count`, `confidence.mean_grade`, `ReasonCode` explanations. | Silent empty extractions (`SUCCESS` with 0 chars); confusing ungraded DOCX/CSV files (`NOT_ASSESSED`) with `PASS`. |
| **Data Engineer (Batch Ingestion)** | Run repeatable batch audits over heterogeneous local folders; diagnose throughput bottlenecks. | Total processed vs. rejected counts, `source_sha256`, `input_format`, `timings` per stage, deterministic exit codes. | Mixed archives/symlinks crashing entire runs; missing visibility into why specific files were skipped pre-conversion. |
| **CI / Platform Developer** | Automate quality gates in local runners or CI pipelines; fail builds on critical failures. | Machine-readable `BatchAuditReport` JSON on clean stdout/file, unambiguous exit codes, zero network flakiness. | ANSI progress bars polluting JSON stdout; non-deterministic ordering; unintended model downloads in offline CI. |
| **Technical Consultant (Genflow / Client Delivery)** | Assess client corpus readiness during discovery; deliver shareable audit evidence to stakeholders. | Portable offline HTML report, distribution of `PASS`/`REVIEW`/`FAIL`/`NOT_ASSESSED`, clear Docling attribution & limits. | Sharing sensitive host directory paths or confidential document text inside client-facing summaries. |
| **Business & Operations Reviewer** | Triage flagged documents (`REVIEW`/`FAIL`) to decide re-scanning, re-exporting, or manual handling. | Plain-language reason summaries, prioritized review queue, original relative path & format, print/export support. | Cryptic Python tracebacks, raw `NaN` values, or technical jargon (`parse_score` vs. "text layer quality"). |
| **Compliance & QA Investigator** | Verify auditability, determinism, privacy guarantees, and failure root causes across regulated corpora. | `schema_version`, `run_id`, UTC timestamps, `source_sha256`, `EnvironmentMetadata` (`offline_mode: true`), sanitized errors. | Unexplained `PASS` verdicts without policy threshold visibility; inability to verify that body text was not retained. |

---

## 2. End-to-End User Journeys

### A. CLI User Journey (Batch Automation & Triage)

```text
[Install isolated pkg] ─▶ [Run audit on local path] ─▶ [Watch progress / read summary]
         │                                                          │
         ▼                                                          ▼
  Verify offline/env       Locate JSON / HTML outputs ──▶ Inspect FAIL & REVIEW items
```

1. **Install & Verify**: User installs `genflow-docaudit` (or `genflow-docaudit[standard]` for ML PDF scoring) in a Python `>=3.10` virtual environment and runs `--help` or `--version` to confirm Docling distribution and offline readiness.
2. **Run Audit**: User runs an audit targeting local files or directories, optionally passing `--artifacts-path`, `--max-file-size`, `--output-dir`, and `--fail-on`.
3. **Understand Terminal Output**:
   - Interactive TTY shows bounded progress (`[3/12] Processing ...`), followed by a compact 4-state summary table (`FAIL`, `REVIEW`, `NOT_ASSESSED`, `PASS`), pre-conversion rejection count, and explicit exit code explanation.
   - CI / non-TTY mode suppresses spinner noise and emits structured single-line logs to `stderr`, keeping `stdout` clean when `--json` is requested.
4. **Locate Generated Files**: Terminal footer prints sanitized relative paths to the generated `audit-report.json` (and future CSV queue / HTML report) inside the configured output directory.
5. **Handle Flagged/Failed Documents**: User reads the prioritized terminal action list (capped to top items with count of remaining items) and opens either the JSON bundle, CSV queue, or HTML report/dashboard for full triage.

**Friction Points & UX Solutions:**
* *Friction:* Users assume `NOT_ASSESSED` (e.g., on DOCX/CSV) means a quality failure or a verified pass.  
  *Solution:* CLI summary explicitly groups `NOT_ASSESSED` under an informational explanation ("Succeeded with nonempty output; confidence scoring unavailable for this format/pipeline").
* *Friction:* Absolute host paths in errors expose workstation details when pasted into tickets.  
  *Solution:* All terminal summaries and reports render sanitized relative `source_path` and redacted `SanitizedError.message`.

---

### B. Static HTML Report User Journey (Portable Offline Review)

```text
[Open .html locally] ─▶ [Read Batch Summary & Privacy Banner] ─▶ [Triage Review Queue]
                                                                          │
                                                                          ▼
                    [Print / Share safely] ◀── [Expand <details> per-doc diagnostics]
```

1. **Open Generated Report**: Operations reviewer or consultant double-clicks the self-contained `.html` file in any desktop or mobile browser without an internet connection or local server.
2. **Understand Batch-Level Results**: Top header identifies **Genflow DocAudit — powered by Docling**, `run_id`, formatted local timestamp, offline privacy confirmation, and the 4-state quality distribution.
3. **Identify Documents Requiring Attention**: A dedicated **Review & Failure Queue** section surfaces `FAIL`, `REVIEW`, and `rejected_inputs` first, before the full corpus inventory.
4. **Inspect Individual Document Diagnostics**: User expands a document's `<details>` diagnostic block to inspect `ReasonCode` badges, plain-language explanations, structural counts (`text_character_count`, `table_count`, `picture_count`), confidence grades (or explicit "Not Available"), and sanitized errors/warnings.
5. **Print or Share Safely**: User prints to PDF (`Ctrl/Cmd+P`) or emails the file. Print stylesheet hides redundant controls, expands or summarizes key queues cleanly, preserves contrast in grayscale, and confirms no document body text is included.

**Friction Points & UX Solutions:**
* *Friction:* Static HTML cannot run heavy client-side JS frameworks or fetch CDN assets in air-gapped environments.  
  *Solution:* Zero external CDNs; all CSS and minimal semantic HTML (`<details>`/`<summary>`, optional progressive-enhancement client filter if kept inline and non-blocking) work offline.
* *Friction:* Large tables clip horizontally on mobile or print pages.  
  *Solution:* Responsive table-to-card/stacked layout below `768px` and dedicated `@media print` rules.

---

### C. Local Dashboard User Journey (Interactive Triage)

```text
[Launch dashboard on audit JSON] ─▶ [Inspect Batch Overview] ─▶ [Search / Filter / Sort]
                                                                          │
                                                                          ▼
[Close server cleanly (local only)] ◀── [Open/Export HTML Report] ◀── [Inspect Doc Drawer]
```

1. **Launch from Existing Audit Result**: User starts the local dashboard pointing to an existing `BatchAuditReport` JSON file (or directory of runs) on `127.0.0.1` (`localhost`). No separate conversion occurs inside the dashboard.
2. **View Batch Overview**: Overview presents summary KPIs, quality distribution visualization, pre-conversion rejections, and active policy/environment metadata.
3. **Search and Filter Documents**: User filters by `QualityState` (`FAIL`, `REVIEW`, `NOT_ASSESSED`, `PASS`), `input_format`, `ReasonCode`, or warning presence, and searches by `source_name` / `source_path` / `source_sha256`.
4. **Inspect Individual Results**: Selecting a row opens a synchronized detail pane/drawer showing full `DocumentDiagnostics`, `DocumentMetrics`, confidence component breakdown, and stage timings via progressive disclosure.
5. **Review Reasons and Diagnostic Evidence**: User steps through `FAIL` and `REVIEW` items sequentially using keyboard shortcuts or next/previous controls, verifying why each item was flagged.
6. **Export or Navigate to Reports**: User triggers download/view of the complementary static HTML report (rendered from the same `BatchAuditReport`) or CSV review queue.
7. **Close Dashboard & Trust Locality**: A persistent **Local-First Session** badge clarifies that the server binds only to loopback (`127.0.0.1`), makes zero external network calls, and terminates cleanly via `Ctrl+C` or an explicit close action without leaving background cloud state.

**Friction Points & UX Solutions:**
* *Friction:* Users worry that opening a "web dashboard" uploads sensitive client documents to the cloud.  
  *Solution:* Explicit loopback-only (`127.0.0.1`) indicator, "No extracted document text stored" privacy badge, and offline verification metadata displayed in the persistent header.
