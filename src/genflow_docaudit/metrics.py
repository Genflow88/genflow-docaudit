"""Structural metrics and confidence normalization for Genflow DocAudit."""

from __future__ import annotations

import math
import warnings
from typing import Any, Literal

from docling.datamodel.base_models import (
    ConfidenceReport,
    ConversionStatus,
    InputFormat,
    QualityGrade,
)
from docling.datamodel.document import ConversionResult

from genflow_docaudit.models import (
    ConfidenceSummary,
    DocumentMetrics,
    TimingStage,
)

PAGINATED_FORMATS = frozenset(
    {
        InputFormat.PDF,
        InputFormat.IMAGE,
        InputFormat.METS_GBS,
    }
)


def _nan_to_none(value: Any) -> float | None:
    """Convert None, NaN, or Inf numeric values to None for strict JSON safety."""
    if value is None:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(numeric) or math.isinf(numeric):
        return None
    return numeric


def _grade_to_str(grade: Any) -> str | None:
    if grade is None:
        return None
    if isinstance(grade, QualityGrade):
        return grade.value
    return str(grade)


def extract_confidence(conf_report: ConfidenceReport | None) -> ConfidenceSummary:
    """Normalize Docling confidence scores into a JSON-safe summary.

    Missing or NaN scores are normalized to ``None``. Unimplemented metrics
    (such as ``table_score`` in Docling 2.154.0) are never fabricated as zero.
    """
    if conf_report is None:
        return ConfidenceSummary(
            available=False,
            mean_grade=QualityGrade.UNSPECIFIED.value,
            low_grade=QualityGrade.UNSPECIFIED.value,
            pages_assessed=0,
            total_confidence_pages=0,
        )

    parse_score = _nan_to_none(getattr(conf_report, "parse_score", None))
    layout_score = _nan_to_none(getattr(conf_report, "layout_score", None))
    table_score = _nan_to_none(getattr(conf_report, "table_score", None))
    ocr_score = _nan_to_none(getattr(conf_report, "ocr_score", None))

    # Suppress numpy empty-slice warnings emitted when ConfidenceReport computes
    # mean/low scores over unpopulated NaN fields.
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            category=RuntimeWarning,
            message="Mean of empty slice|All-NaN slice encountered",
        )
        mean_score = _nan_to_none(getattr(conf_report, "mean_score", None))
        low_score = _nan_to_none(getattr(conf_report, "low_score", None))
        mean_grade = _grade_to_str(getattr(conf_report, "mean_grade", None))
        low_grade = _grade_to_str(getattr(conf_report, "low_grade", None))

    pages_dict = getattr(conf_report, "pages", None) or {}
    pages_assessed = 0
    for page_scores in pages_dict.values():
        p_parse = _nan_to_none(getattr(page_scores, "parse_score", None))
        p_layout = _nan_to_none(getattr(page_scores, "layout_score", None))
        p_ocr = _nan_to_none(getattr(page_scores, "ocr_score", None))
        if p_parse is not None or p_layout is not None or p_ocr is not None:
            pages_assessed += 1

    available = pages_assessed > 0 or any(
        score is not None
        for score in (parse_score, layout_score, ocr_score, mean_score, low_score)
    )

    if not available:
        mean_score = None
        low_score = None
        mean_grade = QualityGrade.UNSPECIFIED.value
        low_grade = QualityGrade.UNSPECIFIED.value

    return ConfidenceSummary(
        available=available,
        parse_score=parse_score,
        layout_score=layout_score,
        table_score=table_score,
        ocr_score=ocr_score,
        mean_score=mean_score,
        low_score=low_score,
        mean_grade=mean_grade,
        low_grade=low_grade,
        pages_assessed=pages_assessed,
        total_confidence_pages=len(pages_dict),
    )


def extract_timings(timings_map: dict[str, Any] | None) -> dict[str, TimingStage]:
    """Convert Docling ProfilingItem map into JSON-safe TimingStage models."""
    if not timings_map:
        return {}
    stages: dict[str, TimingStage] = {}
    for key, item in timings_map.items():
        scope_raw = getattr(item, "scope", "document")
        scope = scope_raw.value if hasattr(scope_raw, "value") else str(scope_raw)
        count = int(getattr(item, "count", 0))
        total_val = _nan_to_none(item.total()) if hasattr(item, "total") else None
        avg_val = _nan_to_none(item.avg()) if hasattr(item, "avg") else None
        stages[key] = TimingStage(
            scope=scope,
            count=count,
            total_seconds=total_val if total_val is not None else 0.0,
            mean_seconds=avg_val if avg_val is not None else 0.0,
        )
    return stages


def extract_metrics(
    conv_res: ConversionResult,
    *,
    input_format: InputFormat | None = None,
    duration_seconds: float | None = None,
) -> tuple[DocumentMetrics, str]:
    """Extract structural, confidence, and timing metrics from a ConversionResult.

    Returns a tuple of ``(DocumentMetrics, exported_text)`` so callers can choose
    whether to discard ``exported_text`` per privacy configuration.
    """
    resolved_format = input_format or getattr(conv_res.input, "format", None)
    status = conv_res.status

    doc = getattr(conv_res, "document", None)
    usable_doc = doc is not None and status in {
        ConversionStatus.SUCCESS,
        ConversionStatus.PARTIAL_SUCCESS,
    }

    if usable_doc and doc is not None:
        try:
            exported_text = doc.export_to_text()
        except Exception:
            exported_text = ""
        text_item_count = len(getattr(doc, "texts", []) or [])
        table_count = len(getattr(doc, "tables", []) or [])
        picture_count = len(getattr(doc, "pictures", []) or [])
        try:
            item_count = sum(1 for _ in doc.iterate_items())
        except Exception:
            item_count = text_item_count + table_count + picture_count
    else:
        exported_text = ""
        text_item_count = 0
        table_count = 0
        picture_count = 0
        item_count = 0

    text_character_count = len(exported_text)
    has_nonempty_output = (
        bool(exported_text.strip()) or table_count > 0 or picture_count > 0
    )

    page_count_semantics: Literal["paginated", "declarative_unpaginated", "unavailable"]
    if not usable_doc or doc is None:
        page_count = None
        page_count_semantics = "unavailable"
        input_page_count = None
        converted_page_count = None
    elif resolved_format in PAGINATED_FORMATS:
        page_count = int(doc.num_pages())
        page_count_semantics = "paginated"
        input_page_count = int(getattr(conv_res.input, "page_count", 0))
        converted_page_count = len(getattr(conv_res, "pages", []) or [])
    else:
        # Declarative formats (DOCX, CSV, HTML, Markdown, etc.) do not have
        # rendered pages; Docling's num_pages() == 0 means unpaginated, not zero.
        page_count = None
        page_count_semantics = "declarative_unpaginated"
        input_page_count = None
        converted_page_count = None

    confidence = extract_confidence(getattr(conv_res, "confidence", None))
    timings = extract_timings(getattr(conv_res, "timings", None))

    metrics = DocumentMetrics(
        page_count=page_count,
        page_count_semantics=page_count_semantics,
        input_page_count=input_page_count,
        converted_page_count=converted_page_count,
        text_character_count=text_character_count,
        text_item_count=text_item_count,
        table_count=table_count,
        picture_count=picture_count,
        item_count=item_count,
        has_nonempty_output=has_nonempty_output,
        confidence=confidence,
        timings_available=bool(timings),
        timings=timings,
        duration_seconds=duration_seconds,
    )
    return metrics, exported_text
