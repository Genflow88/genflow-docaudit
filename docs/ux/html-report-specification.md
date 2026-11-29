# Static HTML Audit Report Specification

**Module Boundary (Future):** `src/genflow_docaudit/reports/html/`  
**Input Contract:** `BatchAuditReport` (`schema_version = "1.0.0"`)  
**Scope:** Specification only — renderer not implemented in Stage 3.

---

## 1. Non-Negotiable Technical Constraints

1. **Self-Contained Single File**: One `.html` file containing all inline `<style>` CSS, inline SVG status icons, and embedded report data.
2. **Offline & Zero-CDN**: Zero `<link>` or `<script>` tags referencing external URLs, Google Fonts, CDNs, or analytics.
3. **Zero Mandatory JavaScript**: All sections, tables, and `<details>` per-document diagnostic panels must be 100% readable, expandable, and printable with JavaScript disabled. (Any optional inline enhancement—such as a local filter pill—must progressively enhance without hiding content if JS is disabled.)
4. **Privacy by Default**: Never embed `extracted_text` or raw absolute host paths. If a custom run opted into `include_extracted_text=True` or `include_absolute_paths=True`, display a prominent warning banner in the report header.
5. **Print & Mobile Ready**: Dedicated `@media print` stylesheet (clean grayscale contrast, A4/Letter neutral margins, page-break-inside avoidance on summary cards/rows) and responsive mobile card layout below `768px`.

---

## 2. Structural Wireframe

```text
+-----------------------------------------------------------------------------+
| [HEADER] Genflow DocAudit — powered by Docling                              |
| Run ID: c223490a...  | Generated: 2026-11-29 04:59 UTC | [Local · Offline]  |
+-----------------------------------------------------------------------------+
| [PRIVACY NOTICE] Local processing only. Document body text & host paths     |
| excluded by default.                                                        |
+-----------------------------------------------------------------------------+
| [BATCH SUMMARY & QUALITY DISTRIBUTION]                                      |
|  +-----------+  +-----------+  +---------------+  +-----------+             |
|  | [X] FAIL  |  | [!] REVIEW|  | [-] NOT       |  | [v] PASS  |             |
|  |     1     |  |     2     |  |     ASSESSED  |  |     3     |             |
|  +-----------+  +-----------+  |       4       |  +-----------+             |
|                                +---------------+                            |
|  [================== Stacked Distribution Bar (100%) ===================]   |
|  Inputs: 11 | Processed: 10 | Rejected pre-conversion: 1 | Duration: 4.2s   |
+-----------------------------------------------------------------------------+
| [REVIEW & FAILURE QUEUE] (FAIL + REVIEW first; Rejected Inputs table below) |
|  - corrupt.pdf    | PDF  | [X] FAIL   | CONVERSION_FAILURE: Backend parse.. |
|  - empty.csv      | CSV  | [!] REVIEW | EMPTY_OUTPUT: Empty extracted...    |
|  - scan_low.pdf   | PDF  | [!] REVIEW | LOW_CONFIDENCE_MEAN: 'poor'         |
+-----------------------------------------------------------------------------+
| [REJECTED INPUTS (PRE-CONVERSION)] (shown when rejected_count > 0)          |
|  - bundle.zip     | ZIP_ARCHIVE_REJECTED | Generic ZIP rejected in MVP      |
+-----------------------------------------------------------------------------+
| [ALL PROCESSED DOCUMENTS (10)]                                              |
|  Doc | Format | State | Reasons | Pages | Chars | Tables | Confidence       |
|  + expandable <details> diagnostic panel per row                            |
+-----------------------------------------------------------------------------+
| [PROCESSING METADATA, LIMITATIONS & FOOTER]                                 |
|  Docling: 2.154.0 (docling-slim) | Pipeline: native | Backend: pypdfium2    |
|  Disclaimers: PASS != fidelity guarantee; NOT_ASSESSED != PASS;             |
|  table_score unimplemented in Docling 2.154.0.                              |
|  Genflow Consulting · Genflow DocAudit — powered by Docling                 |
+-----------------------------------------------------------------------------+
```

---

## 3. Section-by-Section Specification

1. **Report Header**: Typographic wordmark, `attribution`, `run_id`, formatted `started_at` / `completed_at`, `schema_version`, and `Local · Offline` badge.
2. **Privacy & Scope Callout**: Confirms local execution and confirms whether `extracted_text` / absolute paths are excluded.
3. **Batch Summary & Quality Distribution**: 4-tile summary strip (`FAIL`, `REVIEW`, `NOT_ASSESSED`, `PASS`), secondary counts (`input_count`, `discovered_count`, `rejected_count`, `processed_count`), and accessible 100% stacked bar + legend.
4. **Review Queue**: Filtered high-priority table of `FAIL` and `REVIEW` documents ordered `FAIL` -> `REVIEW` -> `source_path`. Includes explicit empty-state confirmation if `fail_count == 0 and review_count == 0`.
5. **Rejected Inputs Section**: Conditional table rendered when `rejected_inputs` is non-empty, explaining pre-conversion rejections (`ARCHIVE_REJECTED`, `FILE_SIZE_LIMIT_EXCEEDED`, `SYMLINK_ESCAPE_REJECTED`, `REMOTE_SOURCE_REJECTED`, etc.).
6. **Document Results Table**: Full inventory of `documents[]` with semantic `<th scope="col/row">` headers, locale-aware numbers, explicit `"Unpaginated"` / `"Not Available"` labels (never `"0"` for `None`), and responsive mobile card view.
7. **Individual Diagnostic Details (`<details>`)**: Expandable panel per document showing:
   - Full `policy.reasons[]` (`code`, `severity`, `message`)
   - `diagnostics.errors[]` (`category`, `component_type`, `page_no`, `message`)
   - `diagnostics.warnings[]` and `warning_attribution_note`
   - Structural counts (`text_item_count`, `table_count`, `picture_count`, `item_count`, `page_count_semantics`)
   - Confidence components (`parse_score`, `layout_score`, `ocr_score`, `table_score` explicitly labeled `"Not implemented"`, `pages_assessed / total_confidence_pages`)
   - `source_sha256`, `source_size_bytes`, `conversion_status`, `timings` (or `"Timings not captured"`).
8. **Processing Metadata & Limitations Notice**: Lists `EnvironmentMetadata`, explains exact semantics of `PASS` (no configured heuristic triggered, not a fidelity guarantee) and `NOT_ASSESSED` (confidence unavailable/unspecified), and notes Docling `table_score` unavailability.
9. **Footer**: Copyright Genflow Consulting, `Genflow DocAudit — powered by Docling`, and notice of upstream MIT dependency.
