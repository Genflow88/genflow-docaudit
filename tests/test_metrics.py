"""Tests for structural metrics and confidence normalization."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
from docling.datamodel.base_models import (
    ConfidenceReport,
    ConversionStatus,
    InputFormat,
    PageConfidenceScores,
)
from docling.datamodel.document import ConversionResult
from docling_core.types.doc import DoclingDocument, TableCell, TableData

from genflow_docaudit.metrics import extract_confidence, extract_metrics


def test_extract_confidence_normalizes_nan_and_missing_table_score() -> None:
    report = ConfidenceReport(
        parse_score=0.86,
        layout_score=0.84,
        table_score=np.nan,
        ocr_score=np.nan,
        pages={
            1: PageConfidenceScores(
                parse_score=0.86,
                layout_score=0.84,
                table_score=np.nan,
                ocr_score=np.nan,
            )
        },
    )
    summary = extract_confidence(report)
    assert summary.available is True
    assert summary.parse_score == 0.86
    assert summary.layout_score == 0.84
    assert summary.table_score is None
    assert summary.ocr_score is None
    assert summary.mean_score is not None
    assert summary.low_score is not None
    assert summary.mean_grade == "good"
    assert summary.pages_assessed == 1


def test_extract_confidence_handles_all_nan_as_unspecified() -> None:
    empty_report = ConfidenceReport()
    summary = extract_confidence(empty_report)
    assert summary.available is False
    assert summary.parse_score is None
    assert summary.layout_score is None
    assert summary.table_score is None
    assert summary.ocr_score is None
    assert summary.mean_score is None
    assert summary.low_score is None
    assert summary.mean_grade == "unspecified"
    assert summary.low_grade == "unspecified"
    assert summary.pages_assessed == 0


def test_extract_metrics_for_table_only_document_and_unpaginated_semantics() -> None:
    doc = DoclingDocument(name="table_only")
    table_data = TableData(
        num_rows=2,
        num_cols=2,
        table_cells=[
            TableCell(
                start_row_offset_idx=0,
                end_row_offset_idx=1,
                start_col_offset_idx=0,
                end_col_offset_idx=1,
                text="Header",
            ),
            TableCell(
                start_row_offset_idx=1,
                end_row_offset_idx=2,
                start_col_offset_idx=0,
                end_col_offset_idx=1,
                text="Value",
            ),
        ],
    )
    doc.add_table(data=table_data)

    fake_input = SimpleNamespace(
        format=InputFormat.CSV,
        page_count=0,
        file=Path("table.csv"),
    )
    conv_res = ConversionResult.model_construct(
        input=fake_input,
        status=ConversionStatus.SUCCESS,
        document=doc,
        errors=[],
        pages=[],
        timings={},
        confidence=ConfidenceReport(),
    )

    metrics, exported_text = extract_metrics(conv_res, input_format=InputFormat.CSV)
    assert metrics.page_count is None
    assert metrics.page_count_semantics == "declarative_unpaginated"
    assert metrics.text_item_count == 0
    assert metrics.table_count == 1
    assert metrics.text_character_count == len(exported_text)
    assert metrics.text_character_count > 0
    assert metrics.has_nonempty_output is True
    assert metrics.timings_available is False
    assert metrics.timings == {}


def test_extract_metrics_paginated_pdf_vs_failed() -> None:
    doc = DoclingDocument(name="two_pager")
    doc.add_page(page_no=1, size={"width": 612, "height": 792})
    doc.add_page(page_no=2, size={"width": 612, "height": 792})
    doc.add_text(label="paragraph", text="Page content")

    fake_input = SimpleNamespace(format=InputFormat.PDF, page_count=2, file=Path("a.pdf"))
    ok_res = ConversionResult.model_construct(
        input=fake_input,
        status=ConversionStatus.SUCCESS,
        document=doc,
        errors=[],
        pages=[object(), object()],
        timings={},
        confidence=ConfidenceReport(),
    )
    metrics_ok, _ = extract_metrics(ok_res, input_format=InputFormat.PDF)
    assert metrics_ok.page_count == 2
    assert metrics_ok.page_count_semantics == "paginated"
    assert metrics_ok.input_page_count == 2
    assert metrics_ok.converted_page_count == 2

    fail_res = ConversionResult.model_construct(
        input=fake_input,
        status=ConversionStatus.FAILURE,
        document=DoclingDocument(name="dummy"),
        errors=[],
        pages=[],
        timings={},
        confidence=ConfidenceReport(),
    )
    metrics_fail, _ = extract_metrics(fail_res, input_format=InputFormat.PDF)
    assert metrics_fail.page_count is None
    assert metrics_fail.page_count_semantics == "unavailable"
    assert metrics_fail.has_nonempty_output is False
