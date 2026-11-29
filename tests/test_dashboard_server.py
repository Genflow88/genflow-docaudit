"""Tests for Genflow DocAudit local loopback dashboard HTTP server and security."""

from __future__ import annotations

import http.client
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest

from genflow_docaudit.dashboard import (
    DashboardConfigError,
    DashboardServer,
    resolve_brand_mark_path,
    validate_loopback_host,
)
from genflow_docaudit.models import (
    BatchAuditReport,
    BatchAuditSummary,
    ConfidenceSummary,
    ConfigSnapshot,
    DocumentAuditResult,
    DocumentDiagnostics,
    DocumentMetrics,
    EnvironmentMetadata,
    PolicyReason,
    PolicyResult,
    QualityState,
    ReasonCode,
    RejectedInputRecord,
    SanitizedError,
)
from genflow_docaudit.reports import AuditReportLoadError


def _make_report(*, schema_version: str = "1.1.0", include_text: bool = False) -> dict[str, Any]:
    now = datetime(2026, 11, 29, 6, 0, 0, tzinfo=timezone.utc)
    report = BatchAuditReport(
        schema_version=schema_version,
        run_id=f"dash-run-{schema_version}",
        started_at=now,
        completed_at=now,
        environment=EnvironmentMetadata(
            python_version="3.12.16",
            platform="macOS-arm64",
            docling_version="2.154.0",
            docling_distribution="docling-slim",
            docling_core_version="2.108.0",
            pdf_pipeline="native",
            pdf_backend="pypdfium2",
            offline_mode=True,
        ),
        config_snapshot=(
            None
            if schema_version == "1.0.0"
            else ConfigSnapshot(
                max_file_size_bytes=50_000_000,
                recursive=True,
                allowed_formats=["pdf", "md"],
                reject_symlinks_outside_root=True,
                pdf_pipeline="native",
                pdf_backend="pypdfium2",
                max_num_pages=200,
                document_timeout_seconds=120.0,
                do_ocr=False,
                do_table_structure=True,
                artifacts_path_configured=False,
                capture_timings=True,
                capture_warnings=True,
                include_absolute_paths=False,
                include_extracted_text=False,
                near_empty_text_char_threshold=10,
                min_mean_grade="good",
                min_low_grade="fair",
                review_on_warnings=True,
                max_pages_for_review=None,
                min_chars_per_page_warning=40.0,
            )
        ),
        summary=BatchAuditSummary(
            input_count=5,
            discovered_count=4,
            rejected_count=1,
            processed_count=4,
            pass_count=1,
            review_count=1,
            not_assessed_count=1,
            fail_count=1,
        ),
        rejected_inputs=[
            RejectedInputRecord(
                source_path="inputs/oversized.pdf",
                source_name="oversized.pdf",
                reason_code="FILE_TOO_LARGE",
                reason="File exceeds configured max size.",
            )
        ],
        documents=[
            DocumentAuditResult(
                diagnostics=DocumentDiagnostics(
                    source_path="inputs/broken.pdf",
                    source_name="broken.pdf",
                    source_sha256="a" * 64,
                    source_size_bytes=1024,
                    input_format="pdf",
                    conversion_status="failure",
                    error_count=1,
                    errors=[
                        SanitizedError(
                            component_type="pdf_backend",
                            module_name="pypdfium2",
                            category="RuntimeError",
                            message="Parser failure",
                        )
                    ],
                ),
                metrics=DocumentMetrics(
                    page_count=0,
                    page_count_semantics="paginated",
                    text_character_count=0,
                    text_item_count=0,
                    table_count=0,
                    picture_count=0,
                    item_count=0,
                    has_nonempty_output=False,
                    confidence=ConfidenceSummary(available=False),
                    timings_available=False,
                    duration_seconds=None if schema_version == "1.0.0" else 0.42,
                ),
                policy=PolicyResult(
                    quality_state=QualityState.FAIL,
                    review_required=True,
                    reasons=[
                        PolicyReason(
                            code=ReasonCode.CONVERSION_FAILURE,
                            message="Docling failed to convert document.",
                            severity="fail",
                        )
                    ],
                ),
                extracted_text="SENSITIVE SECRET BODY TEXT" if include_text else None,
                docling_version="2.154.0",
            ),
            DocumentAuditResult(
                diagnostics=DocumentDiagnostics(
                    source_path="inputs/scanned.pdf",
                    source_name="scanned.pdf",
                    source_sha256="b" * 64,
                    source_size_bytes=2048,
                    input_format="pdf",
                    conversion_status="partial_success",
                    error_count=1,
                    errors=[
                        SanitizedError(
                            component_type="pdf_pipeline",
                            module_name="native",
                            category="Warning",
                            page_no=2,
                            message="Empty page 2",
                        )
                    ],
                ),
                metrics=DocumentMetrics(
                    page_count=2,
                    page_count_semantics="paginated",
                    text_character_count=12,
                    text_item_count=1,
                    table_count=0,
                    picture_count=1,
                    item_count=2,
                    has_nonempty_output=True,
                    confidence=ConfidenceSummary(available=False),
                    timings_available=False,
                    duration_seconds=None if schema_version == "1.0.0" else 1.25,
                ),
                policy=PolicyResult(
                    quality_state=QualityState.REVIEW,
                    review_required=True,
                    reasons=[
                        PolicyReason(
                            code=ReasonCode.NEAR_EMPTY_OUTPUT,
                            message="Low extracted character count per page.",
                            severity="review",
                        )
                    ],
                ),
                docling_version="2.154.0",
            ),
            DocumentAuditResult(
                diagnostics=DocumentDiagnostics(
                    source_path="inputs/notes.md",
                    source_name="notes.md",
                    source_sha256="c" * 64,
                    source_size_bytes=512,
                    input_format="md",
                    conversion_status="success",
                    error_count=0,
                ),
                metrics=DocumentMetrics(
                    page_count=None,
                    page_count_semantics="declarative_unpaginated",
                    text_character_count=180,
                    text_item_count=3,
                    table_count=1,
                    picture_count=0,
                    item_count=4,
                    has_nonempty_output=True,
                    confidence=ConfidenceSummary(available=False),
                    timings_available=False,
                    duration_seconds=None if schema_version == "1.0.0" else 0.03,
                ),
                policy=PolicyResult(
                    quality_state=QualityState.NOT_ASSESSED,
                    review_required=False,
                    reasons=[
                        PolicyReason(
                            code=ReasonCode.CONFIDENCE_UNAVAILABLE,
                            message="Confidence unavailable on non-ML pipeline.",
                            severity="info",
                        )
                    ],
                ),
                docling_version="2.154.0",
            ),
            DocumentAuditResult(
                diagnostics=DocumentDiagnostics(
                    source_path="inputs/clean.pdf",
                    source_name="clean.pdf",
                    source_sha256="d" * 64,
                    source_size_bytes=4096,
                    input_format="pdf",
                    conversion_status="success",
                    error_count=0,
                ),
                metrics=DocumentMetrics(
                    page_count=3,
                    page_count_semantics="paginated",
                    text_character_count=1500,
                    text_item_count=18,
                    table_count=2,
                    picture_count=1,
                    item_count=21,
                    has_nonempty_output=True,
                    confidence=ConfidenceSummary(
                        available=True,
                        mean_score=0.93,
                        low_score=0.81,
                        layout_score=0.95,
                        parse_score=0.91,
                        table_score=0.89,
                        ocr_score=0.90,
                    ),
                    timings_available=True,
                    duration_seconds=None if schema_version == "1.0.0" else 0.88,
                ),
                policy=PolicyResult(
                    quality_state=QualityState.PASS,
                    review_required=False,
                    reasons=[],
                ),
                docling_version="2.154.0",
            ),
        ],
    )
    return json.loads(report.to_strict_json())


