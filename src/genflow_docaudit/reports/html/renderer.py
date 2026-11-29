"""Self-contained static HTML audit report renderer for Genflow DocAudit."""

from __future__ import annotations

import html
from pathlib import Path

from genflow_docaudit.models import (
    BatchAuditReport,
    DocumentAuditResult,
    QualityState,
)
from genflow_docaudit.reports.html.styles import REPORT_CSS

_STATE_ICONS: dict[QualityState, str] = {
    QualityState.FAIL: (
        '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" '
        'stroke="currentColor" stroke-width="1.6" aria-hidden="true">'
        '<polygon points="5,1.5 11,1.5 14.5,5 14.5,11 11,14.5 5,14.5 1.5,11 1.5,5"/>'
        '<line x1="5.5" y1="5.5" x2="10.5" y2="10.5"/>'
        '<line x1="10.5" y1="5.5" x2="5.5" y2="10.5"/>'
        "</svg>"
    ),
    QualityState.REVIEW: (
        '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" '
        'stroke="currentColor" stroke-width="1.6" aria-hidden="true">'
        '<polygon points="8,1.5 14.8,13.5 1.2,13.5"/>'
        '<line x1="8" y1="6" x2="8" y2="9.5"/>'
        '<circle cx="8" cy="11.5" r="0.6" fill="currentColor"/>'
        "</svg>"
    ),
    QualityState.NOT_ASSESSED: (
        '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" '
        'stroke="currentColor" stroke-width="1.6" aria-hidden="true">'
        '<circle cx="8" cy="8" r="6" stroke-dasharray="2.5 2"/>'
        '<line x1="5" y1="8" x2="11" y2="8"/>'
        "</svg>"
    ),
    QualityState.PASS: (
        '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" '
        'stroke="currentColor" stroke-width="1.6" aria-hidden="true">'
        '<circle cx="8" cy="8" r="6"/>'
        '<polyline points="5,8.2 7.2,10.4 11.2,5.8"/>'
        "</svg>"
    ),
}

_STATE_CSS_CLASS: dict[QualityState, str] = {
    QualityState.FAIL: "fail",
    QualityState.REVIEW: "review",
    QualityState.NOT_ASSESSED: "not_assessed",
    QualityState.PASS: "pass",
}

