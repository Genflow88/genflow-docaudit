"""Security and privacy boundary tests for Genflow DocAudit."""

from __future__ import annotations

from pathlib import Path

from docling.datamodel.base_models import (
    ConversionStatus,
    DoclingComponentType,
    ErrorItem,
    FailureCategory,
    InputFormat,
)
from docling.datamodel.document import ConversionResult, InputDocument
from docling_core.types.doc import DoclingDocument

from genflow_docaudit.config import AuditConfig, EngineConfig
from genflow_docaudit.engine import AuditEngine, build_default_converter, sanitize_message


def test_default_report_excludes_extracted_text_and_absolute_paths(tmp_path: Path) -> None:
    secret_phrase = "CONFIDENTIAL_PROJECT_FALCON_TOKEN_99123"
    doc_path = tmp_path / "sensitive.md"
    doc_path.write_text(f"# Confidential\n\n{secret_phrase}\n", encoding="utf-8")

    engine = AuditEngine(
        config=AuditConfig(engine=EngineConfig(pdf_pipeline="native", pdf_backend="pypdfium2"))
    )
    report = engine.audit_paths([doc_path])
    json_payload = report.to_strict_json()

    assert report.documents[0].extracted_text is None
    assert secret_phrase not in json_payload
    assert str(tmp_path) not in json_payload
    assert report.documents[0].diagnostics.source_path == "sensitive.md"


def test_error_messages_redact_host_paths(tmp_path: Path) -> None:
    doc_path = tmp_path / "bad.bin"
    doc_path.write_bytes(b"\x00\x01\x02")
    msg = f"Failed to open {doc_path} inside {tmp_path} for user /Users/someone/secret.pdf"
    sanitized = sanitize_message(msg, raw_path=doc_path, safe_path="bad.bin")
    assert str(tmp_path) not in sanitized
    assert "/Users/someone" not in sanitized
    assert "bad.bin" in sanitized


def test_converter_disables_remote_fetching_and_external_plugins() -> None:
    converter, _ = build_default_converter(AuditConfig())

    html_opt = converter.format_to_options[InputFormat.HTML]
    assert html_opt.backend_options is not None
    assert html_opt.backend_options.enable_remote_fetch is False
    assert html_opt.backend_options.enable_local_fetch is False
    assert html_opt.pipeline_options is not None
    assert html_opt.pipeline_options.enable_remote_services is False
    assert html_opt.pipeline_options.allow_external_plugins is False

    pdf_opt = converter.format_to_options[InputFormat.PDF]
    assert pdf_opt.pipeline_options is not None
    assert pdf_opt.pipeline_options.enable_remote_services is False
    assert pdf_opt.pipeline_options.allow_external_plugins is False


def test_remote_url_never_reaches_converter_and_rejected_safely(tmp_path: Path) -> None:
    called_with: list[Path] = []

    class TrackingConverter:
        def convert_all(self, sources: list[Path], **kwargs: object):
            called_with.extend(sources)
            return iter(())

    engine = AuditEngine(converter_factory=lambda _cfg: TrackingConverter())  # type: ignore[arg-type,return-value]
    report = engine.audit_paths(["https://example.invalid/malware.pdf"])

    assert called_with == []
    assert report.summary.rejected_count == 1
    assert report.summary.processed_count == 0
    assert report.rejected_inputs[0].reason_code == "REMOTE_SOURCE_REJECTED"
    assert "https://example.invalid" not in report.to_strict_json()


def test_mock_error_with_absolute_path_is_sanitized_in_report(tmp_path: Path) -> None:
    sample = tmp_path / "doc.md"
    sample.write_text("# Hello", encoding="utf-8")

    class ErrorLeakConverter:
        def convert_all(self, sources: list[Path], **kwargs: object):
            src = sources[0]
            in_doc = InputDocument.create_invalid(
                filename=str(src),
                format=InputFormat.MD,
                filesize=src.stat().st_size,
            )
            yield ConversionResult(
                input=in_doc,
                status=ConversionStatus.FAILURE,
                document=DoclingDocument(name="dummy"),
                errors=[
                    ErrorItem(
                        component_type=DoclingComponentType.USER_INPUT,
                        module_name="test",
                        category=FailureCategory.POLICY,
                        error_message=f"Rejected path {src}",
                    )
                ],
            )

    engine = AuditEngine(converter_factory=lambda _cfg: ErrorLeakConverter())  # type: ignore[arg-type,return-value]
    report = engine.audit_paths([sample])
    payload = report.to_strict_json()
    assert str(tmp_path) not in payload
    assert "doc.md" in report.documents[0].diagnostics.errors[0].message
