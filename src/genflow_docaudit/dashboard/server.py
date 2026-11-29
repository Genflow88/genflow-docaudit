"""Local loopback-only HTTP server for the Genflow DocAudit web dashboard."""

from __future__ import annotations

import ipaddress
import json
import logging
import socket
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from genflow_docaudit.evaluation.models import EvaluationReport
from genflow_docaudit.models import BatchAuditReport
from genflow_docaudit.reports.loader import (
    EvaluationReportLoadError,
    load_audit_report,
    load_evaluation_report,
)

_log = logging.getLogger(__name__)

_STATIC_DIR = Path(__file__).resolve().parent / "static"

_CSP_HEADER = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'; "
    "form-action 'none'"
)

_ALLOWED_STATIC_FILES: dict[str, tuple[str, str]] = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/static/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/static/app.js": ("app.js", "application/javascript; charset=utf-8"),
    "/static/i18n.js": ("i18n.js", "application/javascript; charset=utf-8"),
}


class DashboardConfigError(ValueError):
    """Raised on unsafe host binding or invalid dashboard configuration."""


def validate_loopback_host(host: str) -> str:
    """Validate that the bind host is strictly a loopback address or localhost."""
    cleaned = host.strip()
    if not cleaned:
        raise DashboardConfigError("Dashboard host must not be empty.")
    if cleaned.lower() == "localhost":
        return "127.0.0.1"
    try:
        ip_obj = ipaddress.ip_address(cleaned)
    except ValueError as exc:
        raise DashboardConfigError(
            f"Refusing non-loopback host {host!r}. Only '127.0.0.1', '::1', or 'localhost' "
            "are permitted."
        ) from exc

    if ip_obj.is_unspecified or not ip_obj.is_loopback:
        raise DashboardConfigError(
            f"Refusing non-loopback host {host!r}. The local dashboard must bind "
            "strictly to a loopback address."
        )
    return str(ip_obj)