_STATE_LABELS: dict[QualityState, str] = {
    QualityState.FAIL: "FAIL",
    QualityState.REVIEW: "REVIEW",
    QualityState.NOT_ASSESSED: "NOT ASSESSED",
    QualityState.PASS: "PASS",
}


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _format_bytes(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KiB"
    return f"{size / (1024 * 1024):.2f} MiB"


def _format_duration(seconds: float | None) -> str:
    if seconds is None:
        return "Not recorded"
    if seconds < 1.0:
        return f"{seconds * 1000:.0f} ms"
    return f"{seconds:.2f} s"


def _format_score(score: float | None) -> str:
    if score is None:
        return "Unavailable"
    return f"{score:.3f}"


def _format_pages(doc: DocumentAuditResult) -> str:
    m = doc.metrics
    if m.page_count_semantics == "paginated" and m.page_count is not None:
        return f"{m.page_count:,}"
    if m.page_count_semantics == "declarative_unpaginated":
        return "Unpaginated"
    return "Unavailable"


def _format_confidence_brief(doc: DocumentAuditResult) -> str:
    conf = doc.metrics.confidence
    if not conf.available:
        return "Not Available"
    mean = (conf.mean_grade or "unspecified").upper()
    low = (conf.low_grade or "unspecified").upper()
    return f"Mean: {mean} · Low: {low}"


def _status_badge(state: QualityState) -> str:
    cls = _STATE_CSS_CLASS[state]
    icon = _STATE_ICONS[state]
    label = _STATE_LABELS[state]
    return f'<span class="gf-badge gf-badge--{cls}">{icon}<span>{_esc(label)}</span></span>'


def _render_reason_summary(doc: DocumentAuditResult) -> str:
    if not doc.policy.reasons:
        return '<span class="gf-muted">No issues detected</span>'
    parts = [
        f'<span class="gf-code-tag">{_esc(r.code.value)}</span>'
        for r in doc.policy.reasons
    ]
    first_msg = _esc(doc.policy.reasons[0].message)
    return f'<div>{"".join(parts)}</div><div>{first_msg}</div>'


def _render_header(report: BatchAuditReport) -> str:
    started = report.started_at.strftime("%Y-%m-%d %H:%M:%S UTC")
    completed = report.completed_at.strftime("%Y-%m-%d %H:%M:%S UTC")
    offline_text = "Local · Offline" if report.environment.offline_mode else "Local"
    return (
        '<header class="gf-header" role="banner">'
        "<div>"
        '<h1 class="gf-wordmark">'
        '<span class="gf-wordmark-mark" aria-hidden="true"></span>'
        '<span class="gf-wordmark-brand">Genflow</span>'
        '<span class="gf-wordmark-product">DocAudit</span>'
        "</h1>"
        f'<p class="gf-attribution">{_esc(report.attribution)}</p>'
        "</div>"
        '<div class="gf-header-meta">'
        f'<span class="gf-privacy-pill">{_esc(offline_text)}</span>'
        f'<div>Run ID: <span class="gf-mono">{_esc(report.run_id)}</span></div>'
        f'<div>Schema: <span class="gf-mono">v{_esc(report.schema_version)}</span></div>'
        f"<div>Started: {_esc(started)} · Completed: {_esc(completed)}</div>"
        "</div>"
        "</header>"
    )


def _render_privacy_notice(report: BatchAuditReport) -> str:
    has_text = any(doc.extracted_text is not None for doc in report.documents)
    has_abs = bool(
        report.config_snapshot is not None and report.config_snapshot.include_absolute_paths
    )
    if has_text or has_abs:
        return (
            '<div class="gf-notice gf-notice-warn" role="note">'
            "<strong>Privacy Notice:</strong> This audit run included non-default visibility "
            "options (absolute paths or extracted text in JSON). Static HTML reports omit "
            "extracted document body text."
            "</div>"
        )
    return (
        '<div class="gf-notice" role="note">'
        "<strong>Local-First &amp; Privacy Notice:</strong> All document processing ran locally "
        "without external network uploads. Document body text and absolute host filesystem paths "
        "are excluded from this report by default."
        "</div>"
    )


def _render_summary_and_distribution(report: BatchAuditReport) -> str:
    s = report.summary
    run_duration = max(0.0, (report.completed_at - report.started_at).total_seconds())
    kpis = [
        (QualityState.FAIL, s.fail_count, "Conversion failed or skipped"),
        (QualityState.REVIEW, s.review_count, "Flagged for human attention"),
        (QualityState.NOT_ASSESSED, s.not_assessed_count, "Confidence unavailable"),
        (QualityState.PASS, s.pass_count, "No configured heuristic triggered"),
    ]
    cards_html = []
    for state, count, desc in kpis:
        cls = _STATE_CSS_CLASS[state]
        icon = _STATE_ICONS[state]
        label = _STATE_LABELS[state]
        cards_html.append(
            f'<div class="gf-kpi-card gf-kpi-card--{cls}">'
            f'<div class="gf-kpi-label">{icon}<span>{_esc(label)}</span></div>'
            f'<div class="gf-kpi-value">{count:,}</div>'
            f'<p class="gf-kpi-desc">{_esc(desc)}</p>'
            "</div>"
        )

    total = s.processed_count
    if total > 0:
        segments = []
        legend_items = []
        for state, count, _ in kpis:
            cls = _STATE_CSS_CLASS[state]
            label = _STATE_LABELS[state]
            pct = (count / total) * 100.0
            if count > 0:
                segments.append(
                    f'<div class="gf-dist-seg--{cls}" style="width:{pct:.2f}%" '
                    f'title="{_esc(label)}: {count} ({pct:.1f}%)"></div>'
                )
            legend_items.append(
                f'<li><strong>{_esc(label)}:</strong> '
                f'<span class="gf-num">{count:,} ({pct:.1f}%)</span></li>'
            )
        dist_html = (
            '<div class="gf-dist-wrap">'
            f'<div class="gf-dist-bar" role="img" '
            f'aria-label="Quality distribution across {total} processed documents: '
            f'FAIL {s.fail_count}, REVIEW {s.review_count}, '
            f'NOT ASSESSED {s.not_assessed_count}, PASS {s.pass_count}.">'
            f'{"".join(segments)}</div>'
            f'<ul class="gf-dist-legend">{"".join(legend_items)}</ul>'
            "</div>"
        )
    else:
        dist_html = (
            '<div class="gf-notice gf-notice-warn" style="margin-top:1rem;margin-bottom:0">'
            "No documents were processed in this run. See Rejected Inputs below for details."
            "</div>"
        )

    return (
        '<section class="gf-section" aria-labelledby="sec-summary">'
        '<h2 id="sec-summary" class="gf-section-title">Batch Summary &amp; Quality Distribution</h2>'
        f'<div class="gf-kpi-grid">{"".join(cards_html)}</div>'
        '<div class="gf-meta-strip">'
        f'<span><strong>Total Inputs:</strong> <span class="gf-num">{s.input_count:,}</span></span>'
        f'<span><strong>Discovered:</strong> <span class="gf-num">{s.discovered_count:,}</span></span>'
        f'<span><strong>Processed:</strong> <span class="gf-num">{s.processed_count:,}</span></span>'
        f'<span><strong>Rejected Pre-Conversion:</strong> <span class="gf-num">{s.rejected_count:,}</span></span>'
        f'<span><strong>Batch Duration:</strong> <span class="gf-num">{_esc(_format_duration(run_duration))}</span></span>'
        "</div>"
        f"{dist_html}"
        "</section>"
    )


def _doc_anchor_map(documents: list[DocumentAuditResult]) -> dict[int, str]:
    return {id(doc): f"doc-detail-{idx}" for idx, doc in enumerate(documents, start=1)}


def _render_review_queue(
    report: BatchAuditReport,
    anchors: dict[int, str],
) -> str:
    flagged = sorted(
        (
            d
            for d in report.documents
            if d.policy.quality_state in {QualityState.FAIL, QualityState.REVIEW}
        ),
        key=lambda d: (
            0 if d.policy.quality_state == QualityState.FAIL else 1,
            d.diagnostics.source_path,
            d.diagnostics.source_name,
        ),
    )

    if not flagged:
        extra = (
            f" Note: {report.summary.not_assessed_count:,} document(s) are marked "
            "NOT ASSESSED because confidence scoring was unavailable."
            if report.summary.not_assessed_count > 0
            else ""
        )
        body = (
            '<div class="gf-notice gf-notice-good" style="margin-bottom:0">'
            "No documents failed conversion or triggered a review heuristic."
            f"{_esc(extra)}"
            "</div>"
        )
    else:
        rows = []
        for doc in flagged:
            anchor = anchors[id(doc)]
            rows.append(
                "<tr>"
                f'<th scope="row" data-label="Document">'
                f'<span class="gf-path" dir="auto">{_esc(doc.diagnostics.source_path)}</span>'
                "</th>"
                f'<td data-label="State">{_status_badge(doc.policy.quality_state)}</td>'
                f'<td data-label="Format">{_esc((doc.diagnostics.input_format or "unrecognized").upper())}</td>'
                f'<td data-label="Reasons">{_render_reason_summary(doc)}</td>'
                f'<td data-label="Diagnostics">'
                f'<a class="gf-jump-link" href="#{anchor}">Inspect details</a>'
                "</td>"
                "</tr>"
            )
        body = (
            '<div class="gf-table-wrap">'
            '<table class="gf-table gf-table--responsive">'
            "<caption>Documents classified as FAIL or REVIEW requiring inspection.</caption>"
            "<thead><tr>"
            '<th scope="col">Document</th>'
            '<th scope="col">State</th>'
            '<th scope="col">Format</th>'
            '<th scope="col">Reason Codes &amp; Explanation</th>'
            '<th scope="col">Diagnostics</th>'
            "</tr></thead>"
            f'<tbody>{"".join(rows)}</tbody>'
            "</table></div>"
        )

    return (
        '<section class="gf-section" aria-labelledby="sec-review-queue">'
        f'<h2 id="sec-review-queue" class="gf-section-title">Review &amp; Failure Queue ({len(flagged):,})</h2>'
        f"{body}"
        "</section>"
    )


def _render_rejected_inputs(report: BatchAuditReport) -> str:
    rejected = report.rejected_inputs
    if not rejected:
        body = '<p class="gf-muted" style="margin:0">No inputs were rejected during safe local discovery.</p>'
    else:
        rows = [
            "<tr>"
            f'<th scope="row" data-label="Source Path"><span class="gf-path" dir="auto">{_esc(item.source_path)}</span></th>'
            f'<td data-label="Filename"><span dir="auto">{_esc(item.source_name)}</span></td>'
            f'<td data-label="Reason Code"><span class="gf-code-tag">{_esc(item.reason_code)}</span></td>'
            f'<td data-label="Explanation">{_esc(item.reason)}</td>'
            "</tr>"
            for item in rejected
        ]
        body = (
            '<div class="gf-table-wrap">'
            '<table class="gf-table gf-table--responsive">'
            "<caption>Files rejected prior to conversion by local safety discovery rules.</caption>"
            "<thead><tr>"
            '<th scope="col">Source Path</th>'
            '<th scope="col">Filename</th>'
            '<th scope="col">Reason Code</th>'
            '<th scope="col">Explanation</th>'
            "</tr></thead>"
            f'<tbody>{"".join(rows)}</tbody>'
            "</table></div>"
        )
    return (
        '<section class="gf-section" aria-labelledby="sec-rejected">'
        f'<h2 id="sec-rejected" class="gf-section-title">Rejected Inputs ({len(rejected):,})</h2>'
        f"{body}"
        "</section>"
    )


def _render_inventory_table(
    report: BatchAuditReport,
    anchors: dict[int, str],
) -> str:
    if not report.documents:
        body = '<p class="gf-muted" style="margin:0">No processed documents in this audit report.</p>'
    else:
        rows = []
        for doc in report.documents:
            diag = doc.diagnostics
            m = doc.metrics
            anchor = anchors[id(doc)]
            rows.append(
                "<tr>"
                f'<th scope="row" data-label="Document">'
                f'<a class="gf-jump-link gf-path" dir="auto" href="#{anchor}">{_esc(diag.source_path)}</a>'
                "</th>"
                f'<td data-label="Format">{_esc((diag.input_format or "unrecognized").upper())}</td>'
                f'<td data-label="Status">{_status_badge(doc.policy.quality_state)}</td>'
                f'<td data-label="Pages" class="gf-num">{_esc(_format_pages(doc))}</td>'
                f'<td data-label="Text Chars" class="gf-num">{m.text_character_count:,}</td>'
                f'<td data-label="Tables / Pics" class="gf-num">{m.table_count:,} / {m.picture_count:,}</td>'
                f'<td data-label="Confidence">{_esc(_format_confidence_brief(doc))}</td>'
                f'<td data-label="Duration" class="gf-num">{_esc(_format_duration(m.duration_seconds))}</td>'
                "</tr>"
            )
        body = (
            '<div class="gf-table-wrap">'
            '<table class="gf-table gf-table--responsive">'
            "<caption>Complete inventory of processed documents with structural and confidence summaries.</caption>"
            "<thead><tr>"
            '<th scope="col">Document</th>'
            '<th scope="col">Format</th>'
            '<th scope="col">Audit State</th>'
            '<th scope="col">Pages</th>'
            '<th scope="col">Text Chars</th>'
            '<th scope="col">Tables / Pics</th>'
            '<th scope="col">Confidence</th>'
            '<th scope="col">Duration</th>'
            "</tr></thead>"
            f'<tbody>{"".join(rows)}</tbody>'
            "</table></div>"
        )
    return (
        '<section class="gf-section" aria-labelledby="sec-inventory">'
        f'<h2 id="sec-inventory" class="gf-section-title">Full Document Inventory ({len(report.documents):,})</h2>'
        f"{body}"
        "</section>"
    )


def _render_document_details(
    report: BatchAuditReport,
    anchors: dict[int, str],
) -> str:
    if not report.documents:
        body = '<p class="gf-muted" style="margin:0">No per-document diagnostics to display.</p>'
    else:
        panels = []
        for doc in report.documents:
            diag = doc.diagnostics
            m = doc.metrics
            conf = m.confidence
            anchor = anchors[id(doc)]
            open_attr = (
                " open"
                if doc.policy.quality_state in {QualityState.FAIL, QualityState.REVIEW}
                else ""
            )

            if doc.policy.reasons:
                reasons_html = (
                    '<ul class="gf-reason-list">'
                    + "".join(
                        f'<li><span class="gf-code-tag">{_esc(r.code.value)}</span> '
                        f'<strong>[{_esc(r.severity.upper())}]</strong> {_esc(r.message)}</li>'
                        for r in doc.policy.reasons
                    )
                    + "</ul>"
                )
            else:
                reasons_html = '<p class="gf-muted" style="margin:0.25rem 0 0">No policy flags triggered.</p>'

            if diag.errors:
                errors_html = (
                    '<ul class="gf-msg-list">'
                    + "".join(
                        f'<li><span class="gf-code-tag">{_esc(e.category)}</span> '
                        f"[{_esc(e.component_type)}"
                        f'{f" · page {e.page_no}" if e.page_no is not None else ""}] '
                        f"{_esc(e.message)}</li>"
                        for e in diag.errors
                    )
                    + "</ul>"
                )
            else:
                errors_html = '<p class="gf-muted" style="margin:0.25rem 0 0">No conversion errors recorded.</p>'

            if diag.warnings:
                warnings_html = (
                    '<ul class="gf-msg-list">'
                    + "".join(
                        f'<li><span class="gf-code-tag">{_esc(w.category)}</span> '
                        f"[{_esc(w.source)}] {_esc(w.message)}</li>"
                        for w in diag.warnings
                    )
                    + "</ul>"
                )
            else:
                note = (
                    f" ({_esc(diag.warning_attribution_note)})"
                    if diag.warning_attribution_note
                    else ""
                )
                warnings_html = (
                    f'<p class="gf-muted" style="margin:0.25rem 0 0">No warnings captured.{note}</p>'
                )

            table_score_text = (
                _format_score(conf.table_score)
                if conf.table_score is not None
                else "Not implemented in Docling"
            )

            if m.timings_available and m.timings:
                timing_items = "".join(
                    f'<div class="gf-kv-item"><dt class="gf-mono">{_esc(k)}</dt>'
                    f'<dd class="gf-num">{t.total_seconds:.4f} s ({t.count}x)</dd></div>'
                    for k, t in sorted(m.timings.items())
                )
                timings_html = f'<dl class="gf-kv-grid">{timing_items}</dl>'
            else:
                timings_html = '<p class="gf-muted" style="margin:0.25rem 0 0">Stage timings not captured.</p>'

            panels.append(
                f'<details id="{anchor}" class="gf-doc-details"{open_attr}>'
                '<summary class="gf-doc-summary">'
                '<span class="gf-doc-summary-left">'
                f"{_status_badge(doc.policy.quality_state)}"
                f'<span class="gf-path" dir="auto">{_esc(diag.source_path)}</span>'
                "</span>"
                '<span class="gf-doc-summary-hint">'
                f"{_esc((diag.input_format or 'unrecognized').upper())} · "
                f"{m.text_character_count:,} chars · "
                f"{_esc(_format_duration(m.duration_seconds))}"
                "</span>"
                "</summary>"
                '<div class="gf-doc-body">'
                '<h3 class="gf-subsection-title" style="margin-top:0">Policy Reasons</h3>'
                f"{reasons_html}"
                '<h3 class="gf-subsection-title">Identity, Metrics &amp; Confidence</h3>'
                '<dl class="gf-kv-grid">'
                f'<div class="gf-kv-item"><dt>Filename</dt><dd dir="auto">{_esc(diag.source_name)}</dd></div>'
                f'<div class="gf-kv-item"><dt>Conversion Status</dt><dd class="gf-mono">{_esc(diag.conversion_status)}</dd></div>'
                f'<div class="gf-kv-item"><dt>SHA-256</dt><dd class="gf-mono">{_esc(diag.source_sha256)}</dd></div>'
                f'<div class="gf-kv-item"><dt>File Size</dt><dd class="gf-num">{_esc(_format_bytes(diag.source_size_bytes))}</dd></div>'
                f'<div class="gf-kv-item"><dt>Page Count ({_esc(m.page_count_semantics)})</dt><dd class="gf-num">{_esc(_format_pages(doc))}</dd></div>'
                f'<div class="gf-kv-item"><dt>Wall Duration</dt><dd class="gf-num">{_esc(_format_duration(m.duration_seconds))}</dd></div>'
                f'<div class="gf-kv-item"><dt>Text Items / Tables / Pictures</dt><dd class="gf-num">{m.text_item_count:,} / {m.table_count:,} / {m.picture_count:,}</dd></div>'
                f'<div class="gf-kv-item"><dt>Document Items Total</dt><dd class="gf-num">{m.item_count:,}</dd></div>'
                f'<div class="gf-kv-item"><dt>Confidence Assessed</dt><dd>{"Yes (" + str(conf.pages_assessed) + "/" + str(conf.total_confidence_pages) + " pages)" if conf.available else "Unavailable"}</dd></div>'
                f'<div class="gf-kv-item"><dt>Confidence Grades (Mean / Low)</dt><dd>{_esc((conf.mean_grade or "unspecified").upper())} / {_esc((conf.low_grade or "unspecified").upper())}</dd></div>'
                f'<div class="gf-kv-item"><dt>Parse / Layout / OCR Scores</dt><dd class="gf-num">{_esc(_format_score(conf.parse_score))} / {_esc(_format_score(conf.layout_score))} / {_esc(_format_score(conf.ocr_score))}</dd></div>'
                f'<div class="gf-kv-item"><dt>Table Score</dt><dd>{_esc(table_score_text)}</dd></div>'
                "</dl>"
                '<h3 class="gf-subsection-title">Errors &amp; Captured Warnings</h3>'
                f"{errors_html}"
                f"{warnings_html}"
                '<h3 class="gf-subsection-title">Docling Stage Timings</h3>'
                f"{timings_html}"
                "</div>"
                "</details>"
            )
        body = f'<div class="gf-details-list">{"".join(panels)}</div>'

    return (
        '<section class="gf-section" aria-labelledby="sec-details">'
        '<h2 id="sec-details" class="gf-section-title">Per-Document Diagnostic Details</h2>'
        f"{body}"
        "</section>"
    )


def _render_config_and_environment(report: BatchAuditReport) -> str:
    env = report.environment
    cfg = report.config_snapshot

    if cfg is None:
        cfg_html = (
            '<p class="gf-muted" style="margin:0">'
            "Effective configuration snapshot was not recorded in this schema "
            f"v{_esc(report.schema_version)} report."
            "</p>"
        )
    else:
        allowed_str = (
            ", ".join(cfg.allowed_formats)
            if cfg.allowed_formats is not None
            else "All supported non-archive local formats"
        )
        timeout_str = (
            f"{cfg.document_timeout_seconds} s"
            if cfg.document_timeout_seconds is not None
            else "None"
        )
        cfg_html = (
            '<dl class="gf-kv-grid">'
            f'<div class="gf-kv-item"><dt>Max File Size</dt><dd class="gf-num">{_esc(_format_bytes(cfg.max_file_size_bytes))}</dd></div>'
            f'<div class="gf-kv-item"><dt>Recursive Discovery</dt><dd>{cfg.recursive}</dd></div>'
            f'<div class="gf-kv-item"><dt>Reject Escaping Symlinks</dt><dd>{cfg.reject_symlinks_outside_root}</dd></div>'
            f'<div class="gf-kv-item"><dt>Allowed Formats</dt><dd>{_esc(allowed_str)}</dd></div>'
            f'<div class="gf-kv-item"><dt>PDF Pipeline / Backend</dt><dd class="gf-mono">{_esc(cfg.pdf_pipeline)} / {_esc(cfg.pdf_backend)}</dd></div>'
            f'<div class="gf-kv-item"><dt>Max Pages / Timeout</dt><dd class="gf-num">{cfg.max_num_pages:,} / {_esc(timeout_str)}</dd></div>'
            f'<div class="gf-kv-item"><dt>OCR / Table Structure</dt><dd>{cfg.do_ocr} / {cfg.do_table_structure}</dd></div>'
            f'<div class="gf-kv-item"><dt>Artifacts Path Configured</dt><dd>{cfg.artifacts_path_configured}</dd></div>'
            f'<div class="gf-kv-item"><dt>Min Mean / Low Grade</dt><dd>{_esc(cfg.min_mean_grade.upper())} / {_esc(cfg.min_low_grade.upper())}</dd></div>'
            f'<div class="gf-kv-item"><dt>Near-Empty Char Threshold</dt><dd class="gf-num">{cfg.near_empty_text_char_threshold}</dd></div>'
            f'<div class="gf-kv-item"><dt>Review on Warnings</dt><dd>{cfg.review_on_warnings}</dd></div>'
            f'<div class="gf-kv-item"><dt>Timings / Warnings Capture</dt><dd>{cfg.capture_timings} / {cfg.capture_warnings}</dd></div>'
            "</dl>"
        )

    env_html = (
        '<dl class="gf-kv-grid">'
        f'<div class="gf-kv-item"><dt>Docling Version</dt><dd class="gf-mono">{_esc(env.docling_version)} ({_esc(env.docling_distribution)})</dd></div>'
        f'<div class="gf-kv-item"><dt>Docling Core Version</dt><dd class="gf-mono">{_esc(env.docling_core_version)}</dd></div>'
        f'<div class="gf-kv-item"><dt>PDF Pipeline / Backend</dt><dd class="gf-mono">{_esc(env.pdf_pipeline)} / {_esc(env.pdf_backend)}</dd></div>'
        f'<div class="gf-kv-item"><dt>Python Version</dt><dd class="gf-mono">{_esc(env.python_version)}</dd></div>'
        f'<div class="gf-kv-item"><dt>Platform</dt><dd class="gf-mono">{_esc(env.platform)}</dd></div>'
        f'<div class="gf-kv-item"><dt>Offline Mode</dt><dd>{env.offline_mode}</dd></div>'
        "</dl>"
    )

    return (
        '<section class="gf-section" aria-labelledby="sec-meta">'
        '<h2 id="sec-meta" class="gf-section-title">Configuration Snapshot &amp; Processing Metadata</h2>'
        '<div class="gf-two-col">'
        '<div><h3 class="gf-subsection-title" style="margin-top:0">Effective Configuration</h3>'
        f"{cfg_html}</div>"
        '<div><h3 class="gf-subsection-title" style="margin-top:0">Execution Environment</h3>'
        f"{env_html}</div>"
        "</div>"
        "</section>"
    )


def _render_limitations_and_footer(report: BatchAuditReport) -> str:
    limitations = (
        '<section class="gf-section" aria-labelledby="sec-limits">'
        '<h2 id="sec-limits" class="gf-section-title">Limitations &amp; Fidelity Disclaimer</h2>'
        '<ul class="gf-msg-list" style="margin-top:0">'
        "<li><strong>PASS semantics:</strong> PASS indicates only that conversion succeeded and no "
        "configured quality heuristic triggered. It does not guarantee extraction fidelity, completeness, "
        "or factual accuracy against the source document.</li>"
        "<li><strong>NOT ASSESSED semantics:</strong> Docling populates confidence scores only in "
        "StandardPdfPipeline. Declarative formats (DOCX, CSV, HTML, Markdown) and NativePdfPipeline "
        "lack confidence grades and therefore evaluate to NOT ASSESSED rather than PASS.</li>"
        "<li><strong>Unimplemented upstream metrics:</strong> Docling 2.154.0 does not implement "
        "<code>table_score</code>; missing metrics are reported as unavailable rather than zero.</li>"
        "<li><strong>Local-first security:</strong> Reports are generated purely from local "
        "<code>BatchAuditReport</code> data without external network calls.</li>"
        "</ul>"
        "</section>"
    )
    footer = (
        '<footer class="gf-footer" role="contentinfo">'
        f"<span><strong>{_esc(report.attribution)}</strong> · Genflow Consulting (MIT License)</span>"
        "<span>Independent product wrapping upstream Docling (MIT License). No document body text embedded.</span>"
        "</footer>"
    )
    return limitations + footer


def render_html_report(report: BatchAuditReport) -> str:
    """Render a self-contained, offline, WCAG-aligned static HTML audit report."""
    anchors = _doc_anchor_map(report.documents)
    title = f"Genflow DocAudit Report — {report.run_id}"

    sections = [
        _render_header(report),
        _render_privacy_notice(report),
        _render_summary_and_distribution(report),
        _render_review_queue(report, anchors),
        _render_rejected_inputs(report),
        _render_inventory_table(report, anchors),
        _render_document_details(report, anchors),
        _render_config_and_environment(report),
        _render_limitations_and_footer(report),
    ]

    return (
        "<!DOCTYPE html>\n"
        '<html lang="en" dir="ltr">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{_esc(title)}</title>\n"
        f"<style>\n{REPORT_CSS}</style>\n"
        "</head>\n"
        "<body>\n"
        '<a class="gf-skip-link" href="#main-content">Skip to main content</a>\n'
        '<main id="main-content" class="gf-container">\n'
        f'{"".join(sections)}\n'
        "</main>\n"
        "</body>\n"
        "</html>\n"
    )


def write_html_report(report: BatchAuditReport, output_path: Path) -> Path:
    """Write the self-contained static HTML audit report to disk."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_html_report(report), encoding="utf-8")
    return output_path