def _request(
    base_url: str,
    method: str,
    path: str,
) -> tuple[int, dict[str, str], bytes]:
    parsed = urlsplit(base_url)
    conn = http.client.HTTPConnection(parsed.hostname or "127.0.0.1", parsed.port, timeout=5)
    try:
        conn.request(method, path)
        resp = conn.getresponse()
        headers = {k.lower(): v for k, v in resp.getheaders()}
        body = resp.read()
        return resp.status, headers, body
    finally:
        conn.close()


def test_validate_loopback_host_policy() -> None:
    assert validate_loopback_host("127.0.0.1") == "127.0.0.1"
    assert validate_loopback_host("localhost") == "127.0.0.1"
    assert validate_loopback_host("::1") == "::1"

    for unsafe in ("0.0.0.0", "::", "192.168.1.25", "10.0.0.1", "example.com", ""):
        with pytest.raises(DashboardConfigError):
            validate_loopback_host(unsafe)


def test_server_rejects_invalid_inputs_and_ports(tmp_path: Path) -> None:
    valid_path = tmp_path / "audit.json"
    valid_path.write_text(json.dumps(_make_report()), encoding="utf-8")

    with pytest.raises(DashboardConfigError):
        DashboardServer(valid_path, port=-1)
    with pytest.raises(DashboardConfigError):
        DashboardServer(valid_path, port=70000)
    with pytest.raises(DashboardConfigError):
        DashboardServer(valid_path, host="0.0.0.0")

    missing = tmp_path / "missing.json"
    with pytest.raises(AuditReportLoadError):
        DashboardServer(missing, port=0)

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not-json", encoding="utf-8")
    with pytest.raises(AuditReportLoadError):
        DashboardServer(bad_json, port=0)

    unsupported_schema = tmp_path / "v2.json"
    payload = _make_report()
    payload["schema_version"] = "2.0.0"
    unsupported_schema.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(AuditReportLoadError):
        DashboardServer(unsupported_schema, port=0)


