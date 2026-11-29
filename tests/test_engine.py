"""Tests for the core conversion and audit engine."""

from __future__ import annotations

import importlib.metadata
import logging
from pathlib import Path
from types import SimpleNamespace

import docx
import pytest
from docling.datamodel.base_models import (
    ConfidenceReport,
    ConversionStatus,
    DoclingComponentType,
    ErrorItem,
    FailureCategory,
    InputFormat,
    PageConfidenceScores,
)
from docling.datamodel.document import ConversionResult, InputDocument
from docling.datamodel.settings import settings
from docling_core.types.doc import DoclingDocument

from genflow_docaudit.config import AuditConfig, DiscoveryConfig, EngineConfig
from genflow_docaudit.engine import AuditEngine, get_docling_version_info
from genflow_docaudit.models import QualityState, ReasonCode


def _make_minimal_pdf(path: Path) -> None:
    objects: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"
        ),
    ]
    stream = b"BT /F1 12 Tf 72 720 Td (Genflow DocAudit Integration Probe) Tj ET"
    objects.append(
        f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
        + stream
        + b"\nendstream"
    )
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("ascii"))
        out.extend(obj)
        out.extend(b"\nendobj\n")
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    trailer = (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n"
    )
    out.extend(trailer.encode("ascii"))
    path.write_bytes(bytes(out))


def test_integration_batch_conversion_and_failure_isolation(tmp_path: Path) -> None:
    md_path = tmp_path / "a_note.md"
    md_path.write_text("# Audit Note\n\nThis markdown file is valid.\n", encoding="utf-8")

    csv_path = tmp_path / "b_table.csv"
    csv_path.write_text("item,status\nalpha,ok\nbeta,ok\n", encoding="utf-8")

    docx_path = tmp_path / "c_doc.docx"
    word_doc = docx.Document()
    word_doc.add_heading("Genflow Test", level=1)
    word_doc.add_paragraph("Valid DOCX content for integration testing.")
    word_doc.save(str(docx_path))

    pdf_path = tmp_path / "d_sample.pdf"
    _make_minimal_pdf(pdf_path)

    corrupt_pdf = tmp_path / "e_corrupt.pdf"
    corrupt_pdf.write_bytes(b"%PDF-1.4\ncorrupted-pdf-content\n")

    empty_csv = tmp_path / "f_empty.csv"
    empty_csv.write_text("", encoding="utf-8")

    initial_profiling = settings.debug.profile_pipeline_timings

    config = AuditConfig(
        engine=EngineConfig(pdf_pipeline="native", pdf_backend="pypdfium2")
    )
    engine = AuditEngine(config=config)
    report = engine.audit_paths([tmp_path])

    # Global Docling settings must be restored on exit
    assert settings.debug.profile_pipeline_timings == initial_profiling

    assert report.schema_version == "1.1.0"
    assert report.config_snapshot is not None
    assert report.config_snapshot.pdf_pipeline == "native"
    assert report.config_snapshot.artifacts_path_configured is False
    assert all(
        d.metrics.duration_seconds is not None and d.metrics.duration_seconds >= 0.0
        for d in report.documents
    )
    assert report.summary.input_count == 6
    assert report.summary.processed_count == 6
    assert report.summary.fail_count == 1  # e_corrupt.pdf
    assert report.summary.review_count == 1  # f_empty.csv (empty output + backend warning)
    assert report.summary.not_assessed_count == 4  # md, csv, docx, native pdf
    assert report.summary.pass_count == 0

    by_name = {d.diagnostics.source_name: d for d in report.documents}
    assert by_name["a_note.md"].policy.quality_state == QualityState.NOT_ASSESSED
    assert by_name["b_table.csv"].metrics.table_count == 1
    assert by_name["c_doc.docx"].metrics.page_count_semantics == "declarative_unpaginated"
    assert by_name["d_sample.pdf"].metrics.page_count == 1
    assert by_name["e_corrupt.pdf"].policy.quality_state == QualityState.FAIL
    assert by_name["f_empty.csv"].policy.quality_state == QualityState.REVIEW

    strict_json = report.to_strict_json()
    assert "NaN" not in strict_json


