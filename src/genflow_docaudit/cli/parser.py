"""Command-line argument parsing for Genflow DocAudit."""

from __future__ import annotations

import argparse
from pathlib import Path

from docling.datamodel.base_models import InputFormat

from genflow_docaudit import __version__
from genflow_docaudit.config import (
    DEFAULT_DOCUMENT_TIMEOUT_SECONDS,
    DEFAULT_MAX_FILE_SIZE_BYTES,
    DEFAULT_MAX_NUM_PAGES,
)
from genflow_docaudit.engine import get_docling_version_info
from genflow_docaudit.models import PRODUCT_ATTRIBUTION

_EXIT_CODES_EPILOG = """\
Default output artifacts (under --output-dir, default ./audit-output):
  audit.json         Strict RFC 8259 BatchAuditReport JSON (schema v1.1.0)
  report.html        Self-contained offline HTML audit report
  review-queue.csv   Formula-safe UTF-8 CSV queue (FAIL, REVIEW, NOT_ASSESSED)

Overwrite policy:
  Existing output files are never silently overwritten. Pass --overwrite for
  non-interactive overwrite; in interactive TTY runs you will be prompted.

Exit codes:
  0  Completed without a quality-gate failure
  1  Quality gate triggered (FAIL always; REVIEW when --fail-on-review is set)
  2  Invalid command, configuration, schema, or invocation
  3  Unexpected operational or internal error
"""


class CliArgumentError(ValueError):
    """Raised on invalid CLI arguments or option values (maps to exit code 2)."""


class _DocAuditArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise CliArgumentError(message)


