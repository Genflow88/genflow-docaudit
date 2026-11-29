# Interface Data Mapping & Schema Contract Review

**Target Contract:** `BatchAuditReport` (`schema_version = "1.1.0"`, backward-compatible with `"1.0.0"`) defined in [src/genflow_docaudit/models.py](../../src/genflow_docaudit/models.py)  
**Rule:** All CLI, Static HTML Report, and Local Dashboard views must bind directly to `BatchAuditReport` and never recompute `QualityState` (`PASS`, `REVIEW`, `FAIL`, `NOT_ASSESSED`) or structural metrics independently.

---

## 1. Component-to-Schema Mapping (`v1.0.0`)

| UI / CLI Component | Interfaces | Exact `BatchAuditReport` Source Fields | Mapping Notes / Unavailable Handling |
| :--- | :--- | :--- | :--- |
| **Brand Header & Run Identity** | All 3 | `attribution`, `product`, `schema_version`, `run_id`, `started_at`, `completed_at` | Duration computed in presentation layer as `completed_at - started_at`. |
| **Environment & Offline Badge** | All 3 | `environment.offline_mode`, `environment.docling_version`, `environment.docling_distribution`, `environment.docling_core_version`, `environment.pdf_pipeline`, `environment.pdf_backend`, `environment.python_version`, `environment.platform` | When `offline_mode == true`, display `Local · Offline`. |
| **Privacy Notice Banner** | All 3 | `environment.offline_mode`, `documents[].extracted_text`, `documents[].diagnostics.source_path` | Confirm body text excluded if all `extracted_text is None`; warn explicitly if any `extracted_text is not None`. |
| **Batch Summary KPI Strip** | All 3 | `summary.fail_count`, `summary.review_count`, `summary.not_assessed_count`, `summary.pass_count`, `summary.input_count`, `summary.discovered_count`, `summary.rejected_count`, `summary.processed_count` | Always render in strict severity order: `FAIL`, `REVIEW`, `NOT_ASSESSED`, `PASS`. |
| **Quality Distribution Bar** | HTML, Dashboard | `summary.{fail,review,not_assessed,pass}_count` divided by `summary.processed_count` | If `processed_count == 0`, render empty-state notice pointing to `rejected_inputs[]`. |
| **Rejected Inputs Table** | All 3 | `rejected_inputs[].{source_path, source_name, reason_code, reason}` | Shown whenever `summary.rejected_count > 0`. |
| **Review Queue** | All 3 | Filter `documents[]` where `policy.quality_state in {"FAIL", "REVIEW"}` | Sort `FAIL` before `REVIEW`, then by `diagnostics.source_path`; never recompute state in UI. |
| **Document Results Row** | All 3 | `diagnostics.{source_path, source_name, input_format, conversion_status}`, `policy.{quality_state, review_required, reasons}`, `metrics.{page_count, page_count_semantics, text_character_count, table_count, picture_count}`, `metrics.confidence.{available, mean_grade, low_grade}` | Render `"Unrecognized"` if `input_format is None`; `"Unpaginated"` if `page_count_semantics == "declarative_unpaginated"`; `"Unavailable"` if `page_count_semantics == "unavailable"`; `"Not Available"` if `confidence.available == False`. |
| **Document Diagnostic Panel / Drawer** | HTML (`<details>`), Dashboard, CLI (`-v`) | `policy.reasons[].{code, severity, message}`, `diagnostics.{source_sha256, source_size_bytes, error_count, errors[], warning_count, warnings[], warning_attribution_note}`, `metrics.{text_item_count, item_count, input_page_count, converted_page_count, has_nonempty_output}`, `metrics.confidence.{parse_score, layout_score, table_score, ocr_score, mean_score, low_score, pages_assessed, total_confidence_pages}`, `metrics.{timings_available, timings}` | `table_score == None` must display `"Not implemented in Docling"` rather than `0.0`. If `timings_available == False`, display `"Timings not captured"`. |
| **Dashboard Search & Facets** | Dashboard | Search: `diagnostics.{source_path, source_name, source_sha256}`; Facets: `policy.quality_state`, `diagnostics.input_format`, `policy.reasons[].code`, `diagnostics.warning_count > 0`, `metrics.confidence.available` | Pure filtering over existing JSON records; no engine re-execution. |

---

## 2. Stage 4 Schema (`v1.1.0`) Implementation & Remaining Deferred Gaps

In Stage 4, **GAP-1** (`config_snapshot`) and **GAP-4** (`duration_seconds`) were implemented as additive nullable fields on `BatchAuditReport` (`schema_version = "1.1.0"`), while preserving full read compatibility for `"1.0.0"` reports via `load_audit_report()`.

| Gap ID | Status | Details |
| :--- | :--- | :--- |
| **GAP-1** | **Implemented (`v1.1.0`)** | `BatchAuditReport.config_snapshot: ConfigSnapshot \| None` captures non-secret, path-safe discovery/engine/policy settings (`artifacts_path_configured` boolean only; no host paths or secrets). |
| **GAP-2** | **Deferred** | Per-page confidence breakdown (`ConfidenceReport.pages` detail) remains deferred; only aggregate scores and `pages_assessed` are included. |
| **GAP-3** | **Deferred** | Generated output file references (`audit.json`, `report.html`, `review-queue.csv`) stay in CLI output rather than inside `BatchAuditReport`. |
| **GAP-4** | **Implemented (`v1.1.0`)** | `DocumentMetrics.duration_seconds: float \| None` measures per-document monotonic wall duration around conversion/evaluation, distinct from Docling `timings`. |

---

## 3. Quality Review Across Perspectives

| Perspective | Evaluation & Unresolved Decisions |
| :--- | :--- |
| **International Product Design** | Design tokens, Unicode `dir="auto"` filenames, system CJK/Arabic/Latin font fallbacks, and `+40%` label expansion rules support global deployments without external font fetches. *Stage 5 update:* Official Genflow mark (`assets/brand/genflow-mark.png`) integrated with blue-violet brand tokens in the local dashboard. |
| **Accessibility (WCAG 2.2 AA)** | Status never relies on color alone; all contrast pairs exceed `7:1` (badges) and `8:1` (body text); native `<details>`, skip links, `aria-sort`, and `aria-live` are implemented across static HTML and dashboard, with automated structural + live Node ES-module DOM verification in `tests/test_dashboard_ui.py`. |
| **Developer Experience (CLI)** | Clean `stdout` (`--stdout-json`) vs `stderr` progress separation, `NO_COLOR`/non-TTY awareness, `--fail-on-review` (`EXIT_QUALITY_GATE = 1`), and `genflow-docaudit dashboard` loopback server lifecycle. |
| **Enterprise Usability** | Prioritized Review Queue + explicit separation of `NOT_ASSESSED` vs `PASS` prevents silent ungraded-document overconfidence for ops and compliance teams. |
| **Data Visualization** | Single 100% stacked horizontal proportion bar + tabular numeric legend communicates distribution cleanly without deceptive gauges or chart junk. |
| **Security & Privacy** | Default exclusion and server-side stripping of `extracted_text`, host path sanitization, zero-CDN offline HTML, read-only `GET`/`HEAD` HTTP methods, strict CSP, and loopback-only (`127.0.0.1` / `::1`) dashboard binding preserve strict local-first guarantees. |
| **Maintainability** | Single shared `BatchAuditReport` contract ensures zero duplicated policy logic across CLI, HTML, and dashboard. *Stage 5 decision:* Option A (Python stdlib `ThreadingHTTPServer` + vanilla JS ES modules) implemented with zero extra runtime or build dependencies. |
