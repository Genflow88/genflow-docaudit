"""Tests for BatchAuditReport schema v1.0.0 compatibility and v1.1.0 features."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from genflow_docaudit.config import AuditConfig, DiscoveryConfig, EngineConfig, PolicyConfig
from genflow_docaudit.engine import AuditEngine
from genflow_docaudit.models import AUDIT_SCHEMA_VERSION, BatchAuditReport
from genflow_docaudit.reports import AuditReportLoadError, load_audit_report


def _v1_0_0_payload() -> dict[str, object]:
    now = datetime(2026, 11, 29, 4, 0, 0, tzinfo=timezone.utc).isoformat()
    return {
        "schema_version": "1.0.0",
        "product": "genflow-docaudit",
        "attribution": "Genflow DocAudit — powered by Docling",
        "run_id": "legacy-run-100",
        "started_at": now,
        "completed_at": now,
        "environment": {
            "product": "genflow-docaudit",
            "attribution": "Genflow DocAudit — powered by Docling",
            "python_version": "3.12.16",
            "platform": "Linux-x86_64",
            "docling_version": "2.154.0",
            "docling_distribution": "docling-slim",
            "docling_core_version": "2.108.0",
            "pdf_pipeline": "native",
            "pdf_backend": "pypdfium2",
            "offline_mode": True,
        },
        "summary": {
            "input_count": 1,
            "discovered_count": 1,
            "rejected_count": 0,
            "processed_count": 1,
            "pass_count": 0,
            "review_count": 0,
            "not_assessed_count": 1,
            "fail_count": 0,
        },
        "rejected_inputs": [],
        "documents": [
            {
                "diagnostics": {
                    "source_path": "legacy.md",
                    "source_name": "legacy.md",
                    "source_sha256": "a" * 64,
                    "source_size_bytes": 42,
                    "input_format": "md",
                    "conversion_status": "success",
                    "error_count": 0,
                    "errors": [],
                    "warning_count": 0,
                    "warnings": [],
                },
                "metrics": {
                    "page_count": None,
                    "page_count_semantics": "declarative_unpaginated",
                    "text_character_count": 30,
                    "text_item_count": 1,
                    "table_count": 0,
                    "picture_count": 0,
                    "item_count": 1,
                    "has_nonempty_output": True,
                    "confidence": {
                        "available": False,
                        "mean_grade": "unspecified",
                        "low_grade": "unspecified",
                        "pages_assessed": 0,
                        "total_confidence_pages": 0,
                    },
                    "timings_available": False,
                    "timings": {},
                },
                "policy": {
                    "quality_state": "NOT_ASSESSED",
                    "review_required": False,
                    "reasons": [
                        {
                            "code": "CONFIDENCE_UNAVAILABLE",
                            "message": "Confidence metadata is unavailable.",
                            "severity": "info",
                        }
                    ],
                },
                "docling_version": "2.154.0",
            }
        ],
    }


def test_schema_v1_0_0_loads_cleanly_without_fabricating_v1_1_fields(tmp_path: Path) -> None:
    report_path = tmp_path / "legacy_1_0_0.json"
    report_path.write_text(json.dumps(_v1_0_0_payload()), encoding="utf-8")

    loaded = load_audit_report(report_path)
    assert isinstance(loaded, BatchAuditReport)
    assert loaded.schema_version == "1.0.0"
    assert loaded.config_snapshot is None
    assert loaded.documents[0].metrics.duration_seconds is None


def test_schema_v1_1_0_generated_with_config_snapshot_and_duration(tmp_path: Path) -> None:
    sample = tmp_path / "doc.md"
    sample.write_text("# Schema Test\n\nContent for v1.1.0 validation.", encoding="utf-8")
    artifacts_dir = tmp_path / "secret_models_dir"
    artifacts_dir.mkdir()

    config = AuditConfig(
        discovery=DiscoveryConfig(max_file_size_bytes=1024 * 1024),
        engine=EngineConfig(
            pdf_pipeline="native",
            pdf_backend="pypdfium2",
            artifacts_path=artifacts_dir,
        ),
        policy=PolicyConfig(near_empty_text_char_threshold=15, min_mean_grade="good"),
    )
    report = AuditEngine(config=config).audit_paths([sample])

    assert report.schema_version == AUDIT_SCHEMA_VERSION == "1.1.0"
    assert report.config_snapshot is not None
    assert report.config_snapshot.max_file_size_bytes == 1024 * 1024
    assert report.config_snapshot.min_mean_grade == "good"
    assert report.config_snapshot.near_empty_text_char_threshold == 15
    assert report.config_snapshot.artifacts_path_configured is True

    strict_json = report.to_strict_json()
    assert str(artifacts_dir) not in strict_json
    assert report.documents[0].metrics.duration_seconds is not None
    assert report.documents[0].metrics.duration_seconds >= 0.0

    persisted = tmp_path / "audit.json"
    persisted.write_text(strict_json, encoding="utf-8")
    reloaded = load_audit_report(persisted)
    assert reloaded.schema_version == "1.1.0"
    assert reloaded.config_snapshot == report.config_snapshot


def test_load_audit_report_rejects_unsupported_or_invalid_schema(tmp_path: Path) -> None:
    bad_ver = tmp_path / "bad_ver.json"
    payload = _v1_0_0_payload()
    payload["schema_version"] = "9.9.9"
    bad_ver.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(AuditReportLoadError, match="Unsupported audit report schema_version"):
        load_audit_report(bad_ver)

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not-json", encoding="utf-8")
    with pytest.raises(AuditReportLoadError, match="not valid JSON"):
        load_audit_report(bad_json)
