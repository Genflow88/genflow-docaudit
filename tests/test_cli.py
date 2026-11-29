"""Tests for Genflow DocAudit CLI commands, exit codes, and report pipeline."""

from __future__ import annotations

import csv
import io
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from genflow_docaudit.cli import (
    EXIT_INTERNAL_ERROR,
    EXIT_OK,
    EXIT_QUALITY_GATE,
    EXIT_USAGE_ERROR,
    main,
)
from genflow_docaudit.models import (
    BatchAuditReport,
    BatchAuditSummary,
    ConfidenceSummary,
    DocumentAuditResult,
    DocumentDiagnostics,
    DocumentMetrics,
    EnvironmentMetadata,
    PolicyReason,
    PolicyResult,
    QualityState,
    ReasonCode,
)


def _stub_report(state: QualityState) -> BatchAuditReport:
    now = datetime(2026, 11, 29, 5, 0, 0, tzinfo=timezone.utc)
    severity_val = (
        "fail"
        if state == QualityState.FAIL
        else "review"
        if state == QualityState.REVIEW
        else "info"
    )
    reasons = (
        []
        if state == QualityState.PASS
        else [
            PolicyReason(
                code=(
                    ReasonCode.CONVERSION_FAILURE
                    if state == QualityState.FAIL
                    else ReasonCode.EMPTY_OUTPUT
                    if state == QualityState.REVIEW
                    else ReasonCode.CONFIDENCE_UNAVAILABLE
                ),
                message=f"Reason for {state.value}",
                severity=severity_val,
            )
        ]
    )
    return BatchAuditReport(
        run_id="cli-stub-run",
        started_at=now,
        completed_at=now,
        environment=EnvironmentMetadata(
            python_version="3.12.16",
            platform="macOS",
            docling_version="2.154.0",
            docling_distribution="docling-slim",
            docling_core_version="2.108.0",
            pdf_pipeline="native",
            pdf_backend="pypdfium2",
            offline_mode=True,
        ),
        summary=BatchAuditSummary(
            input_count=1,
            discovered_count=1,
            rejected_count=0,
            processed_count=1,
            pass_count=1 if state == QualityState.PASS else 0,
            review_count=1 if state == QualityState.REVIEW else 0,
            not_assessed_count=1 if state == QualityState.NOT_ASSESSED else 0,
            fail_count=1 if state == QualityState.FAIL else 0,
        ),
        documents=[
            DocumentAuditResult(
                diagnostics=DocumentDiagnostics(
                    source_path="sample.md",
                    source_name="sample.md",
                    source_sha256="b" * 64,
                    source_size_bytes=50,
                    input_format="md",
                    conversion_status="failure" if state == QualityState.FAIL else "success",
                    error_count=1 if state == QualityState.FAIL else 0,
                ),
                metrics=DocumentMetrics(
                    page_count=None,
                    page_count_semantics="declarative_unpaginated",
                    text_character_count=50,
                    text_item_count=1,
                    table_count=0,
                    picture_count=0,
                    item_count=1,
                    has_nonempty_output=state != QualityState.REVIEW,
                    confidence=ConfidenceSummary(available=state == QualityState.PASS),
                    timings_available=False,
                    duration_seconds=0.01,
                ),
                policy=PolicyResult(
                    quality_state=state,
                    review_required=state in {QualityState.FAIL, QualityState.REVIEW},
                    reasons=reasons,
                ),
                docling_version="2.154.0",
            )
        ],
    )


def _run_cli(
    argv: list[str],
    *,
    engine_factory=None,
    dashboard_server_factory=None,
    stdin_text: str = "",
) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    stdin = io.StringIO(stdin_text)
    code = main(
        argv,
        engine_factory=engine_factory,
        dashboard_server_factory=dashboard_server_factory,
        stdin=stdin,
        stdout=stdout,
        stderr=stderr,
    )
    return code, stdout.getvalue(), stderr.getvalue()


def test_cli_help_version_and_invalid_command() -> None:
    code, out, err = _run_cli(["--help"])
    assert code == EXIT_OK
    assert "audit" in out and "report" in out and "dashboard" in out

    bad_code, _, bad_err = _run_cli(["unknowncmd", "audit.json"])
    assert bad_code == EXIT_USAGE_ERROR
    assert "invalid choice" in bad_err.lower()


