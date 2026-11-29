"""Inline CSS implementing the Genflow DocAudit Stage 3 design system."""

from __future__ import annotations

REPORT_CSS = """\
:root {
  --gf-bg-canvas: #F8FAFC;
  --gf-bg-surface: #FFFFFF;
  --gf-bg-subtle: #F1F5F9;
  --gf-border-default: #CBD5E1;
  --gf-border-strong: #64748B;
  --gf-text-primary: #0F172A;
  --gf-text-secondary: #334155;
  --gf-text-muted: #475569;
  --gf-brand-primary: #0F4C5C;
  --gf-brand-primary-hover: #0B3945;
  --gf-focus-ring: #0369A1;

  --gf-status-fail-fg: #991B1B;
  --gf-status-fail-bg: #FEF2F2;
  --gf-status-fail-border: #DC2626;

  --gf-status-review-fg: #92400E;
  --gf-status-review-bg: #FFFBEB;
  --gf-status-review-border: #D97706;

  --gf-status-na-fg: #334155;
  --gf-status-na-bg: #F1F5F9;
  --gf-status-na-border: #64748B;

  --gf-status-pass-fg: #065F46;
  --gf-status-pass-bg: #ECFDF5;
  --gf-status-pass-border: #059669;

  --gf-font-sans: system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans",
    "Noto Sans Arabic", "Noto Sans SC", "Noto Sans JP", "Helvetica Neue", Arial, sans-serif;
  --gf-font-mono: ui-monospace, "SFMono-Regular", Menlo, Monaco, Consolas,
    "Liberation Mono", "Courier New", monospace;

  --gf-radius-sm: 4px;
  --gf-radius-md: 6px;
  --gf-radius-lg: 8px;
  --gf-container-max: 1360px;
}

*, *::before, *::after {
  box-sizing: border-box;
}

html {
  font-size: 16px;
  -webkit-text-size-adjust: 100%;
}

body {
  margin: 0;
  background-color: var(--gf-bg-canvas);
  color: var(--gf-text-primary);
  font-family: var(--gf-font-sans);
  font-size: 0.9375rem;
  line-height: 1.55;
}

.gf-skip-link {
  position: absolute;
  inset-block-start: -100px;
  inset-inline-start: 1rem;
  background: var(--gf-brand-primary);
  color: #FFFFFF;
  padding: 0.5rem 0.875rem;
  border-radius: var(--gf-radius-md);
  text-decoration: none;
  font-weight: 600;
  z-index: 100;
}

.gf-skip-link:focus {
  inset-block-start: 0.75rem;
}

:focus-visible {
  outline: 2px solid var(--gf-focus-ring);
  outline-offset: 2px;
}

.gf-container {
  max-width: var(--gf-container-max);
  margin-inline: auto;
  padding-inline: 1rem;
  padding-block: 1.5rem 3rem;
}

@media (min-width: 1024px) {
  .gf-container {
    padding-inline: 2rem;
  }
}

/* Header & Wordmark */
.gf-header {
  background: var(--gf-bg-surface);
  border: 1px solid var(--gf-border-default);
  border-radius: var(--gf-radius-lg);
  padding: 1.25rem 1.5rem;
  margin-block-end: 1rem;
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: flex-start;
  gap: 1rem;
}

.gf-wordmark {
  display: flex;
  align-items: center;
  gap: 0.625rem;
  margin: 0;
  font-size: 1.5rem;
  line-height: 1.25;
  letter-spacing: -0.01em;
}

.gf-wordmark-mark {
  display: inline-block;
  inline-size: 0.75rem;
  block-size: 1.375rem;
  background-color: var(--gf-brand-primary);
  border-radius: 2px;
  flex-shrink: 0;
}

.gf-wordmark-brand {
  font-weight: 700;
  color: var(--gf-brand-primary);
}

.gf-wordmark-product {
  font-weight: 600;
  color: var(--gf-text-primary);
}

.gf-attribution {
  margin: 0.25rem 0 0;
  font-size: 0.875rem;
  color: var(--gf-text-secondary);
  font-weight: 500;
}

.gf-header-meta {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.375rem;
  font-size: 0.8125rem;
  color: var(--gf-text-secondary);
}

@media (min-width: 768px) {
  .gf-header-meta {
    align-items: flex-end;
    text-align: end;
  }
}

.gf-privacy-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  background: var(--gf-bg-subtle);
  color: var(--gf-brand-primary);
  border: 1px solid var(--gf-border-default);
  border-radius: var(--gf-radius-sm);
  padding: 0.2rem 0.55rem;
  font-weight: 600;
  font-size: 0.75rem;
}

.gf-mono {
  font-family: var(--gf-font-mono);
  font-variant-numeric: tabular-nums;
}

.gf-num {
  font-variant-numeric: tabular-nums;
}

/* Callout / Notice Banners */
.gf-notice {
  background: var(--gf-bg-surface);
  border: 1px solid var(--gf-border-default);
  border-inline-start: 4px solid var(--gf-brand-primary);
  border-radius: var(--gf-radius-md);
  padding: 0.875rem 1rem;
  margin-block-end: 1.5rem;
  font-size: 0.875rem;
  color: var(--gf-text-secondary);
}

.gf-notice-warn {
  border-inline-start-color: var(--gf-status-review-border);
  background: var(--gf-status-review-bg);
  color: var(--gf-status-review-fg);
}

.gf-notice-good {
  border-inline-start-color: var(--gf-status-pass-border);
  background: var(--gf-status-pass-bg);
  color: var(--gf-status-pass-fg);
}

/* Section containers */
.gf-section {
  background: var(--gf-bg-surface);
  border: 1px solid var(--gf-border-default);
  border-radius: var(--gf-radius-lg);
  padding: 1.25rem 1.5rem;
  margin-block-end: 1.5rem;
}

.gf-section-title {
  margin: 0 0 1rem;
  font-size: 1.125rem;
  font-weight: 600;
  line-height: 1.3;
  color: var(--gf-text-primary);
}

.gf-subsection-title {
  margin: 1rem 0 0.5rem;
  font-size: 0.9375rem;
  font-weight: 600;
  color: var(--gf-text-primary);
}

/* KPI Summary Strip */
.gf-kpi-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 0.75rem;
  margin-block-end: 1rem;
}

@media (min-width: 640px) {
  .gf-kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (min-width: 1024px) {
  .gf-kpi-grid {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}

.gf-kpi-card {
  border: 1px solid var(--gf-border-default);
  border-radius: var(--gf-radius-md);
  padding: 0.875rem 1rem;
  background: var(--gf-bg-canvas);
}

.gf-kpi-card--fail {
  background: var(--gf-status-fail-bg);
  border-color: var(--gf-status-fail-border);
}

.gf-kpi-card--review {
  background: var(--gf-status-review-bg);
  border-color: var(--gf-status-review-border);
}

.gf-kpi-card--not_assessed {
  background: var(--gf-status-na-bg);
  border-color: var(--gf-status-na-border);
}

.gf-kpi-card--pass {
  background: var(--gf-status-pass-bg);
  border-color: var(--gf-status-pass-border);
}

.gf-kpi-label {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  font-size: 0.75rem;
  font-weight: 700;
  letter-spacing: 0.03em;
  text-transform: uppercase;
}

.gf-kpi-value {
  margin: 0.375rem 0 0.125rem;
  font-size: 1.75rem;
  font-weight: 700;
  line-height: 1.15;
  font-variant-numeric: tabular-nums;
}

.gf-kpi-desc {
  margin: 0;
  font-size: 0.75rem;
  color: var(--gf-text-secondary);
}

.gf-meta-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem 1.5rem;
  padding-block: 0.75rem;
  border-top: 1px solid var(--gf-border-default);
  border-bottom: 1px solid var(--gf-border-default);
  font-size: 0.8125rem;
  color: var(--gf-text-secondary);
}

/* Distribution Bar */
.gf-dist-wrap {
  margin-block-start: 1rem;
}

.gf-dist-bar {
  display: flex;
  block-size: 0.875rem;
  inline-size: 100%;
  border-radius: var(--gf-radius-sm);
  overflow: hidden;
  background: var(--gf-bg-subtle);
  border: 1px solid var(--gf-border-default);
}

.gf-dist-seg--fail { background: var(--gf-status-fail-border); }
.gf-dist-seg--review { background: var(--gf-status-review-border); }
.gf-dist-seg--not_assessed { background: var(--gf-status-na-border); }
.gf-dist-seg--pass { background: var(--gf-status-pass-border); }

.gf-dist-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem 1.25rem;
  list-style: none;
  padding: 0;
  margin: 0.625rem 0 0;
  font-size: 0.8125rem;
}

/* Status Badges */
.gf-badge {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.18rem 0.55rem;
  border-radius: var(--gf-radius-sm);
  border: 1px solid transparent;
  font-size: 0.75rem;
  font-weight: 700;
  line-height: 1.3;
  white-space: nowrap;
}

.gf-badge--fail {
  color: var(--gf-status-fail-fg);
  background: var(--gf-status-fail-bg);
  border-color: var(--gf-status-fail-border);
}

.gf-badge--review {
  color: var(--gf-status-review-fg);
  background: var(--gf-status-review-bg);
  border-color: var(--gf-status-review-border);
}

.gf-badge--not_assessed {
  color: var(--gf-status-na-fg);
  background: var(--gf-status-na-bg);
  border-color: var(--gf-status-na-border);
  border-style: dashed;
}

.gf-badge--pass {
  color: var(--gf-status-pass-fg);
  background: var(--gf-status-pass-bg);
  border-color: var(--gf-status-pass-border);
}

.gf-code-tag {
  display: inline-block;
  font-family: var(--gf-font-mono);
  font-size: 0.75rem;
  background: var(--gf-bg-subtle);
  color: var(--gf-text-primary);
  border: 1px solid var(--gf-border-default);
  border-radius: var(--gf-radius-sm);
  padding: 0.1rem 0.375rem;
  margin-inline-end: 0.25rem;
  margin-block-end: 0.2rem;
}

/* Tables */
.gf-table-wrap {
  overflow-x: auto;
}

.gf-table {
  inline-size: 100%;
  border-collapse: collapse;
  font-size: 0.875rem;
}

.gf-table caption {
  text-align: start;
  font-size: 0.8125rem;
  color: var(--gf-text-muted);
  margin-block-end: 0.5rem;
}

.gf-table th,
.gf-table td {
  text-align: start;
  padding: 0.625rem 0.75rem;
  border-bottom: 1px solid var(--gf-border-default);
  vertical-align: top;
}

.gf-table thead th {
  background: var(--gf-bg-subtle);
  font-size: 0.75rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.03em;
  color: var(--gf-text-secondary);
}

.gf-table tbody th {
  font-weight: 600;
  color: var(--gf-text-primary);
}

.gf-path {
  overflow-wrap: anywhere;
  word-break: break-word;
  font-family: var(--gf-font-mono);
  font-size: 0.8125rem;
}

.gf-muted {
  color: var(--gf-text-muted);
}

/* Mobile Responsive Table Transformation (< 768px) */
@media (max-width: 767px) {
  .gf-table--responsive thead {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip: rect(0 0 0 0);
  }

  .gf-table--responsive tbody tr {
    display: block;
    border: 1px solid var(--gf-border-default);
    border-radius: var(--gf-radius-md);
    margin-block-end: 0.75rem;
    padding: 0.5rem 0.75rem;
    background: var(--gf-bg-canvas);
  }

  .gf-table--responsive tbody th,
  .gf-table--responsive tbody td {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 0.75rem;
    padding: 0.375rem 0;
    border-bottom: 1px solid var(--gf-bg-subtle);
  }

  .gf-table--responsive tbody td::before,
  .gf-table--responsive tbody th::before {
    content: attr(data-label);
    font-size: 0.75rem;
    font-weight: 600;
    color: var(--gf-text-muted);
    flex-shrink: 0;
  }

  .gf-table--responsive tbody td:last-child {
    border-bottom: none;
  }
}

/* Native Details / Diagnostics */
.gf-details-list {
  display: flex;
  flex-direction: column;
  gap: 0.625rem;
}

.gf-doc-details {
  border: 1px solid var(--gf-border-default);
  border-radius: var(--gf-radius-md);
  background: var(--gf-bg-canvas);
}

.gf-doc-details[open] {
  background: var(--gf-bg-surface);
}

.gf-doc-summary {
  cursor: pointer;
  padding: 0.75rem 1rem;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem 1rem;
  font-weight: 600;
  list-style: none;
}

.gf-doc-summary::-webkit-details-marker {
  display: none;
}

.gf-doc-summary-left {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
  min-inline-size: 0;
}

.gf-doc-summary-hint {
  font-size: 0.75rem;
  color: var(--gf-text-muted);
  font-weight: 500;
}

.gf-doc-body {
  padding: 0.875rem 1rem 1rem;
  border-top: 1px solid var(--gf-border-default);
}

.gf-kv-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 0.5rem 1.5rem;
  margin: 0;
}

@media (min-width: 768px) {
  .gf-kv-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

.gf-kv-item {
  display: flex;
  justify-content: space-between;
  gap: 0.75rem;
  padding-block: 0.25rem;
  border-bottom: 1px solid var(--gf-bg-subtle);
  font-size: 0.8125rem;
}

.gf-kv-item dt {
  color: var(--gf-text-secondary);
  font-weight: 500;
}

.gf-kv-item dd {
  margin: 0;
  font-weight: 600;
  text-align: end;
  overflow-wrap: anywhere;
}

.gf-reason-list,
.gf-msg-list {
  margin: 0.375rem 0 0;
  padding-inline-start: 1.25rem;
  font-size: 0.8125rem;
}

.gf-reason-list li,
.gf-msg-list li {
  margin-block-end: 0.3rem;
}

.gf-jump-link {
  color: var(--gf-brand-primary);
  font-weight: 600;
  text-decoration: underline;
  font-size: 0.8125rem;
}

/* Metadata 2-col layout */
.gf-two-col {
  display: grid;
  grid-template-columns: 1fr;
  gap: 1.25rem;
}

@media (min-width: 1024px) {
  .gf-two-col {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

/* Footer */
.gf-footer {
  margin-block-start: 2rem;
  padding-block-start: 1rem;
  border-top: 1px solid var(--gf-border-default);
  font-size: 0.8125rem;
  color: var(--gf-text-muted);
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 0.5rem 1.5rem;
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    transition: none !important;
    animation: none !important;
    scroll-behavior: auto !important;
  }
}

@page {
  margin: 14mm;
}

@media print {
  body {
    background: #FFFFFF;
    color: #000000;
    font-size: 10pt;
  }

  .gf-skip-link,
  .gf-jump-link {
    display: none;
  }

  .gf-container {
    max-width: none;
    padding: 0;
  }

  .gf-section,
  .gf-header,
  .gf-doc-details {
    break-inside: avoid;
    box-shadow: none;
    border-color: #94A3B8;
  }
}
"""
