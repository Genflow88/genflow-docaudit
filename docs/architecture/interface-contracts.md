# Interface Contracts

All three Genflow DocAudit product interfaces consume one shared audit engine (`AuditEngine`) and one shared schema (`BatchAuditReport`, `schema_version = "1.0.0"`). No interface may reimplement conversion, metric extraction, or policy classification.

```text
  discover_inputs() ─▶ AuditEngine.audit_paths() ─▶ BatchAuditReport (v1.0.0)
                             │
                             ├──▶ CLI (Stage 3): exit codes, JSON/CSV emission, terminal summary
                             ├──▶ Static HTML Report (Stage 3+): self-contained single-file export
                             └──▶ Local Web Dashboard (Stage 4+): interactive triage & review
```

## 1. Shared Data Contract

Every interface consumes `BatchAuditReport` (or its strict JSON representation via `BatchAuditReport.to_strict_json()`):

- **Run Metadata**: `schema_version`, `product`, `attribution`, `run_id`, `started_at`, `completed_at`, `environment`.
- **Summary Counts**: `summary` (`input_count`, `discovered_count`, `rejected_count`, `processed_count`, `pass_count`, `review_count`, `not_assessed_count`, `fail_count`).
- **Pre-Conversion Rejections**: `rejected_inputs` (`source_path`, `source_name`, `reason_code`, `reason`).
- **Per-Document Records**: `documents[]` (`diagnostics`, `metrics`, `policy`, `docling_version`).
  - `extracted_text` is `None` by default; interfaces must never assume document text is present.
  - Missing numeric metrics (such as `page_count` on declarative formats or `table_score` in confidence) are `None` (`null` in JSON) and must be rendered explicitly as unavailable rather than `0`.

## 2. Interface Responsibilities

### A. CLI (`genflow_docaudit.cli` — Planned Stage 3)
- Parses user arguments into `AuditConfig` (size limits, timeout, pipeline mode, policy thresholds, output directory).
- Invokes `AuditEngine.audit_paths(...)`.
- Writes strict JSON (`BatchAuditReport.to_strict_json()`) and review-queue CSV derived strictly from `BatchAuditReport.documents` and `BatchAuditReport.rejected_inputs`.
- Maps `summary` states to deterministic process exit codes (e.g., fail-on policy).

### B. Static HTML Report (`genflow_docaudit.reports.html` — Planned Stage 3+)
- Pure rendering function taking `BatchAuditReport` -> static, portable, offline HTML file.
- Zero runtime network dependencies (no external CDN scripts, fonts, or telemetry).
- Independently usable without running a web server or dashboard.

### C. Local Web Dashboard (`genflow_docaudit.dashboard` — Planned Stage 4+)
- Reads generated `BatchAuditReport` JSON artifacts (or invokes `AuditEngine` via the same shared Python service call).
- Must never duplicate `policy.py` or `metrics.py` logic in frontend code; sorting, filtering, and reason explanations must reflect the authoritative `PolicyResult` and `ReasonCode` fields produced by the core engine.
- Remains strictly optional: CLI and static HTML outputs must stay 100% functional without installing or starting the dashboard.
