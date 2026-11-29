"""Typed, UI-independent audit data models for Genflow DocAudit."""

from __future__ import annotations

import json
from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

AUDIT_SCHEMA_VERSION = "1.1.0"
SUPPORTED_SCHEMA_VERSIONS = frozenset({"1.0.0", "1.1.0"})
PRODUCT_NAME = "genflow-docaudit"
PRODUCT_ATTRIBUTION = "Genflow DocAudit — powered by Docling"


class QualityState(str, Enum):
    """Deterministic document audit classification states."""

    PASS = "PASS"
    REVIEW = "REVIEW"
    FAIL = "FAIL"
    NOT_ASSESSED = "NOT_ASSESSED"


class ReasonCode(str, Enum):
    """Machine-readable, deterministic reason codes explaining audit decisions."""

    # FAIL reasons
    CONVERSION_FAILURE = "CONVERSION_FAILURE"
    CONVERSION_SKIPPED = "CONVERSION_SKIPPED"
    CONVERSION_NOT_COMPLETED = "CONVERSION_NOT_COMPLETED"
    RUNTIME_EXCEPTION = "RUNTIME_EXCEPTION"

    # REVIEW reasons
    PARTIAL_CONVERSION = "PARTIAL_CONVERSION"
    CONVERSION_ERRORS_PRESENT = "CONVERSION_ERRORS_PRESENT"
    EMPTY_OUTPUT = "EMPTY_OUTPUT"
    NEAR_EMPTY_OUTPUT = "NEAR_EMPTY_OUTPUT"
    LOW_CONFIDENCE_MEAN = "LOW_CONFIDENCE_MEAN"
    LOW_CONFIDENCE_LOW_GRADE = "LOW_CONFIDENCE_LOW_GRADE"
    BACKEND_WARNINGS_CAPTURED = "BACKEND_WARNINGS_CAPTURED"
    STRUCTURAL_ANOMALY = "STRUCTURAL_ANOMALY"

    # NOT_ASSESSED reasons
    CONFIDENCE_UNAVAILABLE = "CONFIDENCE_UNAVAILABLE"
    CONFIDENCE_UNSPECIFIED = "CONFIDENCE_UNSPECIFIED"


class PolicyReason(BaseModel):
    """Explicit explanation entry attached to an audit policy outcome."""

    code: ReasonCode
    message: str
    severity: Literal["fail", "review", "info"]


class PolicyResult(BaseModel):
    """Deterministic quality assessment result for a single document."""

    quality_state: QualityState
    review_required: bool
    reasons: list[PolicyReason] = Field(default_factory=list)


class SanitizedError(BaseModel):
    """Structured conversion error with host paths redacted."""

    component_type: str
    module_name: str
    category: str
    page_no: int | None = None
    message: str


class CapturedWarning(BaseModel):
    """Backend or pipeline warning captured during conversion."""

    category: str
    message: str
    source: Literal["python_warning", "docling_log"]
    attributed: bool = True


class ConfidenceSummary(BaseModel):
    """JSON-safe confidence metadata normalized from Docling ConfidenceReport.

    Docling populates confidence scores only in StandardPdfPipeline (and its
    deprecated legacy subclass). Unimplemented or unavailable scores (including
    ``table_score`` in Docling 2.154.0) are represented as ``None`` instead of
    ``NaN``.
    """

    available: bool
    parse_score: float | None = None
    layout_score: float | None = None
    table_score: float | None = None
    ocr_score: float | None = None
    mean_score: float | None = None
    low_score: float | None = None
    mean_grade: str | None = None
    low_grade: str | None = None
    pages_assessed: int = 0
    total_confidence_pages: int = 0


class TimingStage(BaseModel):
    """Timing summary for a single Docling profiling stage."""

    scope: str
    count: int
    total_seconds: float
    mean_seconds: float