def _positive_int(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Expected integer, got {raw!r}.") from exc
    if value <= 0:
        raise argparse.ArgumentTypeError(f"Value must be > 0, got {value}.")
    return value


def _non_negative_int(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Expected integer, got {raw!r}.") from exc
    if value < 0:
        raise argparse.ArgumentTypeError(f"Value must be >= 0, got {value}.")
    return value


def _positive_float(raw: str) -> float:
    try:
        value = float(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Expected number, got {raw!r}.") from exc
    if value <= 0.0:
        raise argparse.ArgumentTypeError(f"Value must be > 0, got {value}.")
    return value


def _input_format(raw: str) -> InputFormat:
    normalized = raw.strip().lower()
    try:
        return InputFormat(normalized)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Unsupported input format {raw!r}.") from exc


def format_version_string() -> str:
    """Return concise product and Docling version line."""
    docling_ver, docling_dist, _ = get_docling_version_info()
    return f"genflow-docaudit {__version__} ({PRODUCT_ATTRIBUTION}; {docling_dist} {docling_ver})"


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argparse parser for genflow-docaudit."""
    parser = _DocAuditArgumentParser(
        prog="genflow-docaudit",
        description=(
            f"{PRODUCT_ATTRIBUTION} — local-first document quality diagnostics "
            "for RAG and AI ingestion workflows."
        ),
        epilog=_EXIT_CODES_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=format_version_string(),
    )

    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")

    # --- audit subcommand ---
    audit_parser = subparsers.add_parser(
        "audit",
        help="Run a local document audit and emit JSON, HTML, and CSV artifacts.",
        description="Discover local documents, convert via Docling, and evaluate audit policy.",
        epilog=_EXIT_CODES_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    audit_parser.add_argument(
        "paths",
        nargs="+",
        help="Local file or directory paths to audit (remote URLs are rejected).",
    )
    audit_parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=None,
        help="Directory for generated artifacts (default: ./audit-output).",
    )
    audit_parser.add_argument(
        "--output-format",
        action="append",
        choices=("json", "html", "csv"),
        default=None,
        help="Artifact format(s) to write (repeatable; default: json, html, csv).",
    )
    audit_parser.add_argument(
        "--stdout-json",
        action="store_true",
        help=(
            "Write strict BatchAuditReport JSON to stdout (suppresses human summary on "
            "stdout; omits default file writes unless --output-dir or --output-format is set)."
        ),
    )
    audit_parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Allow overwriting existing output files non-interactively.",
    )
    audit_parser.add_argument(
        "--no-recursive",
        dest="recursive",
        action="store_false",
        default=True,
        help="Do not recurse into subdirectories.",
    )
    audit_parser.add_argument(
        "--max-file-size",
        type=_positive_int,
        default=DEFAULT_MAX_FILE_SIZE_BYTES,
        help=f"Maximum input file size in bytes (default: {DEFAULT_MAX_FILE_SIZE_BYTES}).",
    )
    audit_parser.add_argument(
        "--max-pages",
        type=_positive_int,
        default=DEFAULT_MAX_NUM_PAGES,
        help=f"Maximum pages per paginated document (default: {DEFAULT_MAX_NUM_PAGES}).",
    )
    audit_parser.add_argument(
        "--timeout",
        type=_positive_float,
        default=DEFAULT_DOCUMENT_TIMEOUT_SECONDS,
        help=f"Per-document timeout in seconds (default: {DEFAULT_DOCUMENT_TIMEOUT_SECONDS}).",
    )
    audit_parser.add_argument(
        "--no-timeout",
        action="store_true",
        help="Disable per-document conversion timeout.",
    )
    audit_parser.add_argument(
        "--input-format",
        action="append",
        type=_input_format,
        default=None,
        help="Restrict accepted input format(s) (repeatable, e.g. --input-format pdf).",
    )
    audit_parser.add_argument(
        "--pdf-pipeline",
        choices=("standard", "native"),
        default="standard",
        help="Docling PDF pipeline (default: standard; 'native' is model-free).",
    )
    audit_parser.add_argument(
        "--pdf-backend",
        choices=("auto", "docling_parse", "pypdfium2"),
        default="auto",
        help="PDF backend selection (default: auto).",
    )
    audit_parser.add_argument(
        "--artifacts-path",
        type=Path,
        default=None,
        help="Local directory containing pre-downloaded Docling model artifacts.",
    )
    audit_parser.add_argument(
        "--no-ocr",
        dest="do_ocr",
        action="store_false",
        default=True,
        help="Disable OCR in StandardPdfPipeline.",
    )
    audit_parser.add_argument(
        "--no-table-structure",
        dest="do_table_structure",
        action="store_false",
        default=True,
        help="Disable table structure extraction in StandardPdfPipeline.",
    )
    audit_parser.add_argument(
        "--no-timings",
        dest="capture_timings",
        action="store_false",
        default=True,
        help="Disable Docling stage timing capture.",
    )
    audit_parser.add_argument(
        "--no-warnings",
        dest="capture_warnings",
        action="store_false",
        default=True,
        help="Disable per-document backend warning capture.",
    )
    audit_parser.add_argument(
        "--min-mean-grade",
        choices=("poor", "fair", "good", "excellent"),
        default="fair",
        help="Minimum acceptable confidence mean_grade (default: fair).",
    )
    audit_parser.add_argument(
        "--min-low-grade",
        choices=("poor", "fair", "good", "excellent"),
        default="fair",
        help="Minimum acceptable confidence low_grade (default: fair).",
    )
    audit_parser.add_argument(
        "--near-empty-chars",
        type=_non_negative_int,
        default=20,
        help="Near-empty extracted text character threshold for REVIEW (default: 20).",
    )
    audit_parser.add_argument(
        "--fail-on-review",
        action="store_true",
        help="Trigger quality-gate exit code 1 on REVIEW as well as FAIL.",
    )
    audit_parser.add_argument(
        "--eval",
        dest="run_eval",
        action="store_true",
        help=(
            "Run Stage 7 Document Fidelity & RAG-readiness evaluation over converted outputs "
            "and write evaluation.json alongside audit outputs."
        ),
    )
    audit_parser.add_argument(
        "--ground-truth-manifest",
        type=Path,
        default=None,
        help=("Path to a local vendor-neutral ground-truth manifest JSON (implies --eval)."),
    )
    audit_parser.add_argument(
        "--eval-out",
        type=Path,
        default=None,
        help=(
            "Explicit output path for evaluation.json (default: <output-dir>/evaluation.json; "
            "implies --eval)."
        ),
    )
    audit_parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress terminal progress and summary output.",
    )
    audit_parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Include detailed per-document diagnostics in terminal output.",
    )
    audit_parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI color output (also respects NO_COLOR).",
    )

    # --- report subcommand ---
    report_parser = subparsers.add_parser(
        "report",
        help="Render HTML and/or CSV reports from an existing audit.json without reconverting.",
        description=(
            "Validate an existing BatchAuditReport JSON file (schema v1.0.0 or v1.1.0) "
            "and render static HTML and/or CSV outputs."
        ),
        epilog=_EXIT_CODES_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    report_parser.add_argument(
        "audit_json",
        type=Path,
        help="Path to an existing BatchAuditReport JSON file.",
    )
    report_parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=None,
        help="Directory for generated reports (default: parent directory of audit_json).",
    )
    report_parser.add_argument(
        "--html-out",
        type=Path,
        default=None,
        help="Explicit output path for static HTML report.",
    )
    report_parser.add_argument(
        "--csv-out",
        type=Path,
        default=None,
        help="Explicit output path for CSV review queue.",
    )
    report_parser.add_argument(
        "--output-format",
        action="append",
        choices=("html", "csv"),
        default=None,
        help="Report format(s) to generate (repeatable; default: html, csv).",
    )
    report_parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Allow overwriting existing output files non-interactively.",
    )
    report_parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress terminal summary output.",
    )
    report_parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Show verbose report generation details.",
    )
    report_parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI color output (also respects NO_COLOR).",
    )

    # --- dashboard subcommand ---
    dashboard_parser = subparsers.add_parser(
        "dashboard",
        help="Start the local read-only web dashboard for an existing audit.json.",
        description=(
            "Serve the local-first Genflow DocAudit web dashboard from a validated "
            "BatchAuditReport JSON file (schema v1.0.0 or v1.1.0) on loopback only."
        ),
        epilog=_EXIT_CODES_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    dashboard_parser.add_argument(
        "audit_json",
        type=Path,
        help="Path to an existing BatchAuditReport JSON file.",
    )
    dashboard_parser.add_argument(
        "--host",
        type=str,
        default="127.0.0.1",
        help="Loopback host to bind (default: 127.0.0.1). Non-loopback hosts are rejected.",
    )
    dashboard_parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="TCP port to bind (0..65535; default: 8765; 0 picks an ephemeral port).",
    )
    dashboard_parser.add_argument(
        "--open",
        action="store_true",
        dest="open_browser",
        help="Attempt to open the dashboard URL in your default web browser.",
    )
    dashboard_parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress startup and shutdown status output.",
    )
    dashboard_parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI color output (also respects NO_COLOR).",
    )

    return parser
