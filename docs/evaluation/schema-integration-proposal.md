# Schema Strategy & Report/Dashboard Integration Proposal

**Product:** Genflow DocAudit — powered by Docling  
**Baseline Contract:** `BatchAuditReport` (`AUDIT_SCHEMA_VERSION = "1.1.0"`, backward-compatible with `"1.0.0"`) in [src/genflow_docaudit/models.py](file:///Users/abhishekchoudhary/projects/genflow-docaudit/src/genflow_docaudit/models.py).

---

## 1. Schema Options Analysis

Two schema strategies exist for adding Document Fidelity & RAG-Readiness outputs in Stage 7+:

### Option 1: Separate Versioned `EvaluationReport` (`evaluation.json`, `schema_version = "1.0.0"`) Linked to `BatchAuditReport`
- **Design:** Keep `audit.json` (`BatchAuditReport` `v1.1.0`) 100% unchanged. When evaluation is enabled, write a sibling `evaluation.json` containing:
  - `schema_version: "1.0.0"`
  - `audit_run_id: str` (links directly to `BatchAuditReport.run_id`)
  - `audit_schema_version: str`
  - `evaluation_mode: Literal["reference_based", "reference_free", "mixed"]`
  - `config_snapshot: EvaluationConfigSnapshot`
  - `summary: EvaluationBatchSummary` (aggregate Mode 1 & Mode 2 averages, availability counts, aggregate throughput `pages_per_sec`, per-format breakdown)
  - `documents: list[DocumentEvaluation]` keyed by `(source_path, source_sha256)`, each holding explicit `MetricResult` records (`metric_name`, `value`, `evaluation_method`, `evidence_source`, `availability`, `limitations`, `reason_codes`).

### Option 2: Additive Extension of `BatchAuditReport` (`v1.2.0`)
- **Design:** Bump `AUDIT_SCHEMA_VERSION` to `"1.2.0"`, adding `evaluation: BatchEvaluationSummary | None = None` and per-document `evaluation: DocumentEvaluation | None = None` directly inside `audit.json`.

### Comparative Evaluation

| Criterion | Option 1: Separate `EvaluationReport` (`evaluation.json`) | Option 2: Additive `BatchAuditReport` (`v1.2.0`) |
| :--- | :--- | :--- |
| **Impact on Stage 2–5 (`v1.0.0`/`v1.1.0`)** | Zero change to `BatchAuditReport` schema, loader, HTML, CSV, or dashboard (`v1.0.0`/`v1.1.0` unaffected) | Requires schema version bump (`1.2.0`) and updating `SUPPORTED_SCHEMA_VERSIONS` across `models.py`, `loader.py`, HTML, dashboard |
| **File Size & Memory (`DEFAULT_MAX_REPORT_BYTES`)** | Operational `audit.json` stays compact for fast CI triage; evaluation artifacts can scale cleanly without bloating triage queues | `audit.json` grows noticeably if per-document table/chunk metrics are embedded directly |
| **Separation of Concerns** | Enforces strict boundary between **Operational Quality Gate** (`PASS`/`REVIEW`/`FAIL`/`NOT_ASSESSED`) and **Fidelity/RAG Evaluation** | Risk of users conflating operational `PASS` with reference-based accuracy in one monolithic object |
| **Artifact Portability** | Requires shipping/discovering `evaluation.json` alongside `audit.json` (same pattern as sibling `report.html` and `review-queue.csv` in Stage 5!) | Single JSON file to pass around |

### Recommendation: **Option 1 (`EvaluationReport` as Sibling Artifact `evaluation.json`)**
Using the exact sibling-artifact pattern already validated in Stage 5 (`DashboardServer` discovers `report.html` and `review-queue.csv` adjacent to `audit.json` cleanly via `/api/artifacts`):
1. Normal `genflow-docaudit audit` runs produce **zero schema changes** (`BatchAuditReport` `v1.1.0` stays completely stable for CI consumers).
2. `EvaluationReport` carries its own clean schema versioning (`1.0.0`), links unambiguously by `audit_run_id` and `source_sha256`, and can be generated either during an `audit --evaluate` pass (reusing in-memory `DoclingDocument` once!) or on persisted `DoclingDocument` JSON exports.
3. Wait-for-approval note: A tiny optional additive metadata pointer (e.g., in `EvaluationReport` pointing to `audit_run_id` without modifying `audit.json` at all) preserves **100% compatibility** with existing `v1.0.0` and `v1.1.0` tooling.

---

## 2. Proposed Interface Rendering (`reports/` & `dashboard/` in Future Stage)

Without modifying Stage 4 HTML or Stage 5 dashboard code now, here is how future Stage 7+ interfaces consume `EvaluationReport` cleanly without overcrowding:

### Static HTML Report (`report.html`)
- **Non-evaluated runs:** Unchanged (zero visual noise when `evaluation.json` is absent).
- **Evaluated runs:** Adds an optional collapsible **Document Fidelity & RAG Readiness Summary** section below Batch Overview (Mode badge, aggregate throughput `pages/sec`, per-format breakdown, Mode 1 measured metrics vs Mode 2 heuristic warnings) and a compact subsection inside each document's existing `<details>` drawer showing only available dimensions with explicit `"Not assessed (no ground truth)"` badges.

### Local Web Dashboard (`genflow_docaudit.dashboard`)
- Extend Stage 5's existing `/api/artifacts` endpoint to detect sibling `evaluation.json` (with the same same-directory, non-escaping symlink guard used for `report.html` / `review-queue.csv`) and expose read-only `/api/evaluation` with `Cache-Control: no-store`.
- Add a clean fourth workspace view tab **`Fidelity & RAG`** (visible only when `evaluation_available: true`, or showing a crisp empty/enablement hint) plus a **Fidelity & RAG Evidence** block inside Tier 3's `#detail-content` pane.
- **Strict Frontend Rule:** Render verbatim fields from `/api/evaluation` via `.textContent` and `i18n.js`; **never** compute `nid`, `TEDS`, chunk ratios, or thresholds in JavaScript.
