"""Deterministic audit policy evaluation for Genflow DocAudit.

Precedence order: FAIL > REVIEW > NOT_ASSESSED > PASS.
"""

from __future__ import annotations

from docling.datamodel.base_models import ConversionStatus, QualityGrade

from genflow_docaudit.config import PolicyConfig
from genflow_docaudit.models import (
    DocumentDiagnostics,
    DocumentMetrics,
    PolicyReason,
    PolicyResult,
    QualityState,
    ReasonCode,
)

_GRADE_RANK: dict[str, int] = {
    QualityGrade.POOR.value: 0,
    QualityGrade.FAIR.value: 1,
    QualityGrade.GOOD.value: 2,
    QualityGrade.EXCELLENT.value: 3,
}


def evaluate_policy(
    diagnostics: DocumentDiagnostics,
    metrics: DocumentMetrics,
    config: PolicyConfig | None = None,
) -> PolicyResult:
    """Classify one document deterministically with explicit reason codes.

    Precedence:
        1. FAIL: failure, skipped, or incomplete conversion status.
        2. REVIEW: partial success, conversion errors, empty/near-empty output,
           low confidence (when available), captured warnings, or structural anomalies.
        3. NOT_ASSESSED: usable nonempty output where confidence is unavailable
           or unspecified and no higher-priority rule applies.
        4. PASS: successful conversion with nonempty output, no errors/warnings,
           and assessed confidence meeting configured thresholds.
    """
    cfg = config or PolicyConfig()
    reasons: list[PolicyReason] = []
    status = diagnostics.conversion_status

    # --- 1. FAIL checks ---
    if status == ConversionStatus.FAILURE.value:
        reasons.append(
            PolicyReason(
                code=ReasonCode.CONVERSION_FAILURE,
                message="Document conversion failed with status 'failure'.",
                severity="fail",
            )
        )
    elif status == ConversionStatus.SKIPPED.value:
        reasons.append(
            PolicyReason(
                code=ReasonCode.CONVERSION_SKIPPED,
                message="Document was skipped by Docling converter.",
                severity="fail",
            )
        )
    elif status in {ConversionStatus.PENDING.value, ConversionStatus.STARTED.value}:
        reasons.append(
            PolicyReason(
                code=ReasonCode.CONVERSION_NOT_COMPLETED,
                message=f"Document conversion did not complete (status={status!r}).",
                severity="fail",
            )
        )

    is_fail = any(r.severity == "fail" for r in reasons)

    # --- 2. REVIEW checks ---
    if status == ConversionStatus.PARTIAL_SUCCESS.value:
        reasons.append(
            PolicyReason(
                code=ReasonCode.PARTIAL_CONVERSION,
                message="Document conversion completed with status 'partial_success'.",
                severity="review",
            )
        )

    if not is_fail and diagnostics.error_count > 0:
        reasons.append(
            PolicyReason(
                code=ReasonCode.CONVERSION_ERRORS_PRESENT,
                message=f"Conversion recorded {diagnostics.error_count} error(s).",
                severity="review",
            )
        )

    if not is_fail:
        if not metrics.has_nonempty_output:
            reasons.append(
                PolicyReason(
                    code=ReasonCode.EMPTY_OUTPUT,
                    message="Successful conversion produced empty extracted output.",
                    severity="review",
                )
            )
        elif (
            cfg.near_empty_text_char_threshold > 0
            and metrics.table_count == 0
            and metrics.picture_count == 0
            and 0 < metrics.text_character_count <= cfg.near_empty_text_char_threshold
        ):
            reasons.append(
                PolicyReason(
                    code=ReasonCode.NEAR_EMPTY_OUTPUT,
                    message=(
                        f"Extracted text length ({metrics.text_character_count} chars) "
                        f"is at or below threshold ({cfg.near_empty_text_char_threshold})."
                    ),
                    severity="review",
                )
            )

    conf = metrics.confidence
    if not is_fail and conf.available:
        min_mean_rank = _GRADE_RANK[cfg.min_mean_grade]
        min_low_rank = _GRADE_RANK[cfg.min_low_grade]

        if conf.mean_grade in _GRADE_RANK and _GRADE_RANK[conf.mean_grade] < min_mean_rank:
            reasons.append(
                PolicyReason(
                    code=ReasonCode.LOW_CONFIDENCE_MEAN,
                    message=(
                        f"Document confidence mean_grade '{conf.mean_grade}' is below "
                        f"required minimum '{cfg.min_mean_grade}'."
                    ),
                    severity="review",
                )
            )

        if conf.low_grade in _GRADE_RANK and _GRADE_RANK[conf.low_grade] < min_low_rank:
            reasons.append(
                PolicyReason(
                    code=ReasonCode.LOW_CONFIDENCE_LOW_GRADE,
                    message=(
                        f"Document confidence low_grade '{conf.low_grade}' is below "
                        f"required minimum '{cfg.min_low_grade}'."
                    ),
                    severity="review",
                )
            )

    if not is_fail and cfg.review_on_warnings and diagnostics.warning_count > 0:
        reasons.append(
            PolicyReason(
                code=ReasonCode.BACKEND_WARNINGS_CAPTURED,
                message=f"Captured {diagnostics.warning_count} backend/pipeline warning(s).",
                severity="review",
            )
        )

    if not is_fail and metrics.page_count is not None:
        if cfg.max_pages_for_review is not None and metrics.page_count > cfg.max_pages_for_review:
            reasons.append(
                PolicyReason(
                    code=ReasonCode.STRUCTURAL_ANOMALY,
                    message=(
                        f"Page count ({metrics.page_count}) exceeds review threshold "
                        f"({cfg.max_pages_for_review})."
                    ),
                    severity="review",
                )
            )
        if (
            cfg.min_chars_per_page_warning is not None
            and metrics.page_count > 0
            and (metrics.text_character_count / metrics.page_count)
            < cfg.min_chars_per_page_warning
        ):
            avg_chars = metrics.text_character_count / metrics.page_count
            reasons.append(
                PolicyReason(
                    code=ReasonCode.STRUCTURAL_ANOMALY,
                    message=(
                        f"Average text density ({avg_chars:.1f} chars/page) is below "
                        f"threshold ({cfg.min_chars_per_page_warning:.1f} chars/page)."
                    ),
                    severity="review",
                )
            )

    is_review = any(r.severity == "review" for r in reasons)

    # --- 3. NOT_ASSESSED checks ---
    # Missing or unspecified confidence must NEVER yield PASS.
    if not is_fail and not is_review:
        if not conf.available or conf.pages_assessed == 0:
            reasons.append(
                PolicyReason(
                    code=ReasonCode.CONFIDENCE_UNAVAILABLE,
                    message="Confidence metadata is unavailable for this format or pipeline.",
                    severity="info",
                )
            )
        elif (
            conf.mean_grade not in _GRADE_RANK
            or conf.low_grade not in _GRADE_RANK
        ):
            reasons.append(
                PolicyReason(
                    code=ReasonCode.CONFIDENCE_UNSPECIFIED,
                    message=(
                        "Confidence grades are unspecified and cannot support a PASS verdict."
                    ),
                    severity="info",
                )
            )

    # --- 4. Resolve state using strict precedence: FAIL > REVIEW > NOT_ASSESSED > PASS ---
    if is_fail:
        return PolicyResult(
            quality_state=QualityState.FAIL,
            review_required=True,
            reasons=reasons,
        )
    if is_review:
        return PolicyResult(
            quality_state=QualityState.REVIEW,
            review_required=True,
            reasons=reasons,
        )
    if reasons:
        return PolicyResult(
            quality_state=QualityState.NOT_ASSESSED,
            review_required=False,
            reasons=reasons,
        )
    return PolicyResult(
        quality_state=QualityState.PASS,
        review_required=False,
        reasons=[],
    )
