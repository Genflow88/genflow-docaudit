# Accessibility and Localization Specification

**Target Standard:** WCAG 2.2 Level AA  
**Scope:** Static HTML Audit Report (`reports.html`) and Local Web Dashboard (`dashboard`)

---

## 1. Accessibility Requirements (WCAG 2.2 AA)

### 1.1 Keyboard Navigation & Focus Management
* **Skip Link**: First focusable element on every page is a visible-on-focus `"Skip to main content"` link targeting `<main id="main-content">`.
* **Full Keyboard Operability**: All interactive filters, sort headers, `<details>` disclosures, row triggers, and modal/drawer close controls must operate via `Tab`, `Shift+Tab`, `Enter`, `Space`, and `Escape`. No mouse-only `onmouseover` interactions.
* **Visible Focus Indicators**: Consistent `:focus-visible` outline (`2px solid var(--gf-focus-ring)` with `2px` offset); never suppress focus rings (`outline: none` prohibited without replacement).
* **Target Size (WCAG 2.2 `2.5.8`)**: All clickable buttons, checkboxes, and filter chips have a minimum target size of `24x24` CSS px (recommended `36x36` px for touch/pointer comfort).
* **Drawer Focus Management (Dashboard)**: Opening a document detail drawer moves focus to the drawer heading/close button; pressing `Escape` closes it and restores focus to the triggering table row button.

### 1.2 Semantic Structure & Screen-Reader Semantics
* **Landmarks**: `<header role="banner">`, `<nav aria-label="...">` (section/filter navigation), `<main id="main-content">`, and `<footer role="contentinfo">`.
* **Heading Hierarchy**: Strictly sequential `<h1>` -> `<h2>` -> `<h3>` with no skipped heading levels.
* **Table Accessibility**:
  - Every data table includes a descriptive `<caption>`.
  - Column headers use `<th scope="col">`; document identifiers use `<th scope="row">`.
  - Sortable columns in the dashboard use `<button>` inside `<th scope="col" aria-sort="ascending|descending|none">`.
* **Status Announcements**:
  - Dashboard filter result count changes and JSON load completions announce politely via `<div role="status" aria-live="polite">` (e.g., `"Showing 12 of 48 documents"`).
  - Load/validation failures use `role="alert"` (`aria-live="assertive"`).

### 1.3 Contrast, Color Independence & Reduced Motion
* **Contrast**: Text contrast `>= 4.5:1` (`>= 3:1` for large text `>= 18pt` / `14pt bold` and non-text UI borders/icons). Design tokens in [design-tokens.md](../design-system/design-tokens.md) deliver `>= 7:1` across all status badges.
* **No Color-Only Signals**: Every `QualityState` uses Icon + Text Label + Border/Fill.
* **Reduced Motion**: `@media (prefers-reduced-motion: reduce)` eliminates transitions, animations, and smooth-scrolling.

### 1.4 Accessible Forms & Error Messaging (Dashboard & CLI Config)
* Every filter/search `<input>` and `<select>` has an explicit `<label for="...">`.
* Validation errors (e.g., invalid audit JSON file or invalid numeric filter) associate via `aria-describedby` and explain how to recover in plain language without raw tracebacks.

---

## 2. Internationalization & Localization Readiness

### 2.1 Translation-Ready Architecture
* **Message Catalogs**: All UI copy, column headers, status labels, and CLI prompts must be referenced by stable keys (e.g., `status.not_assessed.label`, `reason.EMPTY_OUTPUT.description`) rather than hardcoded strings inside templates or components.
* **Stable Machine Identifiers**: `ReasonCode`, `QualityState`, and `schema_version` values remain untranslated canonical identifiers in JSON and code; presentation layers map `ReasonCode` -> localized human string, with `PolicyReason.message` as the deterministic English fallback.
* **Long Translated Labels**: Layouts must accommodate `+40%` text expansion (common in German, French, Spanish, Finnish) via flexible wrapping, `min-width: 0` in CSS Grid/Flex items, and fluid button padding.

### 2.2 Unicode & International Filenames / Metadata
* **UTF-8 Everywhere**: Reports declare `<meta charset="utf-8">`; `BatchAuditReport.to_strict_json()` uses `ensure_ascii=False`; future CSV exports emit UTF-8 (with optional BOM mode for Excel compatibility if requested).
* **Bidirectional Text (`bidi`)**: Document filenames and paths (`source_path`, `source_name`) render with `dir="auto"` and `unicode-bidi: plaintext` so mixed RTL/LTR filenames (e.g., Arabic/Hebrew names with `.pdf` extensions) display cleanly without reversing extensions.
* **Font Fallback Stack**: System font stacks include Noto Sans / Arabic / CJK fallbacks without requiring external web-font downloads.

### 2.3 Locale-Aware Formatting & Regional Neutrality
* **Canonical Storage vs. Presentation**: Core `BatchAuditReport` stores UTC ISO-8601 timestamps (`started_at`, `completed_at`), raw byte integers (`source_size_bytes`), and dot-decimal floats (`confidence.*`).
* **Presentation Formatting**:
  - Static HTML: Accepts explicit locale/BCP-47 tag (default `"en"`, e.g., `--locale`) during generation or renders ISO-8601 UTC + explicit unit labels when locale-neutral.
  - Dashboard: Uses browser `Intl.DateTimeFormat(locale, ...)` and `Intl.NumberFormat(locale, ...)` respecting the active UI locale.
* **No Region-Specific Assumptions**: No US-only date formats (`MM/DD/YYYY`), no hardcoded US-Letter print assumptions (`@page` uses clean margins compatible with both A4 and US Letter), and SI/IEC byte units (`KiB`/`MiB` or `KB`/`MB` clearly labeled).

### 2.4 Right-to-Left (RTL) Layout Readiness
* Root `<html lang="..." dir="ltr|rtl">` controlled by active locale.
* All layout rules use CSS logical properties (`margin-inline-start`, `padding-inline-end`, `border-inline-start`, `inset-inline-end`) instead of `left`/`right`.
* Directional icons (e.g., next/previous drawer arrows) mirror cleanly in `[dir="rtl"]`; semantic status icons (check, warning triangle, octagon-X) remain unmirrored.
