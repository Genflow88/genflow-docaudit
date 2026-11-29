# Product Experience Principles

**Genflow DocAudit — powered by Docling** is designed as an international, accessible, local-first diagnostic product. All future CLI, static HTML report, and local dashboard interfaces must adhere to the following principles.

## 1. Clear Information Hierarchy
- Surface actionable run-level summary counts (`FAIL`, `REVIEW`, `NOT_ASSESSED`, `PASS`, and pre-conversion rejections) before per-document details.
- Present high-signal diagnostics first: quality state, explicit reason codes, conversion status, format, and structural counts, with expandable technical details (stage timings, raw error details).

## 2. Accessible & Understandable Status Indicators
- **Never rely on color alone** to communicate `PASS`, `REVIEW`, `FAIL`, or `NOT_ASSESSED`. Every status indicator must combine text labels, distinct icons/shapes, and semantic markup (e.g., ARIA badges/roles).
- Distinguish **`NOT_ASSESSED`** clearly from **`PASS`** and **`FAIL`** so operators never mistake an ungraded declarative document (e.g., DOCX or CSV) for a verified pass or a failure.

## 3. Human-Readable Error Explanations
- Every non-`PASS` classification carries deterministic machine-readable `ReasonCode` identifiers paired with plain-language explanations (`PolicyReason.message`).
- Error messages must be sanitized of sensitive host paths and presented cleanly without raw Python tracebacks in primary views.

## 4. Accessibility Standards (WCAG 2.2 AA)
- **Target conformance**: **WCAG 2.2 Level AA** across all generated HTML reports and local dashboard views.
- **Keyboard accessibility**: Full keyboard navigation (`Tab`, `Shift+Tab`, `Enter`, `Space`, `Escape`), visible focus indicators, and skip-to-content landmarks are mandatory.
- **Screen-reader semantics**: Proper heading order, table headers (`<th scope="...">`), and descriptive labels for interactive filters and status controls.

## 5. Internationalization & Localization Readiness
- **Translation-ready strings**: Future UI and CLI labels must externalize user-facing copy cleanly rather than hardcoding English phrases deep inside rendering logic, while preserving stable machine-readable `ReasonCode` constants.
- **Unicode-safe handling**: File names, sanitized paths, reason descriptions, and audit JSON/CSV exports must handle UTF-8 / full Unicode scripts safely (`ensure_ascii=False` in JSON, UTF-8 CSV).
- **Locale-aware formatting**: Dates, timestamps (stored as UTC ISO-8601 in core models), counts, file sizes, and durations must be formatted according to user locale at the presentation layer.
- **Right-to-Left (RTL) layout readiness**: HTML and dashboard layouts must use CSS logical properties (`margin-inline-start`, `padding-inline-end`, `text-align: start`) and support `dir="auto"` / `dir="rtl"` without broken alignment.

## 6. Responsive & Portable Layouts
- Static HTML reports and dashboard views must adapt cleanly across desktop, laptop, tablet, and narrow viewport widths without horizontal table clipping.

## 7. Clear Privacy & Processing Indicators
- Interfaces must clearly indicate **local-first offline execution** (no external uploads, no remote model calls, and body text excluded from default audit bundles).
- Any optional mode that includes extracted text or absolute paths must display an explicit privacy indicator.