@pytest.mark.parametrize("schema_version", ["1.0.0", "1.1.0"])
def test_server_routes_security_headers_and_sanitization(
    tmp_path: Path,
    schema_version: str,
) -> None:
    audit_path = tmp_path / "audit.json"
    audit_path.write_text(
        json.dumps(_make_report(schema_version=schema_version, include_text=True)),
        encoding="utf-8",
    )
    html_path = tmp_path / "report.html"
    html_path.write_text("<html><body>Static Report</body></html>", encoding="utf-8")
    csv_path = tmp_path / "review-queue.csv"
    csv_path.write_text("source_name,quality_state\nbroken.pdf,FAIL\n", encoding="utf-8")

    server = DashboardServer(audit_path, host="127.0.0.1", port=0)
    server.start_background()
    try:
        # Root HTML & security headers
        status, headers, body = _request(server.url, "GET", "/")
        assert status == 200
        assert "text/html" in headers["content-type"]
        assert "default-src 'self'" in headers["content-security-policy"]
        assert "script-src 'self'" in headers["content-security-policy"]
        assert "frame-ancestors 'none'" in headers["content-security-policy"]
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["x-frame-options"] == "DENY"
        assert headers["referrer-policy"] == "no-referrer"
        assert b"Genflow DocAudit" in body

        # Static CSS & JS modules
        for route, expected_ct in (
            ("/static/styles.css", "text/css"),
            ("/static/app.js", "application/javascript"),
            ("/static/i18n.js", "application/javascript"),
        ):
            st, hdrs, asset = _request(server.url, "GET", route)
            assert st == 200
            assert expected_ct in hdrs["content-type"]
            assert len(asset) > 0

        # HEAD works without body
        st_head, _, body_head = _request(server.url, "HEAD", "/api/report")
        assert st_head == 200
        assert body_head == b""

        # Brand asset exists in repo/package and serves PNG bytes
        mark_path = resolve_brand_mark_path()
        assert mark_path is not None
        st_png, hdrs_png, png_bytes = _request(server.url, "GET", "/assets/genflow-mark.png")
        assert st_png == 200
        assert hdrs_png["content-type"] == "image/png"
        assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")

        # /api/report enforces Cache-Control: no-store and strips extracted_text
        st_api, hdrs_api, raw_api = _request(server.url, "GET", "/api/report")
        assert st_api == 200
        assert hdrs_api["cache-control"] == "no-store"
        report_data = json.loads(raw_api.decode("utf-8"))
        assert report_data["schema_version"] == schema_version
        assert len(report_data["documents"]) == 4
        assert all(doc.get("extracted_text") is None for doc in report_data["documents"])
        assert b"SENSITIVE SECRET BODY TEXT" not in raw_api

        # /api/artifacts & artifact downloads
        st_arts, _, raw_arts = _request(server.url, "GET", "/api/artifacts")
        assert st_arts == 200
        arts = json.loads(raw_arts.decode("utf-8"))
        assert arts["html_available"] is True
        assert arts["csv_available"] is True
        assert arts["html_filename"] == "report.html"
        assert arts["csv_filename"] == "review-queue.csv"
        assert arts["brand_mark_available"] is True

        st_html, hdrs_html, html_body = _request(server.url, "GET", "/artifacts/report.html")
        assert st_html == 200
        assert "inline" in hdrs_html["content-disposition"]
        assert b"Static Report" in html_body

        st_html_dl, hdrs_html_dl, _ = _request(
            server.url, "GET", "/artifacts/report.html?download=1"
        )
        assert st_html_dl == 200
        assert "attachment" in hdrs_html_dl["content-disposition"]

        st_csv, hdrs_csv, csv_body = _request(server.url, "GET", "/artifacts/review-queue.csv")
        assert st_csv == 200
        assert "text/csv" in hdrs_csv["content-type"]
        assert "attachment" in hdrs_csv["content-disposition"]
        assert b"broken.pdf,FAIL" in csv_body

        # Read-only enforcement: non-GET/HEAD methods rejected with 405
        for method in ("POST", "PUT", "DELETE", "PATCH"):
            st_m, hdrs_m, _ = _request(server.url, method, "/api/report")
            assert st_m == 405
            assert hdrs_m.get("allow") == "GET, HEAD"

        # Path traversal & disallowed arbitrary files rejected
        for bad_route in (
            "/etc/passwd",
            "/static/../server.py",
            "/static/%2e%2e/server.py",
            "/static/..%5cserver.py",
            "/artifacts/audit.json",
            "/artifacts/../secret.txt",
            "/nonexistent.js",
        ):
            st_bad, _, _ = _request(server.url, "GET", bad_route)
            assert st_bad in (400, 404)
    finally:
        server.stop()