def resolve_brand_mark_path() -> Path | None:
    """Locate the official Genflow mark PNG without inventing or fetching replacements."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "assets" / "brand" / "genflow-mark.png"
        if candidate.is_file() and not candidate.is_symlink():
            return candidate
    packaged = _STATIC_DIR / "genflow-mark.png"
    if packaged.is_file() and not packaged.is_symlink():
        return packaged
    return None


def _sanitize_report_for_dashboard(report: BatchAuditReport) -> BatchAuditReport:
    """Return a copy guaranteed to exclude extracted document text."""
    if all(doc.extracted_text is None for doc in report.documents):
        return report
    sanitized_docs = [
        doc.model_copy(update={"extracted_text": None}) if doc.extracted_text is not None else doc
        for doc in report.documents
    ]
    return report.model_copy(update={"documents": sanitized_docs})


def _resolve_sibling_artifact(audit_json_path: Path, filename: str) -> Path | None:
    """Safely resolve a validated sibling report artifact next to audit_json_path."""
    try:
        base_dir = audit_json_path.resolve(strict=True).parent
        candidate = base_dir / filename
        if not candidate.exists() or candidate.is_symlink() or not candidate.is_file():
            return None
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(base_dir)
        return resolved
    except (OSError, ValueError):
        return None


def _is_unsafe_raw_path(raw_path: str) -> bool:
    decoded = unquote(raw_path)
    return (
        "\x00" in raw_path
        or "\x00" in decoded
        or "\\" in raw_path
        or "\\" in decoded
        or ".." in raw_path.split("/")
        or ".." in decoded.split("/")
    )


class _LoopbackHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_cls: type[BaseHTTPRequestHandler],
        *,
        app_state: _DashboardAppState,
    ) -> None:
        if ":" in server_address[0]:
            self.address_family = socket.AF_INET6
        self.app_state = app_state
        super().__init__(server_address, handler_cls)


class _DashboardAppState:
    def __init__(
        self,
        *,
        audit_json_path: Path,
        report: BatchAuditReport,
    ) -> None:
        self.audit_json_path = audit_json_path.resolve()
        self.report = _sanitize_report_for_dashboard(report)
        self.report_json_bytes = self.report.to_strict_json(indent=None).encode("utf-8")
        self.brand_mark_path = resolve_brand_mark_path()
        self.evaluation_report: EvaluationReport | None = None
        self.evaluation_json_bytes: bytes | None = None
        self.evaluation_error: str | None = None
        self.evaluation_run_mismatch: bool = False
        self._load_sibling_evaluation()

    def _load_sibling_evaluation(self) -> None:
        eval_path = _resolve_sibling_artifact(self.audit_json_path, "evaluation.json")
        if eval_path is None:
            return
        try:
            loaded = load_evaluation_report(eval_path)
        except EvaluationReportLoadError as exc:
            _log.warning("Invalid sibling evaluation.json ignored: %s", exc)
            self.evaluation_error = str(exc)
            return
        self.evaluation_report = loaded
        self.evaluation_json_bytes = loaded.to_strict_json(indent=None).encode("utf-8")
        self.evaluation_run_mismatch = loaded.audit_run_id != self.report.run_id

    def sibling_artifacts(self) -> dict[str, Path | None]:
        return {
            "html": _resolve_sibling_artifact(self.audit_json_path, "report.html"),
            "csv": _resolve_sibling_artifact(self.audit_json_path, "review-queue.csv"),
            "eval": _resolve_sibling_artifact(self.audit_json_path, "evaluation.json"),
        }


class _DashboardRequestHandler(BaseHTTPRequestHandler):
    server: _LoopbackHTTPServer

    def log_message(self, format: str, *args: Any) -> None:
        _log.debug("dashboard http: " + format, *args)

    def _send_security_headers(self) -> None:
        self.send_header("Content-Security-Policy", _CSP_HEADER)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        *,
        extra_headers: dict[str, str] | None = None,
        head_only: bool = False,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self._send_security_headers()
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        if not head_only and body:
            self.wfile.write(body)

    def _send_json_error(
        self, status: HTTPStatus, message: str, *, head_only: bool = False
    ) -> None:
        payload = json.dumps({"error": message}, allow_nan=False).encode("utf-8")
        extra_headers = {"Allow": "GET, HEAD"} if status == HTTPStatus.METHOD_NOT_ALLOWED else None
        self._send_bytes(
            status.value,
            payload,
            "application/json; charset=utf-8",
            extra_headers=extra_headers,
            head_only=head_only,
        )

    def do_HEAD(self) -> None:
        self._handle_request(head_only=True)

    def do_GET(self) -> None:
        self._handle_request(head_only=False)

    def do_POST(self) -> None:
        self._send_json_error(HTTPStatus.METHOD_NOT_ALLOWED, "Method not allowed.")

    def do_PUT(self) -> None:
        self._send_json_error(HTTPStatus.METHOD_NOT_ALLOWED, "Method not allowed.")

    def do_DELETE(self) -> None:
        self._send_json_error(HTTPStatus.METHOD_NOT_ALLOWED, "Method not allowed.")

    def do_PATCH(self) -> None:
        self._send_json_error(HTTPStatus.METHOD_NOT_ALLOWED, "Method not allowed.")

    def do_OPTIONS(self) -> None:
        self._send_json_error(HTTPStatus.METHOD_NOT_ALLOWED, "Method not allowed.")

    def _handle_request(self, *, head_only: bool) -> None:
        parsed = urlsplit(self.path)
        raw_path = parsed.path

        if _is_unsafe_raw_path(raw_path):
            self._send_json_error(
                HTTPStatus.BAD_REQUEST, "Invalid request path.", head_only=head_only
            )
            return

        state = self.server.app_state

        if raw_path in _ALLOWED_STATIC_FILES:
            filename, content_type = _ALLOWED_STATIC_FILES[raw_path]
            file_path = (_STATIC_DIR / filename).resolve()
            if not file_path.is_file() or file_path.parent != _STATIC_DIR:
                self._send_json_error(HTTPStatus.NOT_FOUND, "Asset not found.", head_only=head_only)
                return
            self._send_bytes(
                HTTPStatus.OK.value,
                file_path.read_bytes(),
                content_type,
                head_only=head_only,
            )
            return

        if raw_path == "/assets/genflow-mark.png":
            mark = state.brand_mark_path
            if mark is None or not mark.is_file():
                self._send_json_error(
                    HTTPStatus.NOT_FOUND, "Brand mark unavailable.", head_only=head_only
                )
                return
            self._send_bytes(
                HTTPStatus.OK.value,
                mark.read_bytes(),
                "image/png",
                head_only=head_only,
            )
            return

        if raw_path == "/api/report":
            self._send_bytes(
                HTTPStatus.OK.value,
                state.report_json_bytes,
                "application/json; charset=utf-8",
                head_only=head_only,
            )
            return

        if raw_path == "/api/artifacts":
            artifacts = state.sibling_artifacts()
            html_avail = artifacts["html"] is not None
            csv_avail = artifacts["csv"] is not None
            eval_avail = state.evaluation_json_bytes is not None
            payload = json.dumps(
                {
                    "html_available": html_avail,
                    "csv_available": csv_avail,
                    "evaluation_available": eval_avail,
                    "html_filename": "report.html" if html_avail else None,
                    "csv_filename": "review-queue.csv" if csv_avail else None,
                    "evaluation_filename": "evaluation.json" if eval_avail else None,
                    "evaluation_error": state.evaluation_error,
                    "evaluation_run_mismatch": state.evaluation_run_mismatch,
                    "brand_mark_available": state.brand_mark_path is not None,
                },
                allow_nan=False,
            ).encode("utf-8")
            self._send_bytes(
                HTTPStatus.OK.value,
                payload,
                "application/json; charset=utf-8",
                head_only=head_only,
            )
            return

        if raw_path == "/api/evaluation":
            if state.evaluation_json_bytes is None:
                if state.evaluation_error is not None:
                    self._send_json_error(
                        HTTPStatus.UNPROCESSABLE_ENTITY,
                        state.evaluation_error,
                        head_only=head_only,
                    )
                else:
                    self._send_json_error(
                        HTTPStatus.NOT_FOUND,
                        "Evaluation report (evaluation.json) is not available.",
                        head_only=head_only,
                    )
                return
            self._send_bytes(
                HTTPStatus.OK.value,
                state.evaluation_json_bytes,
                "application/json; charset=utf-8",
                head_only=head_only,
            )
            return

        if raw_path == "/artifacts/evaluation.json":
            if state.evaluation_json_bytes is None:
                self._send_json_error(
                    HTTPStatus.NOT_FOUND,
                    "Valid evaluation report (evaluation.json) is not available.",
                    head_only=head_only,
                )
                return
            self._send_bytes(
                HTTPStatus.OK.value,
                state.evaluation_json_bytes,
                "application/json; charset=utf-8",
                extra_headers={"Content-Disposition": 'attachment; filename="evaluation.json"'},
                head_only=head_only,
            )
            return

        if raw_path == "/artifacts/report.html":
            html_path = state.sibling_artifacts()["html"]
            if html_path is None:
                self._send_json_error(
                    HTTPStatus.NOT_FOUND,
                    "Static HTML report (report.html) is not available next to this audit JSON.",
                    head_only=head_only,
                )
                return
            disposition = (
                'attachment; filename="report.html"'
                if "download=1" in parsed.query
                else 'inline; filename="report.html"'
            )
            self._send_bytes(
                HTTPStatus.OK.value,
                html_path.read_bytes(),
                "text/html; charset=utf-8",
                extra_headers={"Content-Disposition": disposition},
                head_only=head_only,
            )
            return

        if raw_path == "/artifacts/review-queue.csv":
            csv_path = state.sibling_artifacts()["csv"]
            if csv_path is None:
                self._send_json_error(
                    HTTPStatus.NOT_FOUND,
                    "CSV review queue (review-queue.csv) is not available next to this audit JSON.",
                    head_only=head_only,
                )
                return
            self._send_bytes(
                HTTPStatus.OK.value,
                csv_path.read_bytes(),
                "text/csv; charset=utf-8",
                extra_headers={"Content-Disposition": 'attachment; filename="review-queue.csv"'},
                head_only=head_only,
            )
            return

        self._send_json_error(HTTPStatus.NOT_FOUND, "Resource not found.", head_only=head_only)


class DashboardServer:
    """Managed local loopback HTTP server wrapping a validated BatchAuditReport."""

    def __init__(
        self,
        audit_json_path: Path,
        *,
        host: str = "127.0.0.1",
        port: int = 8765,
    ) -> None:
        if port < 0 or port > 65535:
            raise DashboardConfigError(f"Port must be between 0 and 65535, got {port}.")
        self.host = validate_loopback_host(host)
        self.audit_json_path = audit_json_path
        self.report = load_audit_report(audit_json_path)
        self._state = _DashboardAppState(
            audit_json_path=audit_json_path,
            report=self.report,
        )
        self._httpd = _LoopbackHTTPServer(
            (self.host, port),
            _DashboardRequestHandler,
            app_state=self._state,
        )
        self._thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        return int(self._httpd.server_address[1])

    @property
    def url(self) -> str:
        host_fmt = f"[{self.host}]" if ":" in self.host else self.host
        return f"http://{host_fmt}:{self.port}/"

    def serve_forever(self) -> None:
        """Serve requests synchronously until shutdown() or KeyboardInterrupt."""
        self._httpd.serve_forever(poll_interval=0.25)

    def start_background(self) -> None:
        """Start serving in a daemon background thread (useful for tests)."""
        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._httpd.serve_forever,
            kwargs={"poll_interval": 0.1},
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        """Shut down the HTTP server and release its socket cleanly."""
        self._httpd.shutdown()
        self._httpd.server_close()
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None
