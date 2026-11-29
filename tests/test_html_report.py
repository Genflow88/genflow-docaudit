"""Tests for static HTML audit report rendering, structure, and security."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from genflow_docaudit.models import (
    BatchAuditReport,
    BatchAuditSummary,
    ConfidenceSummary,
    ConfigSnapshot,
    DocumentAuditResult,
    DocumentDiagnostics,
    DocumentMetrics,
    EnvironmentMetadata,
    PolicyReason,
    PolicyResult,
    QualityState,
    ReasonCode,
    RejectedInputRecord,
    SanitizedError,
)
from genflow_docaudit.reports.html import render_html_report


def _sample_report(
    *,
    with_docs: bool = True,
    with_config_snapshot: bool = True,
) -> BatchAuditReport:
    now = datetime(2026, 11, 29, 5, 0, 0, tzinfo=timezone.utc)
    docs: list[DocumentAuditResult] = []
    if with_docs:
        docs = [
            DocumentAuditResult(
                diagnostics=DocumentDiagnostics(
                    source_path="reports/bad_<script>alert(1)</script>.pdf",
                    source_name="bad_<script>alert(1)</script>.pdf",
                    source_sha256="1" * 64,
                    source_size_bytes=2048,
                    input_format="pdf",
                    conversion_status="failure",
                    error_count=1,
                    errors=[
                        SanitizedError(
                            component_type="document_backend",
                            module_name="PyPdfiumDocumentBackend",
                            category="backend_failure",
                            message="Failed <img src=x onerror=alert(2)>",
                        )
                    ],
                ),
                metrics=DocumentMetrics(
                    page_count=None,
                    page_count_semantics="unavailable",
                    text_character_count=0,
                    text_item_count=0,
                    table_count=0,
                    picture_count=0,
                    item_count=0,
                    has_nonempty_output=False,
                    confidence=ConfidenceSummary(
                        available=False,
                        mean_grade="unspecified",
                        low_grade="unspecified",
                    ),
                    timings_available=False,
                    duration_seconds=0.05,
                ),
                policy=PolicyResult(
                    quality_state=QualityState.FAIL,
                    review_required=True,
                    reasons=[
                        PolicyReason(
                            code=ReasonCode.CONVERSION_FAILURE,
                            message="Conversion failed <b>bad</b>",
                            severity="fail",
                        )
                    ],
                ),
                docling_version="2.154.0",
            ),
            DocumentAuditResult(
                diagnostics=DocumentDiagnostics(
                    source_path="unicode/تقرير_日本語.pdf",
                    source_name="تقرير_日本語.pdf",
                    source_sha256="2" * 64,
                    source_size_bytes=4096,
                    input_format="pdf",
                    conversion_status="success",
                    error_count=0,
                ),
                metrics=DocumentMetrics(
                    page_count=3,
                    page_count_semantics="paginated",
                    input_page_count=3,
                    converted_page_count=3,
                    text_character_count=12,
                    text_item_count=1,
                    table_count=0,
                    picture_count=0,
                    item_count=1,
                    has_nonempty_output=True,
                    confidence=ConfidenceSummary(
                        available=True,
                        parse_score=0.45,
                        layout_score=0.55,
                        table_score=None,
                        ocr_score=None,
                        mean_score=0.50,
                        low_score=0.45,
                        mean_grade="poor",
                        low_grade="poor",
                        pages_assessed=3,
                        total_confidence_pages=3,
                    ),
                    timings_available=False,
                    duration_seconds=0.2,
                ),
                policy=PolicyResult(
                    quality_state=QualityState.REVIEW,
                    review_required=True,
                    reasons=[
                        PolicyReason(
                            code=ReasonCode.LOW_CONFIDENCE_MEAN,
                            message="Confidence mean_grade is poor.",
                            severity="review",
                        )
                    ],
                ),
                docling_version="2.154.0",
            ),
            DocumentAuditResult(
                diagnostics=DocumentDiagnostics(
                    source_path="notes.docx",
                    source_name="notes.docx",
                    source_sha256="3" * 64,
                    source_size_bytes=1024,
                    input_format="docx",
                    conversion_status="success",
                    error_count=0,
                ),
                metrics=DocumentMetrics(
                    page_count=None,
                    page_count_semantics="declarative_unpaginated",
                    text_character_count=300,
                    text_item_count=4,
                    table_count=1,
                    picture_count=0,
                    item_count=5,
                    has_nonempty_output=True,
                    confidence=ConfidenceSummary(
                        available=False,
                        mean_grade="unspecified",
                        low_grade="unspecified",
                    ),
                    timings_available=False,
                    duration_seconds=None,
                ),
                policy=PolicyResult(
                    quality_state=QualityState.NOT_ASSESSED,
                    review_required=False,
                    reasons=[
                        PolicyReason(
                            code=ReasonCode.CONFIDENCE_UNAVAILABLE,
                            message="Confidence unavailable for declarative format.",
                            severity="info",
                        )
                    ],
                ),
                docling_version="2.154.0",
            ),
            DocumentAuditResult(
                diagnostics=DocumentDiagnostics(
                    source_path="verified.pdf",
                    source_name="verified.pdf",
                    source_sha256="4" * 64,
                    source_size_bytes=8192,
                    input_format="pdf",
                    conversion_status="success",
                    error_count=0,
                ),
                metrics=DocumentMetrics(
                    page_count=2,
                    page_count_semantics="paginated",
                    input_page_count=2,
                    converted_page_count=2,
                    text_character_count=2400,
                    text_item_count=15,
                    table_count=1,
                    picture_count=1,
                    item_count=17,
                    has_nonempty_output=True,
                    confidence=ConfidenceSummary(
                        available=True,
                        parse_score=0.95,
                        layout_score=0.91,
                        table_score=None,
                        ocr_score=0.90,
                        mean_score=0.92,
                        low_score=0.90,
                        mean_grade="excellent",
                        low_grade="excellent",
                        pages_assessed=2,
                        total_confidence_pages=2,
                    ),
                    timings_available=False,
                    duration_seconds=0.4,
                ),
                policy=PolicyResult(
                    quality_state=QualityState.PASS,
                    review_required=False,
                    reasons=[],
                ),
                docling_version="2.154.0",
                extracted_text="SECRET_BODY_TEXT_MUST_NEVER_APPEAR_IN_HTML",
            ),
        ]

    cfg = (
        ConfigSnapshot(
            max_file_size_bytes=52_428_800,
            recursive=True,
            allowed_formats=None,
            reject_symlinks_outside_root=True,
            pdf_pipeline="standard",
            pdf_backend="pypdfium2",
            max_num_pages=500,
            document_timeout_seconds=120.0,
            do_ocr=True,
            do_table_structure=True,
            artifacts_path_configured=False,
            capture_timings=True,
            capture_warnings=True,
            include_absolute_paths=False,
            include_extracted_text=False,
            near_empty_text_char_threshold=20,
            min_mean_grade="fair",
            min_low_grade="fair",
            review_on_warnings=True,
        )
        if with_config_snapshot
        else None
    )

    return BatchAuditReport(
        schema_version="1.1.0" if with_config_snapshot else "1.0.0",
        run_id="run-html-test",
        started_at=now,
        completed_at=now,
        environment=EnvironmentMetadata(
            python_version="3.12.16",
            platform="macOS-x86_64",
            docling_version="2.154.0",
            docling_distribution="docling-slim",
            docling_core_version="2.108.0",
            pdf_pipeline="standard",
            pdf_backend="pypdfium2",
            offline_mode=True,
        ),
        config_snapshot=cfg,
        summary=BatchAuditSummary(
            input_count=len(docs) + 1,
            discovered_count=len(docs),
            rejected_count=1,
            processed_count=len(docs),
            pass_count=1 if with_docs else 0,
            review_count=1 if with_docs else 0,
            not_assessed_count=1 if with_docs else 0,
            fail_count=1 if with_docs else 0,
        ),
        rejected_inputs=[
            RejectedInputRecord(
                source_path="bundle.zip",
                source_name="bundle.zip",
                reason_code="ARCHIVE_REJECTED",
                reason="Archive rejected",
            )
        ],
        documents=docs,
    )


def test_html_report_structure_escaping_privacy_and_offline_guarantees() -> None:
    report = _sample_report(with_docs=True, with_config_snapshot=True)
    rendered = render_html_report(report)

    assert rendered.startswith("<!DOCTYPE html>")
    assert '<html lang="en" dir="ltr">' in rendered
    assert "Genflow" in rendered and "DocAudit" in rendered
    assert "Genflow DocAudit — powered by Docling" in rendered
    assert "Batch Summary &amp; Quality Distribution" in rendered
    assert "Review &amp; Failure Queue" in rendered
    assert "Rejected Inputs" in rendered
    assert "Full Document Inventory" in rendered
    assert "Per-Document Diagnostic Details" in rendered
    assert "Configuration Snapshot &amp; Processing Metadata" in rendered
    assert "Limitations &amp; Fidelity Disclaimer" in rendered

    # All four states present
    for label in ("FAIL", "REVIEW", "NOT ASSESSED", "PASS"):
        assert label in rendered

    # Unicode & missing semantics
    assert "تقرير_日本語.pdf" in rendered
    assert "Unpaginated" in rendered
    assert "Not implemented in Docling" in rendered
    assert "Not recorded" in rendered

    # XSS / HTML escaping
    assert "<script>alert(1)</script>" not in rendered
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered
    assert "<img src=x onerror=alert(2)>" not in rendered
    assert "&lt;img src=x onerror=alert(2)&gt;" in rendered

    # Privacy & zero-external-resource rules
    assert "SECRET_BODY_TEXT_MUST_NEVER_APPEAR_IN_HTML" not in rendered
    assert not re.search(r'https?://', rendered)
    assert "<script" not in rendered.lower()
    assert str(Path.home()) not in rendered


def test_html_report_handles_empty_documents_and_v1_0_0_missing_config() -> None:
    report = _sample_report(with_docs=False, with_config_snapshot=False)
    rendered = render_html_report(report)

    assert "No documents were processed in this run." in rendered
    assert "No documents failed conversion or triggered a review heuristic." in rendered
    expected_msg = (
        "Effective configuration snapshot was not recorded in this schema v1.0.0 report."
    )
    assert expected_msg in rendered
