"""Schema loading and validation for persisted BatchAuditReport and EvaluationReport JSON."""

from __future__ import annotations

import json
from collections.abc import Collection
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from genflow_docaudit.evaluation.models import (
    SUPPORTED_EVALUATION_SCHEMA_VERSIONS,
    EvaluationReport,
)
from genflow_docaudit.models import SUPPORTED_SCHEMA_VERSIONS, BatchAuditReport

DEFAULT_MAX_REPORT_BYTES = 100 * 1024 * 1024  # 100 MiB safety guard


class AuditReportLoadError(ValueError):
    """Raised when an audit report JSON file cannot be loaded or validated."""


class EvaluationReportLoadError(ValueError):
    """Raised when an evaluation.json file cannot be loaded or validated."""


def _read_validated_json_payload(
    path: Path,
    *,
    label: str,
    supported_versions: Collection[str],
    error_cls: type[ValueError],
    max_bytes: int,
) -> dict[str, Any]:
    if not path.exists():
        raise error_cls(f"{label} file does not exist: {path.name}")
    if not path.is_file():
        raise error_cls(f"{label} path is not a regular file: {path.name}")

    try:
        file_size = path.stat().st_size
    except OSError as exc:
        raise error_cls(f"Unable to inspect {label.lower()} file '{path.name}': {exc}") from exc

    if file_size > max_bytes:
        raise error_cls(
            f"{label} '{path.name}' ({file_size} bytes) exceeds maximum supported "
            f"size ({max_bytes} bytes)."
        )

    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise error_cls(f"Unable to read {label.lower()} file '{path.name}': {exc}") from exc

    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise error_cls(f"{label} '{path.name}' is not valid JSON: {exc.msg}") from exc

    if not isinstance(payload, dict):
        raise error_cls(f"{label} '{path.name}' must contain a JSON object at top level.")

    schema_version = payload.get("schema_version")
    if not isinstance(schema_version, str) or not schema_version:
        raise error_cls(f"{label} '{path.name}' is missing a valid 'schema_version' field.")

    if schema_version not in supported_versions:
        supported = ", ".join(sorted(supported_versions))
        raise error_cls(
            f"Unsupported {label.lower()} schema_version {schema_version!r}. "
            f"Supported versions: {supported}."
        )
    return payload


def load_audit_report(
    path: Path,
    *,
    max_bytes: int = DEFAULT_MAX_REPORT_BYTES,
) -> BatchAuditReport:
    """Load and validate a persisted BatchAuditReport JSON file (v1.0.0 or v1.1.0)."""
    payload = _read_validated_json_payload(
        path,
        label="Audit report",
        supported_versions=SUPPORTED_SCHEMA_VERSIONS,
        error_cls=AuditReportLoadError,
        max_bytes=max_bytes,
    )
    try:
        return BatchAuditReport.model_validate(payload)
    except ValidationError as exc:
        raise AuditReportLoadError(
            f"Audit report '{path.name}' failed schema validation: {exc.error_count()} error(s)."
        ) from exc


def load_evaluation_report(
    path: Path,
    *,
    max_bytes: int = DEFAULT_MAX_REPORT_BYTES,
) -> EvaluationReport:
    """Load and validate a persisted EvaluationReport JSON file (schema v1.0.0)."""
    payload = _read_validated_json_payload(
        path,
        label="Evaluation report",
        supported_versions=SUPPORTED_EVALUATION_SCHEMA_VERSIONS,
        error_cls=EvaluationReportLoadError,
        max_bytes=max_bytes,
    )
    try:
        return EvaluationReport.model_validate(payload)
    except ValidationError as exc:
        raise EvaluationReportLoadError(
            f"Evaluation report '{path.name}' failed schema validation: "
            f"{exc.error_count()} error(s)."
        ) from exc
