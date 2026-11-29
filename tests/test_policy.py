"""Tests for deterministic audit policy states and precedence."""

from __future__ import annotations

from genflow_docaudit.config import PolicyConfig
from genflow_docaudit.models import (
    CapturedWarning,
    ConfidenceSummary,
    DocumentDiagnostics,
    DocumentMetrics,
    QualityState,
    ReasonCode,
    SanitizedError,
)
from genflow_docaudit.policy import evaluate_policy


def _diag(
    *,
    status: str = "success",
    errors: list[SanitizedError] | None = None,
    warnings: list[CapturedWarning] | None = None,
) -> DocumentDiagnostics:
    errs = errors or []
    warns = warnings or []
    return DocumentDiagnostics(
        source_path="doc.pdf",
        source_name="doc.pdf",
        source_sha256="0" * 64,
        source_size_bytes=1024,
        input_format="pdf",
        conversion_status=status,
        error_count=len(errs),
        errors=errs,
        warning_count=len(warns),
        warnings=warns,
    )


def _metrics(
    *,
    chars: int = 200,
    tables: int = 0,
    pictures: int = 0,
    nonempty: bool = True,
    page_count: int | None = 1,
    conf_available: bool = True,
    mean_grade: str | None = "good",
    low_grade: str | None = "fair",
    pages_assessed: int = 1,
) -> DocumentMetrics:
    return DocumentMetrics(
        page_count=page_count,
        page_count_semantics="paginated" if page_count is not None else "unavailable",
        text_character_count=chars,
        text_item_count=1 if chars else 0,
        table_count=tables,
        picture_count=pictures,
        item_count=1,
        has_nonempty_output=nonempty,
        confidence=ConfidenceSummary(
            available=conf_available,
            mean_grade=mean_grade,
            low_grade=low_grade,
            pages_assessed=pages_assessed,
            total_confidence_pages=pages_assessed,
        ),
        timings_available=False,
    )


def test_policy_pass_when_all_checks_and_confidence_succeed() -> None:
    res = evaluate_policy(_diag(), _metrics())
    assert res.quality_state == QualityState.PASS
    assert res.review_required is False
    assert res.reasons == []


def test_policy_not_assessed_when_confidence_missing_or_unspecified() -> None:
    res_missing = evaluate_policy(
        _diag(),
        _metrics(
            conf_available=False,
            mean_grade="unspecified",
            low_grade="unspecified",
            pages_assessed=0,
        ),
    )
    assert res_missing.quality_state == QualityState.NOT_ASSESSED
    assert res_missing.review_required is False
    assert res_missing.reasons[0].code == ReasonCode.CONFIDENCE_UNAVAILABLE

    res_unspec = evaluate_policy(
        _diag(),
        _metrics(
            conf_available=True,
            mean_grade="unspecified",
            low_grade="unspecified",
            pages_assessed=1,
        ),
    )
    assert res_unspec.quality_state == QualityState.NOT_ASSESSED
    assert res_unspec.reasons[0].code == ReasonCode.CONFIDENCE_UNSPECIFIED


def test_policy_review_for_empty_near_empty_low_confidence_errors_and_warnings() -> None:
    # Empty successful output -> REVIEW (not FAIL, not PASS)
    empty_res = evaluate_policy(
        _diag(),
        _metrics(chars=0, nonempty=False, conf_available=False, pages_assessed=0),
    )
    assert empty_res.quality_state == QualityState.REVIEW
    assert empty_res.review_required is True
    assert empty_res.reasons[0].code == ReasonCode.EMPTY_OUTPUT

    # Near-empty text-only -> REVIEW, but table-only CSV -> NOT_ASSESSED
    near_empty = evaluate_policy(
        _diag(),
        _metrics(chars=10, tables=0, nonempty=True, conf_available=False, pages_assessed=0),
        PolicyConfig(near_empty_text_char_threshold=20),
    )
    assert near_empty.quality_state == QualityState.REVIEW
    assert near_empty.reasons[0].code == ReasonCode.NEAR_EMPTY_OUTPUT

    table_only = evaluate_policy(
        _diag(),
        _metrics(chars=10, tables=1, nonempty=True, conf_available=False, pages_assessed=0),
        PolicyConfig(near_empty_text_char_threshold=20),
    )
    assert table_only.quality_state == QualityState.NOT_ASSESSED

    # Low confidence -> REVIEW
    low_conf = evaluate_policy(_diag(), _metrics(mean_grade="poor", low_grade="poor"))
    assert low_conf.quality_state == QualityState.REVIEW
    assert {r.code for r in low_conf.reasons} == {
        ReasonCode.LOW_CONFIDENCE_MEAN,
        ReasonCode.LOW_CONFIDENCE_LOW_GRADE,
    }

    # Captured backend warning -> REVIEW
    warn_res = evaluate_policy(
        _diag(
            warnings=[
                CapturedWarning(
                    category="WARNING",
                    message="Image cannot be loaded",
                    source="docling_log",
                )
            ]
        ),
        _metrics(),
    )
    assert warn_res.quality_state == QualityState.REVIEW
    assert warn_res.reasons[0].code == ReasonCode.BACKEND_WARNINGS_CAPTURED


def test_policy_precedence_fail_over_review_and_not_assessed() -> None:
    fail_with_review_signals = evaluate_policy(
        _diag(
            status="failure",
            errors=[
                SanitizedError(
                    component_type="pipeline",
                    module_name="Test",
                    category="internal",
                    message="Failed",
                )
            ],
        ),
        _metrics(chars=0, nonempty=False, conf_available=False, pages_assessed=0),
    )
    assert fail_with_review_signals.quality_state == QualityState.FAIL
    assert fail_with_review_signals.review_required is True
    assert fail_with_review_signals.reasons[0].code == ReasonCode.CONVERSION_FAILURE

    skipped_res = evaluate_policy(_diag(status="skipped"), _metrics(chars=0, nonempty=False))
    assert skipped_res.quality_state == QualityState.FAIL
    assert skipped_res.reasons[0].code == ReasonCode.CONVERSION_SKIPPED

    partial_with_missing_conf = evaluate_policy(
        _diag(status="partial_success"),
        _metrics(conf_available=False, pages_assessed=0),
    )
    assert partial_with_missing_conf.quality_state == QualityState.REVIEW
    assert partial_with_missing_conf.reasons[0].code == ReasonCode.PARTIAL_CONVERSION