def test_server_handles_missing_and_symlink_escaping_artifacts(tmp_path: Path) -> None:
    work_dir = tmp_path / "run"
    work_dir.mkdir()
    outside = tmp_path / "secret.html"
    outside.write_text("<html>OUTSIDE SECRET</html>", encoding="utf-8")

    audit_path = work_dir / "audit.json"
    audit_path.write_text(json.dumps(_make_report()), encoding="utf-8")
    (work_dir / "report.html").symlink_to(outside)

    server = DashboardServer(audit_path, host="127.0.0.1", port=0)
    server.start_background()
    try:
        st_arts, _, raw_arts = _request(server.url, "GET", "/api/artifacts")
        assert st_arts == 200
        arts = json.loads(raw_arts.decode("utf-8"))
        assert arts["html_available"] is False
        assert arts["csv_available"] is False
        assert arts["evaluation_available"] is False
        assert arts["html_filename"] is None
        assert arts["csv_filename"] is None
        assert arts["evaluation_filename"] is None

        assert _request(server.url, "GET", "/artifacts/report.html")[0] == 404
        assert _request(server.url, "GET", "/artifacts/review-queue.csv")[0] == 404
        assert _request(server.url, "GET", "/api/evaluation")[0] == 404
        assert _request(server.url, "GET", "/artifacts/evaluation.json")[0] == 404
    finally:
        server.stop()