def test_cli_dashboard_startup_shutdown_and_validation(tmp_path: Path) -> None:
    from genflow_docaudit.dashboard import DashboardConfigError

    audit_path = tmp_path / "audit.json"
    audit_path.write_text(_stub_report(QualityState.PASS).to_strict_json(), encoding="utf-8")

    # Non-loopback host must be rejected with exit code 2
    code_bad_host, _, err_bad_host = _run_cli(["dashboard", str(audit_path), "--host", "0.0.0.0"])
    assert code_bad_host == EXIT_USAGE_ERROR
    assert "loopback" in err_bad_host.lower()

    # Invalid port must return exit code 2
    code_bad_port, _, err_bad_port = _run_cli(["dashboard", str(audit_path), "--port", "99999"])
    assert code_bad_port == EXIT_USAGE_ERROR
    assert "65535" in err_bad_port

    # Missing audit.json must return exit code 2
    code_missing, _, err_missing = _run_cli(["dashboard", str(tmp_path / "missing.json")])
    assert code_missing == EXIT_USAGE_ERROR
    assert "does not exist" in err_missing.lower()

    # Valid invocation uses factory, logs startup banner, and shuts down cleanly
    events: list[str] = []

    class _FakeServer:
        url = "http://127.0.0.1:43210/"

        def serve_forever(self) -> None:
            events.append("serve")
            raise KeyboardInterrupt()

        def stop(self) -> None:
            events.append("stop")

    def _fake_factory(path: Path, host: str, port: int) -> _FakeServer:
        assert path == audit_json_expected
        assert host == "127.0.0.1"
        assert port == 0
        events.append("create")
        return _FakeServer()

    audit_json_expected = audit_path
    code_ok, out_ok, err_ok = _run_cli(
        ["dashboard", str(audit_path), "--port", "0", "--no-color"],
        dashboard_server_factory=_fake_factory,  # type: ignore[arg-type]
    )
    assert code_ok == EXIT_OK
    assert err_ok == ""
    assert "Genflow DocAudit" in out_ok
    assert "powered by Docling" in out_ok
    assert "http://127.0.0.1:43210/" in out_ok
    assert "Shutting down local dashboard" in out_ok
    assert events == ["create", "serve", "stop"]

    # Explicit bind error surfaces as EXIT_INTERNAL_ERROR (3)
    def _bind_fail_factory(path: Path, host: str, port: int) -> _FakeServer:
        raise OSError("address already in use")

    code_bind, _, err_bind = _run_cli(
        ["dashboard", str(audit_path)],
        dashboard_server_factory=_bind_fail_factory,  # type: ignore[arg-type]
    )
    assert code_bind == 3
    assert "address already in use" in err_bind.lower()

    # DashboardConfigError surfaces as EXIT_USAGE_ERROR (2)
    def _cfg_fail_factory(path: Path, host: str, port: int) -> _FakeServer:
        raise DashboardConfigError("unsafe bind target")

    code_cfg, _, err_cfg = _run_cli(
        ["dashboard", str(audit_path)],
        dashboard_server_factory=_cfg_fail_factory,  # type: ignore[arg-type]
    )
    assert code_cfg == EXIT_USAGE_ERROR
    assert "unsafe bind target" in err_cfg.lower()


def test_cli_invalid_inputs_and_missing_report_return_exit_2(tmp_path: Path) -> None:
    code_missing, _, err_missing = _run_cli(["audit", str(tmp_path / "does_not_exist.pdf")])
    assert code_missing == EXIT_USAGE_ERROR
    assert "do" in err_missing.lower() or "exist" in err_missing.lower()

    code_report, _, err_report = _run_cli(["report", str(tmp_path / "missing.json")])
    assert code_report == EXIT_USAGE_ERROR
    assert "does not exist" in err_report.lower()


