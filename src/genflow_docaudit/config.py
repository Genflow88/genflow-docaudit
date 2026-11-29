"""Configuration models for Genflow DocAudit."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from docling.datamodel.base_models import InputFormat
from docling.datamodel.base_models import QualityGrade as DoclingQualityGrade
from pydantic import BaseModel, Field

DEFAULT_MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50 MiB
DEFAULT_MAX_NUM_PAGES = 500
DEFAULT_DOCUMENT_TIMEOUT_SECONDS = 120.0


class DiscoveryConfig(BaseModel):
    """Settings controlling safe local input discovery and pre-conversion validation."""

    max_file_size_bytes: int = Field(
        default=DEFAULT_MAX_FILE_SIZE_BYTES,
        gt=0,
        description="Maximum allowed input file size in bytes before conversion.",
    )
    recursive: bool = Field(
        default=True,
        description="Whether directory inputs are walked recursively.",
    )
    allowed_formats: tuple[InputFormat, ...] | None = Field(
        default=None,
        description=(
            "Optional allowlist of Docling InputFormat values. When None, all "
            "supported non-archive local document formats are permitted."
        ),
    )
    reject_symlinks_outside_root: bool = Field(
        default=True,
        description="Reject symlinks whose resolved target escapes the permitted input root.",
    )


class EngineConfig(BaseModel):
    """Settings controlling local Docling conversion execution."""

    pdf_pipeline: Literal["standard", "native"] = Field(
        default="standard",
        description=(
            "Docling PDF pipeline to use. 'standard' enables layout/table/OCR models "
            "and confidence scoring (requires docling[standard] or [pdf-ml]). "
            "'native' uses the model-free NativePdfPipeline."
        ),
    )
    pdf_backend: Literal["auto", "docling_parse", "pypdfium2"] = Field(
        default="auto",
        description=(
            "PDF backend selection. 'auto' selects ThreadedDoclingParseDocumentBackend "
            "when docling-parse is installed, otherwise PyPdfiumDocumentBackend."
        ),
    )
    max_num_pages: int = Field(
        default=DEFAULT_MAX_NUM_PAGES,
        gt=0,
        description="Maximum number of pages allowed per paginated document.",
    )
    document_timeout_seconds: float | None = Field(
        default=DEFAULT_DOCUMENT_TIMEOUT_SECONDS,
        gt=0.0,
        description="Per-document conversion timeout in seconds, or None to disable.",
    )
    do_ocr: bool = Field(
        default=True,
        description="Enable OCR in StandardPdfPipeline when PDF models are installed.",
    )
    do_table_structure: bool = Field(
        default=True,
        description="Enable table structure extraction in StandardPdfPipeline.",
    )
    artifacts_path: Path | None = Field(
        default=None,
        description="Local directory containing prefetched Docling model artifacts.",
    )
    capture_timings: bool = Field(
        default=True,
        description="Capture Docling stage timings using scoped debug profiling.",
    )
    capture_warnings: bool = Field(
        default=True,
        description="Capture relevant Docling warnings during single-threaded conversion.",
    )
    include_absolute_paths: bool = Field(
        default=False,
        description="Disabled by default to prevent host filesystem path leakage in reports.",
    )
    include_extracted_text: bool = Field(
        default=False,
        description="Disabled by default so document body text is excluded from audit bundles.",
    )


class PolicyConfig(BaseModel):
    """Thresholds and rules for deterministic document audit state classification."""

    near_empty_text_char_threshold: int = Field(
        default=20,
        ge=0,
        description=(
            "Extracted text character count at or below which a nonempty document "
            "with no tables or pictures triggers REVIEW."
        ),
    )
    min_mean_grade: Literal["poor", "fair", "good", "excellent"] = Field(
        default=DoclingQualityGrade.FAIR.value,
        description="Minimum acceptable document confidence mean_grade to avoid REVIEW.",
    )
    min_low_grade: Literal["poor", "fair", "good", "excellent"] = Field(
        default=DoclingQualityGrade.FAIR.value,
        description="Minimum acceptable document confidence low_grade to avoid REVIEW.",
    )
    review_on_warnings: bool = Field(
        default=True,
        description="Trigger REVIEW when relevant backend warnings are captured.",
    )
    max_pages_for_review: int | None = Field(
        default=None,
        gt=0,
        description="Optional page-count threshold above which REVIEW is triggered.",
    )
    min_chars_per_page_warning: float | None = Field(
        default=None,
        ge=0.0,
        description=(
            "Optional average characters-per-page threshold below which paginated "
            "documents trigger REVIEW."
        ),
    )


class AuditConfig(BaseModel):
    """Top-level configuration bundle for Genflow DocAudit."""

    discovery: DiscoveryConfig = Field(default_factory=DiscoveryConfig)
    engine: EngineConfig = Field(default_factory=EngineConfig)
    policy: PolicyConfig = Field(default_factory=PolicyConfig)