class DocumentMetrics(BaseModel):
    """Extracted structural and conversion metrics for one document."""

    page_count: int | None = None
    page_count_semantics: Literal[
        "paginated", "declarative_unpaginated", "unavailable"
    ]
    input_page_count: int | None = None
    converted_page_count: int | None = None
    text_character_count: int
    text_item_count: int
    table_count: int
    picture_count: int
    item_count: int
    has_nonempty_output: bool
    confidence: ConfidenceSummary
    timings_available: bool
    timings: dict[str, TimingStage] = Field(default_factory=dict)
    duration_seconds: float | None = None


class DocumentDiagnostics(BaseModel):
    """Input identity, conversion outcome, errors, and warnings for one document."""

    source_path: str
    source_name: str
    source_sha256: str
    source_size_bytes: int
    input_format: str | None = None
    conversion_status: str
    error_count: int
    errors: list[SanitizedError] = Field(default_factory=list)
    warning_count: int = 0
    warnings: list[CapturedWarning] = Field(default_factory=list)
    warning_attribution_note: str | None = None


class DocumentAuditResult(BaseModel):
    """Complete per-document audit record shared by all product interfaces."""

    diagnostics: DocumentDiagnostics
    metrics: DocumentMetrics
    policy: PolicyResult
    docling_version: str
    extracted_text: str | None = None


class RejectedInputRecord(BaseModel):
    """Record of an input rejected during safe discovery prior to conversion."""

    source_path: str
    source_name: str
    reason_code: str
    reason: str
    duration_seconds: float | None = None


class ConfigSnapshot(BaseModel):
    """Non-secret, path-safe snapshot of effective audit configuration (v1.1.0+)."""

    # Discovery limits and rules
    max_file_size_bytes: int
    recursive: bool
    allowed_formats: list[str] | None = None
    reject_symlinks_outside_root: bool

    # Engine processing limits and audit behavior
    pdf_pipeline: str
    pdf_backend: str
    max_num_pages: int
    document_timeout_seconds: float | None = None
    do_ocr: bool
    do_table_structure: bool
    artifacts_path_configured: bool
    capture_timings: bool
    capture_warnings: bool
    include_absolute_paths: bool
    include_extracted_text: bool

    # Policy thresholds and confidence requirements
    near_empty_text_char_threshold: int
    min_mean_grade: str
    min_low_grade: str
    review_on_warnings: bool
    max_pages_for_review: int | None = None
    min_chars_per_page_warning: float | None = None


class EnvironmentMetadata(BaseModel):
    """Execution environment and Docling dependency metadata for an audit run."""

    product: str = PRODUCT_NAME
    attribution: str = PRODUCT_ATTRIBUTION
    python_version: str
    platform: str
    docling_version: str
    docling_distribution: str
    docling_core_version: str
    pdf_pipeline: str
    pdf_backend: str
    offline_mode: bool


class BatchAuditSummary(BaseModel):
    """Aggregate counts across a batch audit run."""

    input_count: int
    discovered_count: int
    rejected_count: int
    processed_count: int
    pass_count: int
    review_count: int
    not_assessed_count: int
    fail_count: int


class BatchAuditReport(BaseModel):
    """Versioned, strict-JSON audit bundle powering CLI, HTML, and dashboard views."""

    schema_version: str = AUDIT_SCHEMA_VERSION
    product: str = PRODUCT_NAME
    attribution: str = PRODUCT_ATTRIBUTION
    run_id: str
    started_at: datetime
    completed_at: datetime
    environment: EnvironmentMetadata
    config_snapshot: ConfigSnapshot | None = None
    summary: BatchAuditSummary
    rejected_inputs: list[RejectedInputRecord] = Field(default_factory=list)
    documents: list[DocumentAuditResult] = Field(default_factory=list)

    def to_strict_json(self, indent: int | None = 2) -> str:
        """Serialize the report to RFC 8259 compliant JSON, rejecting NaN/Infinity."""
        payload = self.model_dump(mode="json")
        return json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=False,
            indent=indent,
        )
