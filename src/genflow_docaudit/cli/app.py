"""CLI orchestration, terminal formatting, overwrite checks, and exit codes."""

from __future__ import annotations

import argparse
import os
import sys
import webbrowser
from collections.abc import Callable, Sequence
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import TextIO

from genflow_docaudit.cli.parser import (
    CliArgumentError,
    build_parser,
    format_version_string,
)
from genflow_docaudit.config import (
    AuditConfig,
    DiscoveryConfig,
    EngineConfig,
    PolicyConfig,
)
from genflow_docaudit.dashboard import DashboardConfigError, DashboardServer
from genflow_docaudit.discovery import DiscoveredInput
from genflow_docaudit.engine import AuditEngine
from genflow_docaudit.evaluation import (
    DocumentEvaluation,
    EvaluationConfig,
    EvaluationReport,
    EvaluationRunner,
    GroundTruthLoadError,
)
from genflow_docaudit.models import BatchAuditReport, QualityState
from genflow_docaudit.reports import (
    AuditReportLoadError,
    load_audit_report,
    write_html_report,
    write_review_queue_csv,
)

EXIT_OK = 0
EXIT_QUALITY_GATE = 1
EXIT_USAGE_ERROR = 2
EXIT_INTERNAL_ERROR = 3


def _use_color(stream: TextIO, *, no_color_flag: bool) -> bool:
    if no_color_flag or os.environ.get("NO_COLOR", "") != "":
        return False
    return hasattr(stream, "isatty") and stream.isatty()


def _colorize(text: str, code: str, enabled: bool) -> str:
    if not enabled:
        return text
    return f"\033[{code}m{text}\033[0m"


def _safe_display_path(path: Path) -> str:
    """Return a clean relative or basename display path without leaking host roots."""
    try:
        return path.relative_to(Path.cwd()).as_posix()
    except ValueError:
        return path.name


def _check_overwrite_targets(
    targets: list[Path],
    *,
    overwrite: bool,
    quiet: bool,
    stdin: TextIO,
    stderr: TextIO,
) -> bool:
    existing = [p for p in targets if p.exists()]
    if not existing or overwrite:
        return True

    interactive = (
        hasattr(stdin, "isatty")
        and stdin.isatty()
        and hasattr(stderr, "isatty")
        and stderr.isatty()
        and not quiet
    )
    names = ", ".join(_safe_display_path(p) for p in existing)
    if interactive:
        stderr.write(f"Existing output file(s): {names}. Overwrite? [y/N]: ")
        stderr.flush()
        answer = stdin.readline().strip().lower()
        return answer in {"y", "yes"}

    stderr.write(
        f"Error: Refusing to overwrite existing output file(s): {names}. "
        "Pass --overwrite or choose a different --output-dir.\n"
    )
    return False


