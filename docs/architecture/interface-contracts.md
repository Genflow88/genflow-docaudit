# Interface Contracts

All three Genflow DocAudit product interfaces consume one shared audit engine (`AuditEngine`) and one shared schema (`BatchAuditReport`, `schema_version = "1.1.0"`, backward-compatible with `"1.0.0"`). No interface may reimplement conversion, metric extraction, or policy classification.

```text
  discover_inputs() ─▶ AuditEngine.audit_paths() ─▶ BatchAuditReport (v1.1.0)
                             │
                             ├──▶ CLI (Stage 4): audit & report commands, exit codes 0/1/2/3
                             ├──▶ Static HTML Report & CSV Queue (Stage 4): self-contained offline outputs
                             └──▶ Local Web Dashboard (Stage 5): interactive triage & review
```

## 1. Shared Data Contract

Every interface consumes `BatchAuditReport` (loaded via `load_audit_report()` supporting `"1.0.0"` and `"1.1.0"`, or serialized via `BatchAuditReport.to_strict_json()`):

- **Run Metadata**: `schema_version`, `product`, `attribution`, `run_id`, `started_at`, `completed_at`, `environment`, `config_snapshot` (nullable in `1.0.0`).
- **Summary Counts**: `summary` (`input_count`, `discovered_count`, `rejected_count`, `processed_count`, `pass_count`, `review_count`, `not_assessed_count`, `fail_count`).
- **Pre-Conversion Rejections**: `rejected_inputs` (`source_path`, `source_name`, `reason_code`, `reason`).
- **Per-Document Records**: `documents[]` (`diagnostics`, `metrics` including nullable `duration_seconds`, `policy`, `docling_version`).
  - `extracted_text` is `None` by default; interfaces must never assume document text is present.
  - Missing numeric metrics (such as `page_count` on declarative formats or `table_score` in confidence) are `None` (`null` in JSON) and must be rendered explicitly as unavailable rather than `0`.

## 2. Interface Responsibilities

### A. CLI (`genflow_docaudit.cli` — Stage 4 `audit`/`report` + Stage 5 `dashboard`)
- Uses stdlib `argparse` (`genflow-docaudit audit`, `genflow-docaudit report`, and `genflow-docaudit dashboard`).
- Writes strict JSON (`audit.json`), static HTML (`report.html`), and formula-safe CSV review queue (`review-queue.csv`), and launches the loopback-only web dashboard (`--host`, `--port`, `--open`).
- Enforces safe overwrite confirmation/flags and exact exit codes (`0`, `1`, `2`, `3`).

### B. Static HTML Report & CSV Queue (`genflow_docaudit.reports` — Implemented Stage 4)
- Pure rendering functions taking `BatchAuditReport` -> self-contained offline HTML file (`render_html_report`) and formula-safe UTF-8 CSV (`render_review_queue_csv`).
- Zero runtime network dependencies, zero conversion re-execution, zero policy recomputation.

### C. Local Web Dashboard (`genflow_docaudit.dashboard` — Implemented Stage 5)
- Uses Python stdlib `ThreadingHTTPServer` bound strictly to loopback (`127.0.0.1` / `::1`) serving vanilla JS ES modules (`app.js`, `i18n.js`).
- Loads and validates an existing `BatchAuditReport` JSON (`v1.0.0` or `v1.1.0`) via `load_audit_report()`, strips `extracted_text` before serving `/api/report`, and discovers optional sibling `report.html` / `review-queue.csv` via `/api/artifacts`.
- Never duplicates `policy.py` or `metrics.py` logic in frontend code; sorting, filtering, and reason explanations reflect the authoritative `PolicyResult` and `ReasonCode` fields produced by the core engine.
- Remains strictly optional: CLI and static HTML/CSV outputs stay 100% functional without starting the dashboard.
