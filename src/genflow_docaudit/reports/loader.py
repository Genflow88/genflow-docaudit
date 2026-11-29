"""Schema loading and validation for persisted BatchAuditReport JSON files."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from genflow_docaudit.models import SUPPORTED_SCHEMA_VERSIONS, BatchAuditReport

DEFAULT_MAX_REPORT_BYTES = 100 * 1024 * 1024  # 100 MiB safety guard


class AuditReportLoadError(ValueError):
    """Raised when an audit report JSON file cannot be loaded or validated."""


def load_audit_report(
    path: Path,
    *,
    max_bytes: int = DEFAULT_MAX_REPORT_BYTES,
) -> BatchAuditReport:
    """Load and validate a persisted BatchAuditReport JSON file (v1.0.0 or v1.1.0)."""
    if not path.exists():
        raise AuditReportLoadError(f"Audit report file does not exist: {path.name}")
    if not path.is_file():
        raise AuditReportLoadError(f"Audit report path is not a regular file: {path.name}")

    try:
        file_size = path.stat().st_size
    except OSError as exc:
        raise AuditReportLoadError(
            f"Unable to inspect audit report file '{path.name}': {exc}"
        ) from exc

    if file_size > max_bytes:
        raise AuditReportLoadError(
            f"Audit report '{path.name}' ({file_size} bytes) exceeds maximum supported "
            f"size ({max_bytes} bytes)."
        )

    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise AuditReportLoadError(
            f"Unable to read audit report file '{path.name}': {exc}"
        ) from exc

    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise AuditReportLoadError(
            f"Audit report '{path.name}' is not valid JSON: {exc.msg}"
        ) from exc

    if not isinstance(payload, dict):
        raise AuditReportLoadError(
            f"Audit report '{path.name}' must contain a JSON object at top level."
        )

    schema_version = payload.get("schema_version")
    if not isinstance(schema_version, str) or not schema_version:
        raise AuditReportLoadError(
            f"Audit report '{path.name}' is missing a valid 'schema_version' field."
        )

    if schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        supported = ", ".join(sorted(SUPPORTED_SCHEMA_VERSIONS))
        raise AuditReportLoadError(
            f"Unsupported audit report schema_version {schema_version!r}. "
            f"Supported versions: {supported}."
        )

    try:
        return BatchAuditReport.model_validate(payload)
    except ValidationError as exc:
        raise AuditReportLoadError(
            f"Audit report '{path.name}' failed schema validation: {exc.error_count()} error(s)."
        ) from exc