def test_cli_exit_codes_0_1_3_and_fail_on_review(tmp_path: Path) -> None:
    sample = tmp_path / "sample.md"
    sample.write_text("# Hello", encoding="utf-8")

    class StubEngine:
        def __init__(self, state: QualityState | None = None, crash: bool = False) -> None:
            self.state = state
            self.crash = crash

        def audit_paths(self, paths, *, progress_callback=None):
            if progress_callback:
                progress_callback(1, 1, "sample.md")
            if self.crash:
                raise RuntimeError("Boom")
            assert self.state is not None
            return _stub_report(self.state)

    # PASS -> 0
    c0, _, _ = _run_cli(
        ["audit", str(sample), "-o", str(tmp_path / "out_pass")],
        engine_factory=lambda _c: StubEngine(QualityState.PASS),
    )
    assert c0 == EXIT_OK

    # NOT_ASSESSED -> 0 even with --fail-on-review
    c_na, _, _ = _run_cli(
        ["audit", str(sample), "-o", str(tmp_path / "out_na"), "--fail-on-review"],
        engine_factory=lambda _c: StubEngine(QualityState.NOT_ASSESSED),
    )
    assert c_na == EXIT_OK

    # REVIEW without --fail-on-review -> 0; with --fail-on-review -> 1 (and writes files!)
    c_rev_0, _, _ = _run_cli(
        ["audit", str(sample), "-o", str(tmp_path / "out_rev0")],
        engine_factory=lambda _c: StubEngine(QualityState.REVIEW),
    )
    assert c_rev_0 == EXIT_OK

    rev1_dir = tmp_path / "out_rev1"
    c_rev_1, _, _ = _run_cli(
        ["audit", str(sample), "-o", str(rev1_dir), "--fail-on-review"],
        engine_factory=lambda _c: StubEngine(QualityState.REVIEW),
    )
    assert c_rev_1 == EXIT_QUALITY_GATE
    assert (rev1_dir / "audit.json").exists()
    assert (rev1_dir / "report.html").exists()
    assert (rev1_dir / "review-queue.csv").exists()

    # FAIL -> 1 and writes files
    fail_dir = tmp_path / "out_fail"
    c_fail, _, _ = _run_cli(
        ["audit", str(sample), "-o", str(fail_dir)],
        engine_factory=lambda _c: StubEngine(QualityState.FAIL),
    )
    assert c_fail == EXIT_QUALITY_GATE
    assert (fail_dir / "audit.json").exists()

    # Unexpected internal error -> 3
    c_err, _, err_txt = _run_cli(
        ["audit", str(sample), "-o", str(tmp_path / "out_crash")],
        engine_factory=lambda _c: StubEngine(crash=True),
    )
    assert c_err == EXIT_INTERNAL_ERROR
    assert "Internal error" in err_txt


def test_cli_stdout_json_quiet_verbose_and_overwrite_policy(tmp_path: Path) -> None:
    sample = tmp_path / "sample.md"
    sample.write_text("# Clean\n\nBody text for CLI.", encoding="utf-8")

    # --stdout-json keeps stdout strictly parseable JSON and sends progress to stderr
    code, out, err = _run_cli(["audit", str(sample), "--pdf-pipeline", "native", "--stdout-json"])
    assert code == EXIT_OK
    parsed = json.loads(out)
    assert parsed["schema_version"] == "1.1.0"
    assert "[1/1] Auditing sample.md" in err

    # --quiet suppresses both progress and summary
    out_dir = tmp_path / "quiet_out"
    code_q, out_q, err_q = _run_cli(
        ["audit", str(sample), "--pdf-pipeline", "native", "-o", str(out_dir), "--quiet"]
    )
    assert code_q == EXIT_OK
    assert out_q == ""
    assert err_q == ""

    # Non-interactive overwrite refused without --overwrite (exit code 2)
    code_no_ov, _, err_no_ov = _run_cli(
        ["audit", str(sample), "--pdf-pipeline", "native", "-o", str(out_dir)]
    )
    assert code_no_ov == EXIT_USAGE_ERROR
    assert "--overwrite" in err_no_ov

    # --overwrite succeeds and --verbose prints Document Details
    code_ov, out_v, _ = _run_cli(
        [
            "audit",
            str(sample),
            "--pdf-pipeline",
            "native",
            "-o",
            str(out_dir),
            "--overwrite",
            "--verbose",
        ]
    )
    assert code_ov == EXIT_OK
    assert "Document Details:" in out_v


