"""Core local-first Docling conversion and audit engine for Genflow DocAudit."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import logging
import platform
import re
import threading
import time
import uuid
import warnings
from collections.abc import Callable, Iterable, Sequence
from contextlib import nullcontext, suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from docling.backend.pypdfium2_backend import PyPdfiumDocumentBackend
from docling.datamodel.backend_options import (
    AsciiDocBackendOptions,
    DeclarativeBackendOptions,
    EpubBackendOptions,
    HTMLBackendOptions,
    LatexBackendOptions,
    MarkdownBackendOptions,
    PdfBackendOptions,
    ThreadedDoclingParseBackendOptions,
    XBRLBackendOptions,
)
from docling.datamodel.base_models import (
    ConversionStatus,
    DoclingComponentType,
    FailureCategory,
    InputFormat,
)
from docling.datamodel.document import ConversionResult
from docling.datamodel.pipeline_options import (
    ConvertPipelineOptions,
    NativePdfPipelineOptions,
    PdfPipelineOptions,
)
from docling.datamodel.settings import DebugSettings, scoped, settings
from docling.document_converter import (
    AsciiDocFormatOption,
    DoclingJSONFormatOption,
    DocumentConverter,
    EpubFormatOption,
    FormatOption,
    HTMLFormatOption,
    LatexFormatOption,
    MarkdownFormatOption,
    NativePdfFormatOption,
    PdfFormatOption,
    XBRLFormatOption,
)

from genflow_docaudit.config import AuditConfig
from genflow_docaudit.discovery import DiscoveredInput, discover_inputs
from genflow_docaudit.metrics import extract_metrics
from genflow_docaudit.models import (
    BatchAuditReport,
    BatchAuditSummary,
    CapturedWarning,
    ConfigSnapshot,
    DocumentAuditResult,
    DocumentDiagnostics,
    EnvironmentMetadata,
    QualityState,
    RejectedInputRecord,
    SanitizedError,
)
from genflow_docaudit.policy import evaluate_policy

_HOST_UNIX_PATH_RE = re.compile(r"/(?:Users|home|var|private|tmp|opt|etc)/[^\s'\"]+")
_HOST_WIN_PATH_RE = re.compile(r"[A-Za-z]:\\(?:Users|Windows|ProgramData)\\[^\s'\"]+")


def get_docling_version_info() -> tuple[str, str, str]:
    """Resolve installed Docling version via importlib.metadata.

    Checks both the ``docling`` meta-package and ``docling-slim`` so slim
    installations do not falsely report ``"unknown"``.

    Returns:
        Tuple of ``(docling_version, docling_distribution, docling_core_version)``.
    """
    docling_version = "unknown"
    docling_dist = "unknown"
    for dist_name in ("docling", "docling-slim"):
        try:
            docling_version = importlib.metadata.version(dist_name)
            docling_dist = dist_name
            break
        except importlib.metadata.PackageNotFoundError:
            continue

    try:
        docling_core_version = importlib.metadata.version("docling-core")
    except importlib.metadata.PackageNotFoundError:
        docling_core_version = "unknown"

    return docling_version, docling_dist, docling_core_version


def sanitize_message(
    message: str,
    *,
    raw_path: Path | None = None,
    safe_path: str = "<redacted-path>",
    include_absolute_paths: bool = False,
) -> str:
    """Redact absolute host paths from error and warning strings."""
    if include_absolute_paths or not message:
        return message

    sanitized = message
    if raw_path is not None:
        candidates = {str(raw_path)}
        with suppress(OSError):
            candidates.add(str(raw_path.resolve()))
        for raw_str in sorted(candidates, key=len, reverse=True):
            if raw_str:
                sanitized = sanitized.replace(raw_str, safe_path)

        parent_candidates = {str(raw_path.parent)}
        with suppress(OSError):
            parent_candidates.add(str(raw_path.resolve().parent))
        for parent_str in sorted(parent_candidates, key=len, reverse=True):
            if parent_str and parent_str not in {"/", "."}:
                sanitized = sanitized.replace(parent_str, "<redacted-dir>")

    home_str = str(Path.home())
    if home_str and home_str != "/":
        sanitized = sanitized.replace(home_str, "<home>")

    sanitized = _HOST_UNIX_PATH_RE.sub(safe_path, sanitized)
    sanitized = _HOST_WIN_PATH_RE.sub(safe_path, sanitized)
    return sanitized


class _ThreadLogHandler(logging.Handler):
    """Captures docling WARNING+ log records emitted on the owning thread."""

    def __init__(self, thread_id: int) -> None:
        super().__init__(level=logging.WARNING)
        self._thread_id = thread_id
        self.records: list[CapturedWarning] = []

    def emit(self, record: logging.LogRecord) -> None:
        if record.thread != self._thread_id:
            return
        if not record.name.startswith("docling"):
            return
        self.records.append(
            CapturedWarning(
                category=record.levelname,
                message=record.getMessage(),
                source="docling_log",
                attributed=True,
            )
        )


class _ScopedWarningCapture:
    """Context manager capturing warnings and docling log warnings per document.

    Only attributes warnings when batch concurrency is 1. Leaves global
    logging/warning configuration unchanged after exit.
    """

    def __init__(self, *, enabled: bool, concurrent: bool) -> None:
        self._enabled = enabled and not concurrent
        self._concurrent = concurrent
        self._thread_id = threading.get_ident()
        self._log_handler: _ThreadLogHandler | None = None
        self._docling_logger = logging.getLogger("docling")
        self._warn_ctx: warnings.catch_warnings | None = None
        self._python_warnings: list[warnings.WarningMessage] = []
        self.attribution_note: str | None = (
            "Concurrent batch execution active; document-level warning attribution is unavailable."
            if (enabled and concurrent)
            else None
        )

    def __enter__(self) -> _ScopedWarningCapture:
        if not self._enabled:
            return self
        self._log_handler = _ThreadLogHandler(self._thread_id)
        self._docling_logger.addHandler(self._log_handler)
        self._warn_ctx = warnings.catch_warnings(record=True)
        self._python_warnings = self._warn_ctx.__enter__()
        warnings.simplefilter("always")
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if self._log_handler is not None:
            self._docling_logger.removeHandler(self._log_handler)
        if self._warn_ctx is not None:
            self._warn_ctx.__exit__(exc_type, exc_val, exc_tb)

    def collect(
        self,
        *,
        raw_path: Path,
        safe_path: str,
        include_absolute_paths: bool,
    ) -> list[CapturedWarning]:
        if not self._enabled:
            return []

        captured: list[CapturedWarning] = []
        seen: set[tuple[str, str]] = set()

        for warn_msg in self._python_warnings:
            msg_text = str(warn_msg.message)
            # Ignore internal numpy NaN-slice warnings triggered by unpopulated
            # ConfidenceReport properties or benign pydantic deprecation noise.
            if issubclass(warn_msg.category, RuntimeWarning) and (
                "Mean of empty slice" in msg_text or "All-NaN slice" in msg_text
            ):
                continue
            filename = getattr(warn_msg, "filename", "") or ""
            if "docling" not in filename and "docling" not in msg_text.lower():
                continue
            cleaned = sanitize_message(
                msg_text,
                raw_path=raw_path,
                safe_path=safe_path,
                include_absolute_paths=include_absolute_paths,
            )
            key = (warn_msg.category.__name__, cleaned)
            if key not in seen:
                seen.add(key)
                captured.append(
                    CapturedWarning(
                        category=warn_msg.category.__name__,
                        message=cleaned,
                        source="python_warning",
                        attributed=True,
                    )
                )

        if self._log_handler is not None:
            for item in self._log_handler.records:
                cleaned = sanitize_message(
                    item.message,
                    raw_path=raw_path,
                    safe_path=safe_path,
                    include_absolute_paths=include_absolute_paths,
                )
                key = (item.category, cleaned)
                if key not in seen:
                    seen.add(key)
                    captured.append(
                        CapturedWarning(
                            category=item.category,
                            message=cleaned,
                            source=item.source,
                            attributed=item.attributed,
                        )
                    )

        return captured


def _resolve_pdf_backend(preference: str) -> tuple[type[Any], str]:
    """Select the configured PDF backend without triggering missing-package errors."""
    if preference == "pypdfium2":
        return PyPdfiumDocumentBackend, "pypdfium2"

    docling_parse_available = importlib.util.find_spec("docling_parse") is not None
    if preference == "docling_parse":
        if docling_parse_available:
            from docling.backend.docling_parse_backend import (
                ThreadedDoclingParseDocumentBackend,
            )

            return ThreadedDoclingParseDocumentBackend, "docling_parse"
        raise RuntimeError(
            "PDF backend 'docling_parse' was requested, but 'docling-parse' is not installed."
        )

    # 'auto': prefer docling-parse when available, otherwise pypdfium2
    if docling_parse_available:
        from docling.backend.docling_parse_backend import (
            ThreadedDoclingParseDocumentBackend,
        )

        return ThreadedDoclingParseDocumentBackend, "docling_parse"
    return PyPdfiumDocumentBackend, "pypdfium2"


def build_default_converter(config: AuditConfig) -> tuple[DocumentConverter, str]:
    """Construct a local-only DocumentConverter locked against remote access/plugins."""
    eng = config.engine
    pdf_backend_cls, resolved_backend_name = _resolve_pdf_backend(eng.pdf_backend)

    if eng.pdf_pipeline == "native":
        native_opts = NativePdfPipelineOptions(
            allow_external_plugins=False,
            enable_remote_services=False,
            artifacts_path=eng.artifacts_path,
            document_timeout=eng.document_timeout_seconds,
            generate_page_images=False,
            generate_picture_images=False,
        )
        if resolved_backend_name == "docling_parse":
            pdf_option: FormatOption = NativePdfFormatOption(
                pipeline_options=native_opts,
                backend=pdf_backend_cls,
            )
        else:
            pdf_option = NativePdfFormatOption(
                pipeline_options=native_opts,
                backend=pdf_backend_cls,
                backend_options=PdfBackendOptions(),
            )
    else:
        pdf_opts = PdfPipelineOptions(
            allow_external_plugins=False,
            enable_remote_services=False,
            artifacts_path=eng.artifacts_path,
            document_timeout=eng.document_timeout_seconds,
            do_ocr=eng.do_ocr,
            do_table_structure=eng.do_table_structure,
        )
        pdf_backend_opts = (
            ThreadedDoclingParseBackendOptions()
            if resolved_backend_name == "docling_parse"
            else PdfBackendOptions()
        )
        pdf_option = PdfFormatOption(
            pipeline_options=pdf_opts,
            backend=pdf_backend_cls,
            backend_options=pdf_backend_opts,
        )

    simple_opts = ConvertPipelineOptions(
        allow_external_plugins=False,
        enable_remote_services=False,
        artifacts_path=eng.artifacts_path,
        document_timeout=eng.document_timeout_seconds,
    )

    format_options: dict[InputFormat, FormatOption] = {
        InputFormat.PDF: pdf_option,
        InputFormat.HTML: HTMLFormatOption(
            pipeline_options=simple_opts,
            backend_options=HTMLBackendOptions(
                enable_remote_fetch=False,
                enable_local_fetch=False,
                fetch_images=False,
                render_page=False,
            ),
        ),
        InputFormat.MD: MarkdownFormatOption(
            pipeline_options=simple_opts,
            backend_options=MarkdownBackendOptions(
                enable_remote_fetch=False,
                enable_local_fetch=False,
                fetch_images=False,
            ),
        ),
        InputFormat.ASCIIDOC: AsciiDocFormatOption(
            pipeline_options=simple_opts,
            backend_options=AsciiDocBackendOptions(
                enable_remote_fetch=False,
                enable_local_fetch=False,
                fetch_images=False,
            ),
        ),
        InputFormat.LATEX: LatexFormatOption(
            pipeline_options=simple_opts,
            backend_options=LatexBackendOptions(
                enable_remote_fetch=False,
                enable_local_fetch=False,
            ),
        ),
        InputFormat.EPUB: EpubFormatOption(
            pipeline_options=simple_opts,
            backend_options=EpubBackendOptions(
                enable_remote_fetch=False,
                enable_local_fetch=False,
                fetch_images=False,
            ),
        ),
        InputFormat.XML_XBRL: XBRLFormatOption(
            pipeline_options=simple_opts,
            backend_options=XBRLBackendOptions(
                enable_remote_fetch=False,
                enable_local_fetch=False,
            ),
        ),
        InputFormat.JSON_DOCLING: DoclingJSONFormatOption(
            pipeline_options=simple_opts,
            backend_options=DeclarativeBackendOptions(
                enable_remote_fetch=False,
                enable_local_fetch=False,
            ),
        ),
    }

    allowed = (
        list(config.discovery.allowed_formats)
        if config.discovery.allowed_formats is not None
        else None
    )
    converter = DocumentConverter(
        allowed_formats=allowed,
        format_options=format_options,
    )
    return converter, resolved_backend_name


def build_config_snapshot(
    config: AuditConfig,
    *,
    resolved_backend: str,
) -> ConfigSnapshot:
    """Build a non-secret, path-safe snapshot of effective audit configuration."""
    disc = config.discovery
    eng = config.engine
    pol = config.policy
    return ConfigSnapshot(
        max_file_size_bytes=disc.max_file_size_bytes,
        recursive=disc.recursive,
        allowed_formats=(
            [fmt.value for fmt in disc.allowed_formats]
            if disc.allowed_formats is not None
            else None
        ),
        reject_symlinks_outside_root=disc.reject_symlinks_outside_root,
        pdf_pipeline=eng.pdf_pipeline,
        pdf_backend=resolved_backend,
        max_num_pages=eng.max_num_pages,
        document_timeout_seconds=eng.document_timeout_seconds,
        do_ocr=eng.do_ocr,
        do_table_structure=eng.do_table_structure,
        artifacts_path_configured=eng.artifacts_path is not None,
        capture_timings=eng.capture_timings,
        capture_warnings=eng.capture_warnings,
        include_absolute_paths=eng.include_absolute_paths,
        include_extracted_text=eng.include_extracted_text,
        near_empty_text_char_threshold=pol.near_empty_text_char_threshold,
        min_mean_grade=pol.min_mean_grade,
        min_low_grade=pol.min_low_grade,
        review_on_warnings=pol.review_on_warnings,
        max_pages_for_review=pol.max_pages_for_review,
        min_chars_per_page_warning=pol.min_chars_per_page_warning,
    )


class AuditEngine:
    """Shared local-first audit engine powering CLI, HTML reports, and dashboard."""

    def __init__(
        self,
        config: AuditConfig | None = None,
        *,
        converter_factory: Callable[[AuditConfig], DocumentConverter] | None = None,
    ) -> None:
        self.config = config or AuditConfig()
        self._converter_factory = converter_factory

    def audit_paths(
        self,
        sources: Sequence[str | Path] | Iterable[str | Path],
        *,
        allowed_roots: Sequence[Path] | None = None,
        run_id: str | None = None,
        progress_callback: Callable[[int, int, str], None] | None = None,
        result_callback: (
            Callable[[DiscoveredInput, ConversionResult | None, DocumentAuditResult], None] | None
        ) = None,
    ) -> BatchAuditReport:
        """Discover, convert, measure, and evaluate a batch of local documents."""
        started_at = datetime.now(timezone.utc)
        raw_sources = list(sources)
        effective_run_id = run_id or uuid.uuid4().hex

        discovery = discover_inputs(
            raw_sources,
            self.config.discovery,
            allowed_roots=allowed_roots,
        )

        docling_version, docling_dist, docling_core_version = get_docling_version_info()

        resolved_backend: str
        if self._converter_factory is not None:
            converter = self._converter_factory(self.config)
            resolved_backend = self.config.engine.pdf_backend
        else:
            converter, resolved_backend = build_default_converter(self.config)

        documents: list[DocumentAuditResult] = []
        timing_ctx = (
            scoped(debug=DebugSettings(profile_pipeline_timings=True))
            if self.config.engine.capture_timings
            else nullcontext()
        )

        total_items = len(discovery.accepted)
        with timing_ctx:
            for index, item in enumerate(discovery.accepted, start=1):
                if progress_callback is not None:
                    progress_callback(index, total_items, item.safe_path)
                doc_result = self._process_single_item(
                    converter=converter,
                    item=item,
                    docling_version=docling_version,
                    result_callback=result_callback,
                )
                documents.append(doc_result)

        completed_at = datetime.now(timezone.utc)

        rejected_records = [
            RejectedInputRecord(
                source_path=r.safe_path,
                source_name=r.source_name,
                reason_code=r.reason_code,
                reason=r.reason,
            )
            for r in discovery.rejected
        ]

        summary = BatchAuditSummary(
            input_count=len(discovery.accepted) + len(discovery.rejected),
            discovered_count=len(discovery.accepted),
            rejected_count=len(discovery.rejected),
            processed_count=len(documents),
            pass_count=sum(1 for d in documents if d.policy.quality_state == QualityState.PASS),
            review_count=sum(1 for d in documents if d.policy.quality_state == QualityState.REVIEW),
            not_assessed_count=sum(
                1 for d in documents if d.policy.quality_state == QualityState.NOT_ASSESSED
            ),
            fail_count=sum(1 for d in documents if d.policy.quality_state == QualityState.FAIL),
        )

        environment = EnvironmentMetadata(
            python_version=platform.python_version(),
            platform=platform.platform(),
            docling_version=docling_version,
            docling_distribution=docling_dist,
            docling_core_version=docling_core_version,
            pdf_pipeline=self.config.engine.pdf_pipeline,
            pdf_backend=resolved_backend,
            offline_mode=True,
        )

        return BatchAuditReport(
            run_id=effective_run_id,
            started_at=started_at,
            completed_at=completed_at,
            environment=environment,
            config_snapshot=build_config_snapshot(self.config, resolved_backend=resolved_backend),
            summary=summary,
            rejected_inputs=rejected_records,
            documents=documents,
        )

    def _process_single_item(
        self,
        *,
        converter: DocumentConverter,
        item: DiscoveredInput,
        docling_version: str,
        result_callback: (
            Callable[[DiscoveredInput, ConversionResult | None, DocumentAuditResult], None] | None
        ) = None,
    ) -> DocumentAuditResult:
        eng = self.config.engine
        safe_path = str(item.resolved_path) if eng.include_absolute_paths else item.safe_path
        concurrent = settings.perf.doc_batch_concurrency > 1
        start_mono = time.monotonic()

        with _ScopedWarningCapture(
            enabled=eng.capture_warnings, concurrent=concurrent
        ) as warn_scope:
            try:
                results_iter = converter.convert_all(
                    [item.resolved_path],
                    raises_on_error=False,
                    max_num_pages=eng.max_num_pages,
                    max_file_size=self.config.discovery.max_file_size_bytes,
                )
                conv_results = list(results_iter)
            except Exception as exc:
                duration_seconds = round(max(0.0, time.monotonic() - start_mono), 6)
                captured_warnings = warn_scope.collect(
                    raw_path=item.resolved_path,
                    safe_path=safe_path,
                    include_absolute_paths=eng.include_absolute_paths,
                )
                audit_res = self._build_exception_result(
                    item=item,
                    safe_path=safe_path,
                    exc=exc,
                    captured_warnings=captured_warnings,
                    attribution_note=warn_scope.attribution_note,
                    docling_version=docling_version,
                    duration_seconds=duration_seconds,
                )
                if result_callback is not None:
                    result_callback(item, None, audit_res)
                return audit_res

        duration_seconds = round(max(0.0, time.monotonic() - start_mono), 6)
        captured_warnings = warn_scope.collect(
            raw_path=item.resolved_path,
            safe_path=safe_path,
            include_absolute_paths=eng.include_absolute_paths,
        )

        if not conv_results:
            audit_res = self._build_empty_yield_result(
                item=item,
                safe_path=safe_path,
                captured_warnings=captured_warnings,
                attribution_note=warn_scope.attribution_note,
                docling_version=docling_version,
                duration_seconds=duration_seconds,
            )
            if result_callback is not None:
                result_callback(item, None, audit_res)
            return audit_res

        conv_res = conv_results[0]
        audit_res = self._build_result_from_conversion(
            item=item,
            safe_path=safe_path,
            conv_res=conv_res,
            captured_warnings=captured_warnings,
            attribution_note=warn_scope.attribution_note,
            docling_version=docling_version,
            duration_seconds=duration_seconds,
        )
        if result_callback is not None:
            result_callback(item, conv_res, audit_res)
        return audit_res

    def _build_result_from_conversion(
        self,
        *,
        item: DiscoveredInput,
        safe_path: str,
        conv_res: ConversionResult,
        captured_warnings: list[CapturedWarning],
        attribution_note: str | None,
        docling_version: str,
        duration_seconds: float | None = None,
    ) -> DocumentAuditResult:
        eng = self.config.engine
        raw_format = getattr(conv_res.input, "format", None)
        input_format_str = (
            raw_format.value if raw_format is not None else item.detected_format.value
        )

        sanitized_errors = [
            SanitizedError(
                component_type=(
                    err.component_type.value
                    if hasattr(err.component_type, "value")
                    else str(err.component_type)
                ),
                module_name=err.module_name,
                category=(
                    err.category.value if hasattr(err.category, "value") else str(err.category)
                ),
                page_no=err.page_no,
                message=sanitize_message(
                    err.error_message,
                    raw_path=item.resolved_path,
                    safe_path=safe_path,
                    include_absolute_paths=eng.include_absolute_paths,
                ),
            )
            for err in (conv_res.errors or [])
        ]

        diagnostics = DocumentDiagnostics(
            source_path=safe_path,
            source_name=item.source_name,
            source_sha256=item.sha256,
            source_size_bytes=item.size_bytes,
            input_format=input_format_str,
            conversion_status=conv_res.status.value,
            error_count=len(sanitized_errors),
            errors=sanitized_errors,
            warning_count=len(captured_warnings),
            warnings=captured_warnings,
            warning_attribution_note=attribution_note,
        )

        metrics, exported_text = extract_metrics(
            conv_res,
            input_format=raw_format or item.detected_format,
            duration_seconds=duration_seconds,
        )
        policy = evaluate_policy(diagnostics, metrics, self.config.policy)

        return DocumentAuditResult(
            diagnostics=diagnostics,
            metrics=metrics,
            policy=policy,
            docling_version=docling_version,
            extracted_text=exported_text if eng.include_extracted_text else None,
        )

    def _build_exception_result(
        self,
        *,
        item: DiscoveredInput,
        safe_path: str,
        exc: Exception,
        captured_warnings: list[CapturedWarning],
        attribution_note: str | None,
        docling_version: str,
        duration_seconds: float | None = None,
    ) -> DocumentAuditResult:
        eng = self.config.engine
        sanitized_err = SanitizedError(
            component_type=DoclingComponentType.PIPELINE.value,
            module_name=type(exc).__name__,
            category=FailureCategory.INTERNAL.value,
            page_no=None,
            message=sanitize_message(
                f"{type(exc).__name__}: {exc}",
                raw_path=item.resolved_path,
                safe_path=safe_path,
                include_absolute_paths=eng.include_absolute_paths,
            ),
        )
        diagnostics = DocumentDiagnostics(
            source_path=safe_path,
            source_name=item.source_name,
            source_sha256=item.sha256,
            source_size_bytes=item.size_bytes,
            input_format=item.detected_format.value,
            conversion_status=ConversionStatus.FAILURE.value,
            error_count=1,
            errors=[sanitized_err],
            warning_count=len(captured_warnings),
            warnings=captured_warnings,
            warning_attribution_note=attribution_note,
        )
        from genflow_docaudit.metrics import extract_confidence
        from genflow_docaudit.models import DocumentMetrics

        metrics = DocumentMetrics(
            page_count=None,
            page_count_semantics="unavailable",
            text_character_count=0,
            text_item_count=0,
            table_count=0,
            picture_count=0,
            item_count=0,
            has_nonempty_output=False,
            confidence=extract_confidence(None),
            timings_available=False,
            timings={},
            duration_seconds=duration_seconds,
        )
        policy = evaluate_policy(diagnostics, metrics, self.config.policy)
        return DocumentAuditResult(
            diagnostics=diagnostics,
            metrics=metrics,
            policy=policy,
            docling_version=docling_version,
            extracted_text=None,
        )

    def _build_empty_yield_result(
        self,
        *,
        item: DiscoveredInput,
        safe_path: str,
        captured_warnings: list[CapturedWarning],
        attribution_note: str | None,
        docling_version: str,
        duration_seconds: float | None = None,
    ) -> DocumentAuditResult:
        return self._build_exception_result(
            item=item,
            safe_path=safe_path,
            exc=RuntimeError("Docling convert_all yielded no ConversionResult."),
            captured_warnings=captured_warnings,
            attribution_note=attribution_note,
            docling_version=docling_version,
            duration_seconds=duration_seconds,
        )