def _write_json_report(report: BatchAuditReport, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(report.to_strict_json(indent=2) + "\n", encoding="utf-8")
    return output_path


def _print_audit_summary(
    report: BatchAuditReport,
    written_files: list[tuple[str, Path]],
    *,
    verbose: bool,
    use_color: bool,
    stdout: TextIO,
) -> None:
    s = report.summary
    env = report.environment
    stdout.write(
        f"{format_version_string()}\n"
        f"Mode: Local-only · Offline={env.offline_mode} · "
        f"Pipeline={env.pdf_pipeline}/{env.pdf_backend}\n\n"
        f"Batch Summary (run_id: {report.run_id}, schema: v{report.schema_version})\n"
        f"  Inputs total : {s.input_count} "
        f"(processed: {s.processed_count}, rejected: {s.rejected_count})\n"
        f"  {_colorize('FAIL', '31;1', use_color)}         : {s.fail_count}\n"
        f"  {_colorize('REVIEW', '33;1', use_color)}       : {s.review_count}\n"
        f"  {_colorize('NOT_ASSESSED', '36', use_color)} : {s.not_assessed_count}\n"
        f"  {_colorize('PASS', '32;1', use_color)}         : {s.pass_count}\n"
    )

    flagged = sorted(
        (
            d
            for d in report.documents
            if d.policy.quality_state in {QualityState.FAIL, QualityState.REVIEW}
        ),
        key=lambda d: (
            0 if d.policy.quality_state == QualityState.FAIL else 1,
            d.diagnostics.source_path,
        ),
    )
    if flagged:
        limit = len(flagged) if verbose else 10
        stdout.write("\nAction Queue:\n")
        for doc in flagged[:limit]:
            state_lbl = doc.policy.quality_state.value
            reason_lbl = doc.policy.reasons[0].code.value if doc.policy.reasons else "FLAGGED"
            msg = doc.policy.reasons[0].message if doc.policy.reasons else ""
            stdout.write(f"  [{state_lbl}] {doc.diagnostics.source_path}  {reason_lbl} — {msg}\n")
        if len(flagged) > limit:
            stdout.write(f"  ... and {len(flagged) - limit} more item(s).\n")

    if report.rejected_inputs:
        limit = len(report.rejected_inputs) if verbose else 5
        stdout.write("\nRejected Inputs (Pre-Conversion):\n")
        for rej in report.rejected_inputs[:limit]:
            stdout.write(f"  [{rej.reason_code}] {rej.source_path} — {rej.reason}\n")
        if len(report.rejected_inputs) > limit:
            stdout.write(
                f"  ... and {len(report.rejected_inputs) - limit} more rejected input(s).\n"
            )

    if verbose and report.documents:
        stdout.write("\nDocument Details:\n")
        for doc in report.documents:
            m = doc.metrics
            dur = f"{m.duration_seconds:.3f}s" if m.duration_seconds is not None else "n/a"
            stdout.write(
                f"  {doc.diagnostics.source_path}: state={doc.policy.quality_state.value}, "
                f"status={doc.diagnostics.conversion_status}, "
                f"chars={m.text_character_count}, tables={m.table_count}, "
                f"errors={doc.diagnostics.error_count}, warnings={doc.diagnostics.warning_count}, "
                f"duration={dur}\n"
            )

    if written_files:
        stdout.write("\nOutputs written:\n")
        for label, path in written_files:
            stdout.write(f"  {label:<12}: {_safe_display_path(path)}\n")


def _validate_cli_audit_inputs(raw_paths: list[str], artifacts_path: Path | None) -> None:
    if artifacts_path is not None and not artifacts_path.is_dir():
        raise CliArgumentError(
            f"--artifacts-path does not point to an existing directory: {artifacts_path.name}"
        )

    # Reject completely nonexistent local paths when no remote URI or existing local path exists.
    has_existing_or_uri = any(
        "://" in p or Path(p).exists() or Path(p).is_symlink() for p in raw_paths
    )
    if not has_existing_or_uri:
        raise CliArgumentError("None of the supplied input paths exist on disk.")


def _run_audit(
    args: argparse.Namespace,
    *,
    engine_factory: Callable[[AuditConfig], AuditEngine] | None,
    stdin: TextIO,
    stdout: TextIO,
    stderr: TextIO,
) -> int:
    # Namespace attributes validated by argparse
    paths: list[str] = args.paths
    output_dir_arg: Path | None = args.output_dir
    output_formats_arg: list[str] | None = args.output_format
    stdout_json: bool = args.stdout_json
    overwrite: bool = args.overwrite
    quiet: bool = args.quiet
    verbose: bool = args.verbose
    no_color: bool = args.no_color
    fail_on_review: bool = args.fail_on_review
    artifacts_path: Path | None = args.artifacts_path
    no_timeout: bool = args.no_timeout
    gt_manifest: Path | None = getattr(args, "ground_truth_manifest", None)
    eval_out: Path | None = getattr(args, "eval_out", None)
    run_eval: bool = (
        bool(getattr(args, "run_eval", False)) or gt_manifest is not None or eval_out is not None
    )

    _validate_cli_audit_inputs(paths, artifacts_path)

    eval_runner: EvaluationRunner | None = None
    if run_eval:
        try:
            eval_runner = EvaluationRunner(EvaluationConfig(ground_truth_manifest=gt_manifest))
        except GroundTruthLoadError as exc:
            raise CliArgumentError(str(exc)) from exc

    write_files = not stdout_json or output_dir_arg is not None or output_formats_arg is not None
    selected_formats = (
        list(dict.fromkeys(output_formats_arg))
        if output_formats_arg is not None
        else ["json", "html", "csv"]
    )
    output_dir = output_dir_arg if output_dir_arg is not None else Path("audit-output")

    planned_targets: list[tuple[str, Path]] = []
    if write_files:
        if "json" in selected_formats:
            planned_targets.append(("JSON bundle", output_dir / "audit.json"))
        if "html" in selected_formats:
            planned_targets.append(("HTML report", output_dir / "report.html"))
        if "csv" in selected_formats:
            planned_targets.append(("CSV queue", output_dir / "review-queue.csv"))
    if run_eval and (write_files or eval_out is not None):
        planned_targets.append(("Eval JSON", eval_out or (output_dir / "evaluation.json")))

    if planned_targets and not _check_overwrite_targets(
        [p for _, p in planned_targets],
        overwrite=overwrite,
        quiet=quiet,
        stdin=stdin,
        stderr=stderr,
    ):
        return EXIT_USAGE_ERROR

    allowed_formats_list = args.input_format
    config = AuditConfig(
        discovery=DiscoveryConfig(
            max_file_size_bytes=args.max_file_size,
            recursive=args.recursive,
            allowed_formats=tuple(allowed_formats_list) if allowed_formats_list else None,
        ),
        engine=EngineConfig(
            pdf_pipeline=args.pdf_pipeline,
            pdf_backend=args.pdf_backend,
            max_num_pages=args.max_pages,
            document_timeout_seconds=None if no_timeout else args.timeout,
            do_ocr=args.do_ocr,
            do_table_structure=args.do_table_structure,
            artifacts_path=artifacts_path,
            capture_timings=args.capture_timings,
            capture_warnings=args.capture_warnings,
        ),
        policy=PolicyConfig(
            min_mean_grade=args.min_mean_grade,
            min_low_grade=args.min_low_grade,
            near_empty_text_char_threshold=args.near_empty_chars,
        ),
    )

    def _progress(index: int, total: int, safe_path: str) -> None:
        if quiet:
            return
        stderr.write(f"[{index}/{total}] Auditing {safe_path}\n")
        stderr.flush()

    engine = engine_factory(config) if engine_factory is not None else AuditEngine(config=config)
    doc_evaluations: list[DocumentEvaluation] = []

    def _eval_result_callback(
        item: DiscoveredInput,
        conv_res: object | None,
        audit_doc: object,
    ) -> None:
        if eval_runner is None:
            return
        from docling.datamodel.document import ConversionResult

        from genflow_docaudit.models import DocumentAuditResult

        assert isinstance(audit_doc, DocumentAuditResult)
        typed_conv = conv_res if isinstance(conv_res, ConversionResult) else None
        try:
            doc_eval = eval_runner.evaluate_document(
                source_file_path=item.resolved_path,
                audit_result=audit_doc,
                conv_res=typed_conv,
            )
        except GroundTruthLoadError as exc:
            raise CliArgumentError(str(exc)) from exc
        doc_evaluations.append(doc_eval)

    if eval_runner is not None:
        report = engine.audit_paths(
            paths,
            progress_callback=_progress,
            result_callback=_eval_result_callback,
        )
    else:
        report = engine.audit_paths(paths, progress_callback=_progress)
    eval_report: EvaluationReport | None = (
        eval_runner.finalize_report(
            audit_report=report,
            doc_evaluations=doc_evaluations,
        )
        if eval_runner is not None
        else None
    )

    written: list[tuple[str, Path]] = []
    for label, target in planned_targets:
        if label == "JSON bundle":
            _write_json_report(report, target)
        elif label == "HTML report":
            write_html_report(report, target)
        elif label == "CSV queue":
            write_review_queue_csv(report, target)
        elif label == "Eval JSON" and eval_report is not None:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(eval_report.to_strict_json(indent=2) + "\n", encoding="utf-8")
        written.append((label, target))

    if stdout_json:
        stdout.write(report.to_strict_json(indent=2) + "\n")
        stdout.flush()
    elif not quiet:
        color = _use_color(stdout, no_color_flag=no_color)
        _print_audit_summary(
            report,
            written,
            verbose=verbose,
            use_color=color,
            stdout=stdout,
        )
        if eval_report is not None:
            es = eval_report.summary
            stdout.write(
                f"Evaluation (v{eval_report.schema_version}): "
                f"mode={eval_report.evaluation_mode.value} "
                f"assessed={es.assessed_documents}/{es.total_documents} "
                f"ref_metrics={es.reference_assessed_metric_count} "
                f"heuristic_warnings={es.heuristic_warning_count}\n"
            )

    if report.summary.fail_count > 0:
        return EXIT_QUALITY_GATE
    if fail_on_review and report.summary.review_count > 0:
        return EXIT_QUALITY_GATE
    return EXIT_OK


def _run_report(
    args: argparse.Namespace,
    *,
    stdin: TextIO,
    stdout: TextIO,
    stderr: TextIO,
) -> int:
    audit_json: Path = args.audit_json
    output_dir_arg: Path | None = args.output_dir
    html_out: Path | None = args.html_out
    csv_out: Path | None = args.csv_out
    output_formats_arg: list[str] | None = args.output_format
    overwrite: bool = args.overwrite
    quiet: bool = args.quiet
    verbose: bool = args.verbose

    try:
        report = load_audit_report(audit_json)
    except AuditReportLoadError as exc:
        raise CliArgumentError(str(exc)) from exc

    selected_formats = (
        list(dict.fromkeys(output_formats_arg))
        if output_formats_arg is not None
        else ["html", "csv"]
    )
    base_dir = output_dir_arg if output_dir_arg is not None else audit_json.parent

    planned_targets: list[tuple[str, Path]] = []
    if "html" in selected_formats or html_out is not None:
        planned_targets.append(("HTML report", html_out or (base_dir / "report.html")))
    if "csv" in selected_formats or csv_out is not None:
        planned_targets.append(("CSV queue", csv_out or (base_dir / "review-queue.csv")))

    if not _check_overwrite_targets(
        [p for _, p in planned_targets],
        overwrite=overwrite,
        quiet=quiet,
        stdin=stdin,
        stderr=stderr,
    ):
        return EXIT_USAGE_ERROR

    written: list[tuple[str, Path]] = []
    for label, target in planned_targets:
        if label == "HTML report":
            write_html_report(report, target)
        else:
            write_review_queue_csv(report, target)
        written.append((label, target))

    if not quiet:
        stdout.write(
            f"{format_version_string()}\n"
            f"Loaded audit bundle (run_id: {report.run_id}, schema: v{report.schema_version})\n"
        )
        if verbose:
            s = report.summary
            stdout.write(
                f"  FAIL={s.fail_count} REVIEW={s.review_count} "
                f"NOT_ASSESSED={s.not_assessed_count} PASS={s.pass_count}\n"
            )
        stdout.write("Outputs written:\n")
        for label, path in written:
            stdout.write(f"  {label:<12}: {_safe_display_path(path)}\n")

    return EXIT_OK


def _run_dashboard(
    args: argparse.Namespace,
    *,
    server_factory: Callable[[Path, str, int], DashboardServer] | None,
    stdout: TextIO,
    stderr: TextIO,
) -> int:
    audit_json = Path(args.audit_json)
    host = str(args.host)
    port = int(args.port)
    quiet = bool(args.quiet)
    no_color = bool(args.no_color)
    open_browser = bool(args.open_browser)

    if port < 0 or port > 65535:
        raise CliArgumentError(f"--port must be between 0 and 65535, got {port}.")

    factory = (
        server_factory
        if server_factory is not None
        else (lambda path, h, p: DashboardServer(path, host=h, port=p))
    )

    try:
        server = factory(audit_json, host, port)
    except (DashboardConfigError, AuditReportLoadError) as exc:
        stderr.write(f"Error: {exc}\n")
        return EXIT_USAGE_ERROR
    except OSError as exc:
        stderr.write(f"Error: Unable to start local dashboard on {host}:{port}: {exc}\n")
        return EXIT_INTERNAL_ERROR

    use_color = _use_color(stdout, no_color_flag=no_color)
    if not quiet:
        url_label = _colorize(server.url, "1;34", use_color)
        stdout.write(
            f"{format_version_string()}\n"
            f"Local dashboard serving at {url_label} (loopback only)\n"
            f"Audit bundle: {_safe_display_path(audit_json)}\n"
            f"Press Ctrl+C to stop.\n"
        )
        stdout.flush()

    if open_browser:
        try:
            webbrowser.open(server.url)
        except Exception as exc:  # pragma: no cover - defensive fallback for headless OSes
            stderr.write(f"Warning: Could not open browser automatically: {exc}\n")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        if not quiet:
            stdout.write("\nShutting down local dashboard...\n")
            stdout.flush()
    finally:
        server.stop()

    return EXIT_OK


def main(
    argv: Sequence[str] | None = None,
    *,
    engine_factory: Callable[[AuditConfig], AuditEngine] | None = None,
    dashboard_server_factory: Callable[[Path, str, int], DashboardServer] | None = None,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """CLI entry point returning explicit process exit codes 0, 1, 2, or 3."""
    in_stream = stdin if stdin is not None else sys.stdin
    out_stream = stdout if stdout is not None else sys.stdout
    err_stream = stderr if stderr is not None else sys.stderr

    parser = build_parser()
    try:
        with redirect_stdout(out_stream), redirect_stderr(err_stream):
            args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else EXIT_OK
        return EXIT_OK if code == 0 else EXIT_USAGE_ERROR
    except CliArgumentError as exc:
        err_stream.write(f"Error: {exc}\n")
        return EXIT_USAGE_ERROR

    command = getattr(args, "command", None)
    if command is None:
        parser.print_help(out_stream)
        return EXIT_OK

    try:
        if command == "audit":
            return _run_audit(
                args,
                engine_factory=engine_factory,
                stdin=in_stream,
                stdout=out_stream,
                stderr=err_stream,
            )
        if command == "report":
            return _run_report(
                args,
                stdin=in_stream,
                stdout=out_stream,
                stderr=err_stream,
            )
        if command == "dashboard":
            return _run_dashboard(
                args,
                server_factory=dashboard_server_factory,
                stdout=out_stream,
                stderr=err_stream,
            )
        err_stream.write(f"Error: Unknown command {command!r}.\n")
        return EXIT_USAGE_ERROR
    except CliArgumentError as exc:
        err_stream.write(f"Error: {exc}\n")
        return EXIT_USAGE_ERROR
    except Exception as exc:
        err_stream.write(f"Internal error: {type(exc).__name__}: {exc}\n")
        return EXIT_INTERNAL_ERROR