def test_server_serves_valid_and_rejects_malformed_or_escaping_evaluation_json(
    tmp_path: Path,
) -> None:
    from genflow_docaudit.evaluation.models import (
        DocumentEvaluation,
        EvaluationAvailability,
        EvaluationBatchSummary,
        EvaluationConfigSnapshot,
        EvaluationMethod,
        EvaluationMode,
        EvaluationReport,
        MetricResult,
    )

    report_dict = _make_report()
    audit_path = tmp_path / "audit.json"
    audit_path.write_text(json.dumps(report_dict), encoding="utf-8")

    now = datetime(2026, 11, 29, 8, 0, 0, tzinfo=timezone.utc)
    eval_rep = EvaluationReport(
        audit_run_id=report_dict["run_id"],
        audit_schema_version=report_dict["schema_version"],
        evaluation_mode=EvaluationMode.REFERENCE_FREE,
        evaluated_at=now,
        environment=report_dict["environment"],
        config_snapshot=EvaluationConfigSnapshot(
            ground_truth_configured=False,
            chunker_backend="genflow_docling_tree_fallback",
            target_chunk_max_chars=2000,
            tiny_chunk_min_chars=80,
            near_empty_block_chars=2,
            duplicate_block_min_chars=40,
        ),
        summary=EvaluationBatchSummary(
            total_documents=1,
            assessed_documents=1,
            not_assessed_documents=0,
            unavailable_documents=0,
            reference_based_documents=0,
            reference_free_documents=1,
            mixed_documents=0,
            heuristic_warning_count=0,
            reference_assessed_metric_count=0,
            not_assessed_metric_count=1,
        ),
        documents=[
            DocumentEvaluation(
                source_path="inputs/clean.pdf",
                source_name="clean.pdf",
                source_sha256="d" * 64,
                input_format="pdf",
                conversion_status="success",
                evaluation_mode=EvaluationMode.REFERENCE_FREE,
                availability=EvaluationAvailability.ASSESSED,
                metrics=[
                    MetricResult(
                        metric_name="text_fidelity.nid",
                        dimension="text_fidelity",
                        value=None,
                        unit="score",
                        availability=EvaluationAvailability.NOT_ASSESSED,
                        evaluation_method=EvaluationMethod.NOT_EVALUATED,
                        evidence_source="no_reference_text",
                        limitations="Missing GT.",
                        reason_codes=["NO_GROUND_TRUTH"],
                    )
                ],
            )
        ],
    )
    eval_path = tmp_path / "evaluation.json"
    eval_path.write_text(eval_rep.to_strict_json(), encoding="utf-8")

    server = DashboardServer(audit_path, host="127.0.0.1", port=0)
    server.start_background()
    try:
        st_arts, _, raw_arts = _request(server.url, "GET", "/api/artifacts")
        assert st_arts == 200
        arts = json.loads(raw_arts.decode("utf-8"))
        assert arts["evaluation_available"] is True
        assert arts["evaluation_filename"] == "evaluation.json"
        assert arts["evaluation_error"] is None
        assert arts["evaluation_run_mismatch"] is False

        st_ev, hdrs_ev, body_ev = _request(server.url, "GET", "/api/evaluation")
        assert st_ev == 200
        assert hdrs_ev["cache-control"] == "no-store"
        assert json.loads(body_ev.decode("utf-8"))["audit_run_id"] == report_dict["run_id"]

        st_dl, hdrs_dl, _ = _request(server.url, "GET", "/artifacts/evaluation.json")
        assert st_dl == 200
        assert "attachment" in hdrs_dl["content-disposition"]
    finally:
        server.stop()

    # Malformed evaluation.json surfaces non-fatal evaluation_error and 422 on /api/evaluation
    eval_path.write_text("{malformed", encoding="utf-8")
    bad_srv = DashboardServer(audit_path, host="127.0.0.1", port=0)
    bad_srv.start_background()
    try:
        st_arts2, _, raw_arts2 = _request(bad_srv.url, "GET", "/api/artifacts")
        assert st_arts2 == 200
        arts2 = json.loads(raw_arts2.decode("utf-8"))
        assert arts2["evaluation_available"] is False
        assert arts2["evaluation_error"] is not None
        assert _request(bad_srv.url, "GET", "/api/evaluation")[0] == 422
    finally:
        bad_srv.stop()

    # Symlink-escaping evaluation.json is ignored cleanly
    outside_eval = tmp_path / "outside_eval.json"
    outside_eval.write_text(eval_rep.to_strict_json(), encoding="utf-8")
    sym_dir = tmp_path / "sym_run"
    sym_dir.mkdir()
    sym_audit = sym_dir / "audit.json"
    sym_audit.write_text(json.dumps(report_dict), encoding="utf-8")
    (sym_dir / "evaluation.json").symlink_to(outside_eval)
    sym_srv = DashboardServer(sym_audit, host="127.0.0.1", port=0)
    sym_srv.start_background()
    try:
        arts3 = json.loads(_request(sym_srv.url, "GET", "/api/artifacts")[2].decode("utf-8"))
        assert arts3["evaluation_available"] is False
        assert _request(sym_srv.url, "GET", "/api/evaluation")[0] == 404
    finally:
        sym_srv.stop()