def test_integration_audit_and_report_reload_without_reconversion(tmp_path: Path) -> None:
    doc_md = tmp_path / "doc.md"
    doc_md.write_text("# Integration\n\nValid body text.", encoding="utf-8")
    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_text("", encoding="utf-8")

    out_dir = tmp_path / "audit_out"
    code, _, _ = _run_cli(
        [
            "audit",
            str(doc_md),
            str(empty_csv),
            "--pdf-pipeline",
            "native",
            "--pdf-backend",
            "pypdfium2",
            "-o",
            str(out_dir),
        ]
    )
    assert code == EXIT_OK
    audit_json = out_dir / "audit.json"
    assert audit_json.exists()
    assert (out_dir / "report.html").exists()
    assert (out_dir / "review-queue.csv").exists()

    original_json_bytes = audit_json.read_bytes()

    # Reload via `report` subcommand and verify DocumentConverter is NOT invoked
    regen_dir = tmp_path / "regen"
    with patch("docling.document_converter.DocumentConverter") as mock_conv:
        code_rep, out_rep, _ = _run_cli(["report", str(audit_json), "-o", str(regen_dir)])
        assert code_rep == EXIT_OK
        mock_conv.assert_not_called()

    assert audit_json.read_bytes() == original_json_bytes
    assert (regen_dir / "report.html").read_text(encoding="utf-8") == (
        out_dir / "report.html"
    ).read_text(encoding="utf-8")
    assert (regen_dir / "review-queue.csv").read_text(encoding="utf-8") == (
        out_dir / "review-queue.csv"
    ).read_text(encoding="utf-8")

    # Verify CSV excludes PASS and contains empty.csv (REVIEW) + doc.md (NOT_ASSESSED)
    rows = list(csv.reader((regen_dir / "review-queue.csv").open(encoding="utf-8")))
    assert [r[0] for r in rows[1:]] == ["empty.csv", "doc.md"]
    assert not (out_dir / "evaluation.json").exists()


def test_cli_audit_with_eval_and_ground_truth_validation(tmp_path: Path) -> None:
    import hashlib

    doc_html = tmp_path / "brief.html"
    doc_html.write_text(
        "<html><body><h1>Title</h1><h2>1. Intro</h2><p>Clean paragraph.</p></body></html>",
        encoding="utf-8",
    )
    sha = hashlib.sha256(doc_html.read_bytes()).hexdigest()

    # Run --eval without manifest (Mode 2 reference-free)
    eval_out_dir = tmp_path / "with_eval"
    code, out, err = _run_cli(
        [
            "audit",
            str(doc_html),
            "--pdf-pipeline",
            "native",
            "--eval",
            "-o",
            str(eval_out_dir),
        ]
    )
    assert code == EXIT_OK
    assert "Evaluation (v1.0.0): mode=reference_free" in out
    assert (eval_out_dir / "audit.json").exists()
    eval_json = eval_out_dir / "evaluation.json"
    assert eval_json.exists()
    eval_payload = json.loads(eval_json.read_text(encoding="utf-8"))
    assert eval_payload["schema_version"] == "1.0.0"
    assert eval_payload["summary"]["total_documents"] == 1

    # Run with valid ground-truth manifest (Mode 1 + Mode 2 mixed)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "manifest_version": "1.0.0",
                "documents": [
                    {
                        "doc_id": "brief-1",
                        "source_sha256": sha,
                        "source_name": "brief.html",
                        "reference_text": "Title 1. Intro Clean paragraph.",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    eval_gt_dir = tmp_path / "with_gt"
    code_gt, out_gt, _ = _run_cli(
        [
            "audit",
            str(doc_html),
            "--pdf-pipeline",
            "native",
            "--ground-truth-manifest",
            str(manifest),
            "-o",
            str(eval_gt_dir),
        ]
    )
    assert code_gt == EXIT_OK
    assert "mode=mixed" in out_gt
    gt_payload = json.loads((eval_gt_dir / "evaluation.json").read_text(encoding="utf-8"))
    assert gt_payload["summary"]["reference_assessed_metric_count"] >= 1

    # Mismatched manifest hash fails cleanly with EXIT_USAGE_ERROR (2)
    bad_manifest = tmp_path / "bad_manifest.json"
    bad_manifest.write_text(
        json.dumps(
            {
                "manifest_version": "1.0.0",
                "documents": [
                    {
                        "doc_id": "brief-1",
                        "source_sha256": "f" * 64,
                        "source_name": "brief.html",
                        "reference_text": "Other",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    code_bad, _, err_bad = _run_cli(
        [
            "audit",
            str(doc_html),
            "--pdf-pipeline",
            "native",
            "--ground-truth-manifest",
            str(bad_manifest),
            "-o",
            str(tmp_path / "bad_out"),
        ]
    )
    assert code_bad == EXIT_USAGE_ERROR
    assert "mismatch" in err_bad.lower() or "refusing" in err_bad.lower()


def test_python_module_entrypoint_runs() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "genflow_docaudit", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "Genflow DocAudit — powered by Docling" in proc.stdout
