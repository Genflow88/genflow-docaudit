"""Deterministic, formula-safe CSV review queue renderer for Genflow DocAudit."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from genflow_docaudit.models import BatchAuditReport, DocumentAuditResult, QualityState

CSV_REVIEW_QUEUE_COLUMNS: tuple[str, ...] = (
    "filename",
    "safe_relative_path",
    "quality_state",
    "conversion_status",
    "reason_codes",
    "reason_explanations",
    "error_count",
    "page_count",
    "text_character_count",
    "confidence_grade",
    "duration_seconds",
)

_STATE_PRIORITY: dict[QualityState, int] = {
    QualityState.FAIL: 0,
    QualityState.REVIEW: 1,
    QualityState.NOT_ASSESSED: 2,
}

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: str) -> str:
    """Neutralize spreadsheet formula injection without mutating source models."""
    if not value:
        return value
    stripped = value.lstrip(" ")
    if value[0] in _FORMULA_PREFIXES or (stripped and stripped[0] in _FORMULA_PREFIXES):
        return f"'{value}"
    return value


def _row_sort_key(doc: DocumentAuditResult) -> tuple[int, str, str, str]:
    priority = _STATE_PRIORITY.get(doc.policy.quality_state, 99)
    return (
        priority,
        doc.diagnostics.source_path,
        doc.diagnostics.source_name,
        doc.diagnostics.source_sha256,
    )


def _format_row(doc: DocumentAuditResult) -> list[str | int]:
    diag = doc.diagnostics
    metrics = doc.metrics
    conf = metrics.confidence

    reason_codes = "; ".join(reason.code.value for reason in doc.policy.reasons)
    reason_explanations = " | ".join(reason.message for reason in doc.policy.reasons)
    confidence_grade = (
        (conf.mean_grade or "") if conf.available else ""
    )

    return [
        sanitize_csv_cell(diag.source_name),
        sanitize_csv_cell(diag.source_path),
        sanitize_csv_cell(doc.policy.quality_state.value),
        sanitize_csv_cell(diag.conversion_status),
        sanitize_csv_cell(reason_codes),
        sanitize_csv_cell(reason_explanations),
        diag.error_count,
        "" if metrics.page_count is None else metrics.page_count,
        metrics.text_character_count,
        sanitize_csv_cell(confidence_grade),
        "" if metrics.duration_seconds is None else f"{metrics.duration_seconds:.6f}",
    ]


def render_review_queue_csv(report: BatchAuditReport) -> str:
    """Render deterministic UTF-8 CSV review queue from BatchAuditReport.

    Includes FAIL, REVIEW, and NOT_ASSESSED records, excludes PASS, and sorts
    deterministically by severity (FAIL > REVIEW > NOT_ASSESSED) then safe path.
    Uses standard RFC 4180 Excel CSV dialect with LF line endings.
    """
    queue_docs = sorted(
        (
            doc
            for doc in report.documents
            if doc.policy.quality_state != QualityState.PASS
        ),
        key=_row_sort_key,
    )

    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, dialect="excel", lineterminator="\n")
    writer.writerow(CSV_REVIEW_QUEUE_COLUMNS)
    for doc in queue_docs:
        writer.writerow(_format_row(doc))
    return buffer.getvalue()


def write_review_queue_csv(report: BatchAuditReport, output_path: Path) -> Path:
    """Write the formula-safe UTF-8 CSV review queue to disk."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    content = render_review_queue_csv(report)
    output_path.write_text(content, encoding="utf-8", newline="")
    return output_path
