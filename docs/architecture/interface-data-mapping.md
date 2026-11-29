# Interface Data Mapping & Schema Contract Review

**Target Contract:** `BatchAuditReport` (`schema_version = "1.0.0"`) defined in [src/genflow_docaudit/models.py](../../src/genflow_docaudit/models.py)  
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

## 2. Identified Schema Gaps in `v1.0.0` (Proposed for Stage 4 Approval)

No fields were silently added to `models.py` during Stage 3. Inspecting `v1.0.0` against the HTML report, dashboard, and CLI UX specifications identified four small, well-justified gaps:

| Gap ID | Missing Data | Affected Components | Why Needed | Minimal Proposed Schema Extension (`v1.1.0` candidate) |
| :--- | :--- | :--- | :--- | :--- |
| **GAP-1** | **Active `PolicyConfig` & `DiscoveryConfig` snapshot** | HTML Metadata, Dashboard Info Drawer, Compliance Review | Operators viewing an audit report later cannot see which thresholds (`min_mean_grade`, `min_low_grade`, `near_empty_text_char_threshold`, `max_file_size_bytes`) produced `REVIEW`/`PASS` verdicts. | Add `policy_config: dict[str, Any]` (or typed snapshot) and `max_file_size_bytes: int` to `EnvironmentMetadata` or `BatchAuditReport`. |
| **GAP-2** | **Per-page confidence breakdown** | HTML Diagnostic Details, Dashboard Inspector | On multi-page PDFs flagged `LOW_CONFIDENCE_LOW_GRADE`, QA/ops users need to know *which page(s)* had `POOR` OCR/layout/parse scores without re-running Docling. | Add optional `page_scores: list[PageConfidenceSummary]` (capped or full per-page `page_no`, `mean_grade`, `low_grade`, `parse_score`, `layout_score`, `ocr_score`) to `ConfidenceSummary`. |
| **GAP-3** | **Generated sibling artifact references (`output_files`)** | CLI Summary, Dashboard Export/Link Bar, HTML Header | Dashboard and CLI summaries need canonical relative references to sibling generated outputs (e.g., `review-queue.csv`, `audit-report.html`). | Add optional `output_files: dict[str, str]` (or `list[str]`) on `BatchAuditReport` populated by CLI/report writers, not by `AuditEngine`. |
| **GAP-4** | **Per-document elapsed wall duration (`duration_seconds`)** | Dashboard Sort & Inspector, HTML Details | When `capture_timings=False` or a document fails before `TimeRecorder` initializes, `metrics.timings` is `{}` and no per-document duration is available. | Add `duration_seconds: float \| None = None` to `DocumentMetrics` (measured via `time.monotonic()` in `engine.py`). |

> **Governance Note:** `BatchAuditReport` (`schema_version = "1.0.0"`) remains sufficient to implement Stage 4 CLI + Static HTML MVP immediately; `GAP-1` through `GAP-4` should be reviewed and approved before bumping to `1.1.0` if desired.

---

## 3. Quality Review Across Perspectives

| Perspective | Evaluation & Unresolved Decisions |
| :--- | :--- |
| **International Product Design** | Design tokens, Unicode `dir="auto"` filenames, system CJK/Arabic/Latin font fallbacks, and `+40%` label expansion rules support global deployments without external font fetches. *Unresolved:* Confirm official Genflow Consulting SVG wordmark/logo asset prior to Stage 4 HTML rendering. |
| **Accessibility (WCAG 2.2 AA)** | Status never relies on color alone; all contrast pairs exceed `7:1` (badges) and `8:1` (body text); native `<details>`, skip links, `aria-sort`, and `aria-live` are specified. *Unresolved:* Automated axe-core / Playwright accessibility testing should be added to Stage 4/5 CI. |
| **Developer Experience (CLI)** | Clean `stdout` (`--stdout-json`) vs `stderr` progress separation, `NO_COLOR`/non-TTY awareness, and deterministic exit codes support both local devs and CI. *Unresolved:* Confirm whether `--fail-on review` should return exit code `1` or dedicated exit code `3`. |
| **Enterprise Usability** | Prioritized Review Queue + explicit separation of `NOT_ASSESSED` vs `PASS` prevents silent ungraded-document overconfidence for ops and compliance teams. |
| **Data Visualization** | Single 100% stacked horizontal proportion bar + tabular numeric legend communicates distribution cleanly without deceptive gauges or chart junk. |
| **Security & Privacy** | Default exclusion of `extracted_text` and host paths, zero-CDN offline HTML, and loopback-only (`127.0.0.1`) dashboard binding preserve strict local-first guarantees. |
| **Maintainability** | Single shared `BatchAuditReport` contract ensures zero duplicated policy logic across CLI, HTML, and dashboard. *Unresolved:* Choose dashboard implementation option (Option A Vanilla/Python vs Option B HTMX vs Option C Pre-built SPA) prior to Stage 5 dashboard work. |