def test_engine_handles_all_statuses_and_per_doc_exceptions(tmp_path: Path) -> None:
    files = []
    for name in ("1_pass.pdf", "2_partial.pdf", "3_skipped.pdf", "4_crash.pdf"):
        p = tmp_path / name
        _make_minimal_pdf(p)
        files.append(p)

    class StubConverter:
        def convert_all(self, sources: list[Path], **kwargs: object):
            src = sources[0]
            if src.name == "4_crash.pdf":
                raise RuntimeError(f"Unexpected crash reading {src}")

            doc = DoclingDocument(name=src.stem)
            in_doc = InputDocument.create_invalid(
                filename=str(src),
                format=InputFormat.PDF,
                filesize=src.stat().st_size,
            )

            if src.name == "1_pass.pdf":
                doc.add_text(label="paragraph", text="Detailed audit body text for PASS.")
                conf = ConfidenceReport(
                    parse_score=0.95,
                    layout_score=0.92,
                    ocr_score=0.9,
                    pages={
                        1: PageConfidenceScores(
                            parse_score=0.95, layout_score=0.92, ocr_score=0.9
                        )
                    },
                )
                yield ConversionResult(
                    input=in_doc,
                    status=ConversionStatus.SUCCESS,
                    document=doc,
                    confidence=conf,
                )
            elif src.name == "2_partial.pdf":
                doc.add_text(label="paragraph", text="Partial page extracted.")
                yield ConversionResult(
                    input=in_doc,
                    status=ConversionStatus.PARTIAL_SUCCESS,
                    document=doc,
                    errors=[
                        ErrorItem(
                            component_type=DoclingComponentType.PIPELINE,
                            module_name="StandardPdfPipeline",
                            category=FailureCategory.TIMEOUT,
                            page_no=2,
                            error_message="Timeout on page 2",
                        )
                    ],
                )
            elif src.name == "3_skipped.pdf":
                yield ConversionResult(
                    input=in_doc,
                    status=ConversionStatus.SKIPPED,
                    errors=[
                        ErrorItem(
                            component_type=DoclingComponentType.USER_INPUT,
                            module_name="",
                            category=FailureCategory.POLICY,
                            error_message=f"File format not allowed: {src}",
                        )
                    ],
                )

    engine = AuditEngine(
        config=AuditConfig(discovery=DiscoveryConfig(allowed_formats=(InputFormat.PDF,))),
        converter_factory=lambda _cfg: StubConverter(),  # type: ignore[arg-type,return-value]
    )
    report = engine.audit_paths(files)
    by_name = {d.diagnostics.source_name: d for d in report.documents}

    assert by_name["1_pass.pdf"].policy.quality_state == QualityState.PASS
    assert by_name["2_partial.pdf"].policy.quality_state == QualityState.REVIEW
    assert ReasonCode.PARTIAL_CONVERSION in {
        r.code for r in by_name["2_partial.pdf"].policy.reasons
    }
    assert by_name["3_skipped.pdf"].policy.quality_state == QualityState.FAIL
    assert by_name["4_crash.pdf"].policy.quality_state == QualityState.FAIL
    assert report.summary.pass_count == 1
    assert report.summary.review_count == 1
    assert report.summary.fail_count == 2


def test_docling_version_detection_uses_importlib_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_version(name: str) -> str:
        if name == "docling":
            raise importlib.metadata.PackageNotFoundError(name)
        if name == "docling-slim":
            return "2.154.0"
        if name == "docling-core":
            return "2.108.0"
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "version", fake_version)
    ver, dist, core_ver = get_docling_version_info()
    assert ver == "2.154.0"
    assert dist == "docling-slim"
    assert core_ver == "2.108.0"


def test_concurrent_warning_attribution_is_explicitly_marked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    md_path = tmp_path / "sample.md"
    md_path.write_text("# Valid\n\nBody text.", encoding="utf-8")

    class WarningStubConverter:
        def convert_all(self, sources: list[Path], **kwargs: object):
            logging.getLogger("docling.backend.test").warning("Backend warning")
            doc = DoclingDocument(name="sample")
            doc.add_text(label="paragraph", text="Valid body text here.")
            in_doc = SimpleNamespace(
                format=InputFormat.MD, page_count=0, file=sources[0]
            )
            yield ConversionResult.model_construct(
                input=in_doc,
                status=ConversionStatus.SUCCESS,
                document=doc,
                errors=[],
                pages=[],
                timings={},
                confidence=ConfidenceReport(),
            )

    monkeypatch.setattr(settings.perf, "doc_batch_concurrency", 2)
    engine = AuditEngine(converter_factory=lambda _cfg: WarningStubConverter())  # type: ignore[arg-type,return-value]
    report = engine.audit_paths([md_path])
    diag = report.documents[0].diagnostics
    assert diag.warning_count == 0
    assert diag.warning_attribution_note is not None
    assert "unavailable" in diag.warning_attribution_note.lower()
