"""Typed, UI-independent Document Fidelity & RAG-readiness evaluation models."""

from __future__ import annotations

import json
from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

from genflow_docaudit.models import PRODUCT_ATTRIBUTION, PRODUCT_NAME, EnvironmentMetadata

EVALUATION_SCHEMA_VERSION = "1.0.0"
SUPPORTED_EVALUATION_SCHEMA_VERSIONS: frozenset[str] = frozenset({"1.0.0"})


class EvaluationAvailability(str, Enum):
    """Explicit availability state for every document and metric evaluation."""

    ASSESSED = "assessed"
    NOT_ASSESSED = "not_assessed"
    UNAVAILABLE = "unavailable"


class EvaluationMethod(str, Enum):
    """Methodological provenance separating measured GT scores from heuristics."""

    REFERENCE_MEASURED = "reference_measured"
    HEURISTIC_DIAGNOSTIC = "heuristic_diagnostic"
    NOT_EVALUATED = "not_evaluated"


class EvaluationMode(str, Enum):
    """Overall evaluation mode for a run or single document."""

    REFERENCE_BASED = "reference_based"
    REFERENCE_FREE = "reference_free"
    MIXED = "mixed"


class EvaluationReasonCode(str, Enum):
    """Deterministic machine-readable reason codes for evaluation outcomes."""

    # Availability & fallback states
    NO_GROUND_TRUTH = "NO_GROUND_TRUTH"
    PARTIAL_GROUND_TRUTH = "PARTIAL_GROUND_TRUTH"
    CONVERSION_UNUSABLE = "CONVERSION_UNUSABLE"
    UNSUPPORTED_STRUCTURE = "UNSUPPORTED_STRUCTURE"
    NO_TABLES_IN_DOCUMENT = "NO_TABLES_IN_DOCUMENT"
    NO_CHUNKS_EXTRACTED = "NO_CHUNKS_EXTRACTED"
    CHUNKER_FALLBACK_USED = "CHUNKER_FALLBACK_USED"
    PDF_TAG_CHECK_UNAVAILABLE = "PDF_TAG_CHECK_UNAVAILABLE"

    # Mode 2 reference-free structural & RAG-readiness diagnostics
    EMPTY_OR_NEAR_EMPTY_BLOCKS = "EMPTY_OR_NEAR_EMPTY_BLOCKS"
    DUPLICATE_CONTENT_BLOCKS = "DUPLICATE_CONTENT_BLOCKS"
    PUA_OR_REPLACEMENT_CHARS = "PUA_OR_REPLACEMENT_CHARS"
    HEADING_LEVEL_SKIP = "HEADING_LEVEL_SKIP"
    ZERO_HEADINGS_MULTI_PAGE = "ZERO_HEADINGS_MULTI_PAGE"
    UNTAGGED_PDF_STRUCTURE = "UNTAGGED_PDF_STRUCTURE"
    TABLE_MISSING_HEADERS = "TABLE_MISSING_HEADERS"
    TABLE_GRID_IRREGULAR = "TABLE_GRID_IRREGULAR"
    TABLE_HIGH_EMPTY_CELL_RATIO = "TABLE_HIGH_EMPTY_CELL_RATIO"
    CHUNKS_OVERSIZED = "CHUNKS_OVERSIZED"
    CHUNKS_HEADINGLESS = "CHUNKS_HEADINGLESS"
    CHUNKS_FRAGMENTED = "CHUNKS_FRAGMENTED"

    # Mode 1 reference-based outcomes
    REFERENCE_FIDELITY_HIGH = "REFERENCE_FIDELITY_HIGH"
    REFERENCE_TEXT_DIVERGENCE = "REFERENCE_TEXT_DIVERGENCE"
    HEADING_RECALL_LOW = "HEADING_RECALL_LOW"
    HEADING_PRECISION_LOW = "HEADING_PRECISION_LOW"
    HEADING_PARENT_CHAIN_MISMATCH = "HEADING_PARENT_CHAIN_MISMATCH"
    TABLE_DETECTION_INCOMPLETE = "TABLE_DETECTION_INCOMPLETE"
    TABLE_RECORD_MISMATCH = "TABLE_RECORD_MISMATCH"
    TABLE_HEADER_ACCURACY_LOW = "TABLE_HEADER_ACCURACY_LOW"


MetricDimension = Literal[
    "text_fidelity",
    "table_integrity",
    "layout_quality",
    "rag_readiness",
]


class MetricResult(BaseModel):
    """Self-describing metric outcome shared across JSON, CLI, and dashboard."""

    metric_name: str
    dimension: MetricDimension
    value: float | int | bool | None = None
    unit: str | None = None
    availability: EvaluationAvailability
    evaluation_method: EvaluationMethod
    evidence_source: str
    limitations: str
    reason_codes: list[str] = Field(default_factory=list)


class DocumentEvaluation(BaseModel):
    """Complete Document Fidelity & RAG-readiness diagnostics for one document."""

    source_path: str
    source_name: str
    source_sha256: str
    input_format: str | None = None
    conversion_status: str
    evaluation_mode: EvaluationMode
    availability: EvaluationAvailability
    ground_truth_doc_id: str | None = None
    ground_truth_modalities: list[str] = Field(default_factory=list)
    reason_codes: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    metrics: list[MetricResult] = Field(default_factory=list)


class EvaluationConfigSnapshot(BaseModel):
    """Non-secret, path-safe snapshot of effective Stage 7 evaluation settings."""

    ground_truth_configured: bool
    chunker_backend: str
    target_chunk_max_chars: int
    tiny_chunk_min_chars: int
    near_empty_block_chars: int
    duplicate_block_min_chars: int


class EvaluationBatchSummary(BaseModel):
    """Aggregate evaluation counts and throughput summary."""

    total_documents: int
    assessed_documents: int
    not_assessed_documents: int
    unavailable_documents: int
    reference_based_documents: int
    reference_free_documents: int
    mixed_documents: int
    heuristic_warning_count: int
    reference_assessed_metric_count: int
    not_assessed_metric_count: int
    total_pages: int | None = None
    total_duration_seconds: float | None = None
    aggregate_pages_per_sec: float | None = None


class EvaluationReport(BaseModel):
    """Top-level versioned ``evaluation.json`` artifact linked to ``audit.json``."""

    schema_version: str = EVALUATION_SCHEMA_VERSION
    product: str = PRODUCT_NAME
    attribution: str = PRODUCT_ATTRIBUTION
    audit_run_id: str
    audit_schema_version: str
    evaluation_mode: EvaluationMode
    evaluated_at: datetime
    environment: EnvironmentMetadata
    config_snapshot: EvaluationConfigSnapshot
    summary: EvaluationBatchSummary
    documents: list[DocumentEvaluation] = Field(default_factory=list)

    def to_strict_json(self, *, indent: int | None = 2) -> str:
        """Serialize strictly as RFC 8259 JSON with ``allow_nan=False``."""
        payload = self.model_dump(mode="json")
        return json.dumps(payload, indent=indent, allow_nan=False)
