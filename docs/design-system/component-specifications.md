# Component Specifications

All components use CSS logical properties (`margin-inline`, `padding-inline`, `border-inline-start`, `text-align: start`) for automatic LTR/RTL mirroring and rely on semantic HTML before JavaScript.

---

## 1. Brand Header & Privacy Indicator
* **Structure**:
  - Left/Start: Typographic wordmark **`Genflow DocAudit`** + subtitle **`powered by Docling`**.
  - Right/End: Run identifier (`run_id` truncated with copy/full title), formatted UTC/local timestamp, and **`Local-Only · Offline`** privacy badge.
* **Privacy Callout Banner**: Concise 1-line notice confirming: *"All processing ran locally. Document body text and absolute host paths are excluded from this report by default."*

## 2. Status Badge (`StatusBadge`)
* **Anatomy**: `[Inline SVG Icon (14x14, aria-hidden="true")] + [Uppercase/Title Label]` inside a `4px`-radius bordered pill (`--gf-status-*-bg`, `--gf-status-*-fg`, `--gf-status-*-border`).
* **Rules**:
  - Must fit translations up to 1.4× English length without wrapping mid-word (`white-space: nowrap` with flexible container wrapping).
  - Never communicate status by color dot alone.

## 3. Batch Summary Strip & Quality Distribution
* **KPI Strip**: Four equal-weight summary tiles ordered strictly: **`FAIL`**, **`REVIEW`**, **`NOT ASSESSED`**, **`PASS`**, plus a secondary metadata row showing `input_count`, `processed_count`, `rejected_count`, and run duration (`completed_at - started_at`).
* **Data Visualization Convention (Quality Distribution Bar)**:
  - A single horizontal 100% stacked proportion bar showing relative share of `FAIL`, `REVIEW`, `NOT_ASSESSED`, and `PASS` across `processed_count`.
  - Uses distinct colors **plus** accessible inline legend with exact counts and percentages, backed by a visually-complete summary table (or `aria-label` description).
  - Avoid multi-axis 3D charts, pie charts with tiny unreadable slices, or animated gauges.

## 4. Prioritized Review Queue & Rejected Inputs Table
* **Review Queue**: Lists all documents where `policy.quality_state in {"FAIL", "REVIEW"}`, ordered deterministically (`FAIL` first, then `REVIEW`, then `source_path`).
* **Rejected Inputs Section**: Appears when `summary.rejected_count > 0`, displaying `source_path`, `reason_code`, and `reason` (e.g., `FILE_SIZE_LIMIT_EXCEEDED`, `ZIP_ARCHIVE_REJECTED`, `SYMLINK_ESCAPE_REJECTED`, `REMOTE_SOURCE_REJECTED`).

## 5. Document Results Table
* **Semantic Markup**: `<table>` with `<caption>`, `<thead>`, `<th scope="col">`, and `<th scope="row">` on `source_path` / `source_name`.
* **Columns (Desktop)**:
  1. Document (`source_path`, Unicode-safe with `dir="auto"` and long-path wrapping via `overflow-wrap: anywhere`)
  2. Format (`input_format` or `"Unrecognized"`)
  3. Status (`StatusBadge`)
  4. Primary Reason(s) (`ReasonCode` badge + concise explanation, or `"No issues detected"`)
  5. Pages (`page_count` if `"paginated"`, `"Unpaginated"` if `"declarative_unpaginated"`, `"Unavailable"` if `"unavailable"`)
  6. Text Chars (`text_character_count` formatted with locale grouping)
  7. Tables / Pictures (`table_count` / `picture_count`)
  8. Confidence (`mean_grade` + `low_grade` when `available=true`, else `"Not Available"`)
* **Mobile (`< 768px`)**: Transforms rows into structured key-value cards preserving column labels via `data-label`.

## 6. Progressive Disclosure Diagnostic Panel (`<details>` / Inspector Drawer)
* **Static HTML**: Native `<details><summary>` elements per document (printable when opened; works with zero JS).
* **Dashboard**: Clicking/pressing `Enter` on a row opens a keyboard-trapped/managed side inspector (`role="region"` or `role="dialog"` with `Escape` to close and focus restoration).
* **Subsections**:
  1. **Policy & Reason Explanations**: Every `PolicyReason` (`code`, `severity`, `message`).
  2. **Errors & Warnings**: `SanitizedError[]` (`category`, `component_type`, `page_no`, `message`) and `CapturedWarning[]` (plus `warning_attribution_note` if present).
  3. **Confidence Component Breakdown**: `parse_score`, `layout_score`, `ocr_score`, `table_score` (`"Not implemented in Docling"` when `None`), `pages_assessed / total_confidence_pages`.
  4. **Identity & Timings**: `source_sha256`, `source_size_bytes`, `conversion_status`, `docling_version`, and stage timings (`timings` table if `timings_available=true`, else `"Timings not captured"`).

## 7. Empty, Error, Loading & Tooltip States
* **Empty State**:
  - *Zero documents processed (all rejected)*: Explicit banner pointing to Rejected Inputs table.
  - *Zero items in Review Queue*: Positive confirmation banner (*"No documents require review or failed conversion."*), while still reminding users if `NOT_ASSESSED` items exist.
  - *Dashboard empty filter match*: Clear message + single-click **"Reset filters"** button.
* **Error State**: Corrupted or incompatible `BatchAuditReport` JSON load shows an accessible `role="alert"` banner citing expected `schema_version` (`1.0.0`) without exposing raw stack traces.
* **Loading / Progress State**:
  - CLI: Bounded progress counter (`[n/total]`), quiet-friendly.
  - Dashboard JSON load: Indeterminate/determinate accessible `role="status"` indicator; respects `prefers-reduced-motion`.
* **Tooltips & Explanatory Text**: Never hide critical error messages inside hover-only tooltips. Use inline `<abbr>` or accessible click/focus disclosure buttons (`aria-expanded`) for metric definitions (e.g., explaining `NOT_ASSESSED` or `low_grade`).
