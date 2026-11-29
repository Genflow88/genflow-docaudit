"""Tests for CSV review queue rendering, sorting, and formula protection."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

from genflow_docaudit.models import (
    BatchAuditReport,
    BatchAuditSummary,
    ConfidenceSummary,
    DocumentAuditResult,
    DocumentDiagnostics,
    DocumentMetrics,
    EnvironmentMetadata,
    PolicyReason,
    PolicyResult,
    QualityState,
    ReasonCode,
)
from genflow_docaudit.reports.csv_report import (
    CSV_REVIEW_QUEUE_COLUMNS,
    render_review_queue_csv,
    sanitize_csv_cell,
)


def _doc(
    *,
    name: str,
    path: str,
    state: QualityState,
    reason_code: ReasonCode | None = None,
    reason_msg: str = "",
    page_count: int | None = None,
    duration: float | None = None,
    conf_available: bool = False,
    mean_grade: str | None = "unspecified",
) -> DocumentAuditResult:
    reasons = (
        [
            PolicyReason(
                code=reason_code,
                message=reason_msg,
                severity="fail" if state == QualityState.FAIL else "review",
            )
        ]
        if reason_code is not None
        else []
    )
    return DocumentAuditResult(
        diagnostics=DocumentDiagnostics(
            source_path=path,
            source_name=name,
            source_sha256="a" * 64,
            source_size_bytes=123,
            input_format="pdf",
            conversion_status="failure" if state == QualityState.FAIL else "success",
            error_count=1 if state == QualityState.FAIL else 0,
        ),
        metrics=DocumentMetrics(
            page_count=page_count,
            page_count_semantics="paginated" if page_count is not None else "unavailable",
            text_character_count=100,
            text_item_count=1,
            table_count=0,
            picture_count=0,
            item_count=1,
            has_nonempty_output=True,
            confidence=ConfidenceSummary(
                available=conf_available,
                mean_grade=mean_grade,
                low_grade=mean_grade,
            ),
            timings_available=False,
            duration_seconds=duration,
        ),
        policy=PolicyResult(
            quality_state=state,
            review_required=state in {QualityState.FAIL, QualityState.REVIEW},
            reasons=reasons,
        ),
        docling_version="2.154.0",
    )


def test_csv_formula_injection_protection() -> None:
    assert sanitize_csv_cell("=CMD('calc')") == "'=CMD('calc')"
    assert sanitize_csv_cell("+1+1") == "'+1+1"
    assert sanitize_csv_cell("-2+3") == "'-2+3"
    assert sanitize_csv_cell("@SUM(A1:A2)") == "'@SUM(A1:A2)"
    assert sanitize_csv_cell("\t=1") == "'\t=1"
    assert sanitize_csv_cell("  =1") == "'  =1"
    assert sanitize_csv_cell("normal_report.pdf") == "normal_report.pdf"


def test_csv_columns_sorting_pass_exclusion_unicode_and_non_mutation() -> None:
    now = datetime(2026, 11, 29, 5, 0, 0, tzinfo=timezone.utc)
    docs = [
        _doc(
            name="pass.pdf",
            path="a_pass.pdf",
            state=QualityState.PASS,
            conf_available=True,
            mean_grade="good",
        ),
        _doc(
            name="na.docx",
            path="b_na.docx",
            state=QualityState.NOT_ASSESSED,
            reason_code=ReasonCode.CONFIDENCE_UNAVAILABLE,
            reason_msg="No confidence",
        ),
        _doc(
            name="-evil.pdf",
            path="=dir/-evil.pdf",
            state=QualityState.REVIEW,
            reason_code=ReasonCode.EMPTY_OUTPUT,
            reason_msg="@danger",
            duration=0.125,
        ),
        _doc(
            name="تقرير.pdf",
            path="z_fail.pdf",
            state=QualityState.FAIL,
            reason_code=ReasonCode.CONVERSION_FAILURE,
            reason_msg="+bad",
            page_count=None,
            duration=None,
        ),
    ]
    report = BatchAuditReport(
        run_id="csv-test",
        started_at=now,
        completed_at=now,
        environment=EnvironmentMetadata(
            python_version="3.12.16",
            platform="macOS",
            docling_version="2.154.0",
            docling_distribution="docling-slim",
            docling_core_version="2.108.0",
            pdf_pipeline="native",
            pdf_backend="pypdfium2",
            offline_mode=True,
        ),
        summary=BatchAuditSummary(
            input_count=4,
            discovered_count=4,
            rejected_count=0,
            processed_count=4,
            pass_count=1,
            review_count=1,
            not_assessed_count=1,
            fail_count=1,
        ),
        documents=docs,
    )

    csv_text = render_review_queue_csv(report)
    rows = list(csv.reader(io.StringIO(csv_text)))

    assert tuple(rows[0]) == CSV_REVIEW_QUEUE_COLUMNS
    assert len(rows) == 4  # header + 3 non-PASS rows
    assert [row[2] for row in rows[1:]] == ["FAIL", "REVIEW", "NOT_ASSESSED"]

    # Unicode preserved & missing fields empty
    assert rows[1][0] == "تقرير.pdf"
    assert rows[1][5] == "'+bad"
    assert rows[1][7] == ""  # missing page_count
    assert rows[1][10] == ""  # missing duration_seconds

    # Formula prefixes escaped in CSV without mutating canonical report
    assert rows[2][0] == "'-evil.pdf"
    assert rows[2][1] == "'=dir/-evil.pdf"
    assert rows[2][5] == "'@danger"
    assert rows[2][10] == "0.125000"
    assert report.documents[2].diagnostics.source_name == "-evil.pdf"
