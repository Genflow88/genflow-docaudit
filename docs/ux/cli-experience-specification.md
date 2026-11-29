# CLI Experience Specification

**Module Boundary (Future):** `src/genflow_docaudit/cli/`  
**Scope:** Terminal UX & contract specification only — CLI commands not implemented in Stage 3.

---

## 1. Command Naming Principles

* **Executable Name**: `genflow-docaudit` (matching package name).
* **Subcommand Structure** (explicit verb-first subcommands):
  - `genflow-docaudit audit <PATHS...>` — Run local discovery, Docling conversion, metrics extraction, and policy evaluation on local files/directories.
  - `genflow-docaudit report <AUDIT_JSON>` — Render static HTML report and/or CSV review queue from an existing `BatchAuditReport` JSON bundle without re-running Docling.
  - `genflow-docaudit dashboard <AUDIT_JSON>` — Launch the optional local loopback (`127.0.0.1`) dashboard for an existing `BatchAuditReport` JSON bundle.
* **Global Flags**: `--version` (prints Genflow DocAudit + Docling distribution/version + Python version), `-h` / `--help`.

---

## 2. Help Output Structure

Help output must be concise, grouped logically, and free of visual noise:
1. Header: `Genflow DocAudit — powered by Docling` + 1-sentence local-first purpose.
2. Usage synopsis + positional `<PATHS...>` argument description.
3. Grouped option panels:
   - **Input & Safety Limits**: `--recursive / --no-recursive`, `--max-file-size`, `--max-pages`, `--timeout`, `--format`
   - **Docling Engine Options**: `--pdf-pipeline [standard|native]`, `--pdf-backend [auto|docling_parse|pypdfium2]`, `--artifacts-path`, `--ocr / --no-ocr`
   - **Policy Thresholds**: `--min-mean-grade`, `--min-low-grade`, `--near-empty-chars`, `--fail-on [never|fail|review]`
   - **Output & Reporting**: `--output-dir`, `--json-out`, `--html-out`, `--csv-out`, `--stdout-json`
   - **Verbosity & CI**: `--quiet / -q`, `--verbose / -v`, `--no-color`

---

## 3. Terminal Output, Progress & Stream Separation

### Stream Separation (Mandatory for CI & Automation)
* **`stdout`**: Reserved exclusively for primary requested machine output (e.g., when `--stdout-json` is passed, `stdout` contains **only** `BatchAuditReport.to_strict_json()` with zero banners or ANSI codes). In normal interactive runs without `--stdout-json`, `stdout` renders the structured summary table and generated file paths.
* **`stderr`**: All progress indicators, live status updates, warnings, and diagnostic logs go to `stderr`.

### Progress Indicators
* **Interactive TTY (`stderr.isatty()` and not `--quiet`)**: Bounded progress counter showing current document index and sanitized filename (e.g., `[3/12] Auditing reports/q3.pdf ...`) without spamming raw Docling internals.
* **Non-TTY / CI (`not stderr.isatty()` or `CI=true`)**: Automatically disables interactive spinners/ANSI cursor rewrites and emits clean single-line status events to `stderr`.

### Default Human Summary Output
```text
Genflow DocAudit — powered by Docling (v0.1.0 | Docling 2.154.0 via docling-slim)
Mode: Local-only · Offline · Body text excluded

Batch Summary (run_id: c223490a)
  Inputs discovered : 10  (Rejected pre-conversion: 1)
  FAIL              :  1  (Conversion failed or skipped)
  REVIEW            :  2  (Requires attention: partial, empty, low confidence, warnings)
  NOT_ASSESSED      :  4  (Succeeded; confidence unavailable for format/pipeline)
  PASS              :  3  (No configured heuristic triggered)

Action Queue (top items):
  [FAIL]   corrupt.pdf   CONVERSION_FAILURE — Backend could not load PDF
  [REVIEW] empty.csv     EMPTY_OUTPUT — Successful conversion produced empty output
  [REVIEW] scan_low.pdf  LOW_CONFIDENCE_MEAN — mean_grade 'poor' < 'fair'

Outputs written:
  JSON bundle : ./docaudit-out/audit-report.json
  CSV queue   : ./docaudit-out/review-queue.csv
  HTML report : ./docaudit-out/audit-report.html
```

---

## 4. Quiet, Verbose & Error Handling Modes

* **`--quiet` / `-q`**: Suppresses progress and summary banner; writes requested files silently and emits only fatal usage/IO errors to `stderr`.
* **`--verbose` / `-v`**: Surfaces per-document sanitized `ReasonCode` details, `SanitizedError` categories, captured warnings, and stage timing totals.
* **`--no-color` / `NO_COLOR` env var**: Disables all ANSI color codes cleanly while preserving text labels (`[FAIL]`, `[REVIEW]`, `[NOT_ASSESSED]`, `[PASS]`).
* **Error Messages**: Never print raw Python tracebacks in normal CLI usage; present sanitized path + safe cause + actionable remediation (e.g., pointing to `--artifacts-path` or `--pdf-pipeline native` if `StandardPdfPipeline` ML dependencies are missing).

---

## 5. Exit-Code Semantics

Deterministic exit codes aligned with CI automation:

| Exit Code | Meaning | Trigger Condition (Default `--fail-on fail`) |
| :--- | :--- | :--- |
| **`0`** | Clean / Acceptable | No `FAIL` documents (or `--fail-on never` and audit completed). |
| **`1`** | Audit Failure Gate Triggered | `summary.fail_count > 0` (or `rejected_count > 0` when strict discovery gating enabled); with `--fail-on review`, also exits `1` when `summary.review_count > 0`. |
| **`2`** | Usage, Configuration, or Fatal I/O Error | Invalid CLI arguments, unreadable output directory, or missing input paths where no valid audit could run. |
| **`3`** | Review Gate Triggered (Optional Distinction) | Reserved option if CI pipelines wish to distinguish `--fail-on review` warning exit (`3`) from hard `FAIL` (`1`) — exact choice between `1` vs `3` documented in Stage 4 CLI implementation. |
