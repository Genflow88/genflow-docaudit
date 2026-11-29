"""End-to-end tests for ground-truth manifest validation, EvaluationRunner, and synthetic corpus."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from genflow_docaudit.config import AuditConfig, EngineConfig
from genflow_docaudit.discovery import DiscoveredInput
from genflow_docaudit.engine import AuditEngine
from genflow_docaudit.evaluation import (
    EVALUATION_SCHEMA_VERSION,
    EvaluationAvailability,
    EvaluationConfig,
    EvaluationMethod,
    EvaluationMode,
    EvaluationReport,
    EvaluationRunner,
    GroundTruthLoadError,
    GroundTruthMismatchError,
    load_ground_truth_manifest,
)
from genflow_docaudit.models import DocumentAuditResult, QualityState
from genflow_docaudit.reports import (
    EvaluationReportLoadError,
    load_evaluation_report,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "genflow_synthetic"


def test_ground_truth_manifest_security_and_hash_mismatch(tmp_path: Path) -> None:
    sample = tmp_path / "doc.md"
    sample.write_text("# Title\nBody.", encoding="utf-8")
    real_sha = hashlib.sha256(sample.read_bytes()).hexdigest()

    # Remote manifest URL rejected
    with pytest.raises(GroundTruthLoadError):
        load_ground_truth_manifest("https://example.com/manifest.json")

    # Symlink escape in reference_text_path rejected
    outside = tmp_path / "secret.txt"
    outside.write_text("SECRET", encoding="utf-8")
    manifest_dir = tmp_path / "gt"
    manifest_dir.mkdir()
    (manifest_dir / "link.txt").symlink_to(outside)
    bad_manifest = manifest_dir / "ground-truth.manifest.json"
    bad_manifest.write_text(
        json.dumps(
            {
                "manifest_version": "1.0.0",
                "documents": [
                    {
                        "doc_id": "d1",
                        "source_sha256": real_sha,
                        "reference_text_path": "link.txt",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(GroundTruthLoadError, match="outside manifest directory"):
        load_ground_truth_manifest(bad_manifest)

    # Unsupported manifest version rejected
    ver_manifest = manifest_dir / "bad_ver.json"
    ver_manifest.write_text(
        json.dumps({"manifest_version": "9.9.9", "documents": []}),
        encoding="utf-8",
    )
    with pytest.raises(GroundTruthLoadError, match="Unsupported manifest_version"):
        load_ground_truth_manifest(ver_manifest)

    # Wrong SHA-256 for matching source_name raises GroundTruthMismatchError
    mismatch_manifest = manifest_dir / "mismatch.json"
    mismatch_manifest.write_text(
        json.dumps(
            {
                "manifest_version": "1.0.0",
                "documents": [
                    {
                        "doc_id": "d1",
                        "source_sha256": "0" * 64,
                        "source_name": "doc.md",
                        "reference_text": "Expected",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    bundle = load_ground_truth_manifest(mismatch_manifest)
    with pytest.raises(GroundTruthMismatchError, match="Refusing to apply mismatched ground truth"):
        bundle.resolve_for_document(
            source_sha256=real_sha,
            source_name="doc.md",
            safe_relative_path="doc.md",
        )


def test_e2e_synthetic_corpus_no_rerun_determinism_and_no_text_leak(tmp_path: Path) -> None:
    manifest = FIXTURES_DIR / "ground-truth.manifest.json"
    inputs = [
        FIXTURES_DIR / "quarterly_brief.html",
        FIXTURES_DIR / "policy_memo.docx",
        FIXTURES_DIR / "ops_deck.pptx",
        FIXTURES_DIR / "synthetic_note.pdf",
    ]
    for p in inputs:
        assert p.is_file()
    assert manifest.is_file()

    cfg = AuditConfig(engine=EngineConfig(pdf_pipeline="native", pdf_backend="pypdfium2"))

    # Baseline operational audit WITHOUT evaluation
    baseline_engine = AuditEngine(config=cfg)
    baseline_report = baseline_engine.audit_paths(inputs)

    # Audit WITH streaming evaluation callback in a single conversion pass
    runner = EvaluationRunner(EvaluationConfig(ground_truth_manifest=manifest))
    doc_evals = []
    engine = AuditEngine(config=cfg)

    from docling.document_converter import DocumentConverter

    with patch.object(DocumentConverter, "convert_all", wraps=None):
        pass  # Verify conversion count via real converter wrapper below

    call_counts = {"convert_all": 0}
    orig_convert_all = DocumentConverter.convert_all

    def _counting_convert_all(self, *args, **kwargs):
        call_counts["convert_all"] += 1
        return orig_convert_all(self, *args, **kwargs)

    def _on_res(item: DiscoveredInput, conv_res, audit_doc: DocumentAuditResult) -> None:
        doc_evals.append(
            runner.evaluate_document(
                source_file_path=item.resolved_path,
                audit_result=audit_doc,
                conv_res=conv_res,
            )
        )

    with patch.object(DocumentConverter, "convert_all", new=_counting_convert_all):
        eval_audit_report = engine.audit_paths(inputs, result_callback=_on_res)

    # Zero extra Docling conversions: exactly 1 convert_all per input document
    assert call_counts["convert_all"] == len(inputs)

    # QualityState classification MUST remain completely identical
    assert [d.policy.quality_state for d in eval_audit_report.documents] == [
        d.policy.quality_state for d in baseline_report.documents
    ]

    eval_report = runner.finalize_report(
        audit_report=eval_audit_report,
        doc_evaluations=doc_evals,
    )
    assert eval_report.schema_version == EVALUATION_SCHEMA_VERSION
    assert eval_report.audit_run_id == eval_audit_report.run_id
    assert eval_report.evaluation_mode == EvaluationMode.MIXED
    assert eval_report.summary.total_documents == 4
    assert eval_report.summary.assessed_documents == 4

    by_name = {d.source_name: d for d in eval_report.documents}

    # HTML has full text + headings + tables ground truth
    html_ev = by_name["quarterly_brief.html"]
    assert html_ev.evaluation_mode == EvaluationMode.MIXED
    assert html_ev.ground_truth_doc_id == "gf-synth-brief-html"
    html_metrics = {m.metric_name: m for m in html_ev.metrics}
    assert html_metrics["text_fidelity.nid"].availability == EvaluationAvailability.ASSESSED
    assert (
        html_metrics["text_fidelity.nid"].evaluation_method == EvaluationMethod.REFERENCE_MEASURED
    )
    assert (
        html_metrics["text_fidelity.nid"].value is not None
        and html_metrics["text_fidelity.nid"].value >= 0.8
    )
    assert html_metrics["layout_quality.heading_recall"].value == 1.0
    assert html_metrics["table_integrity.detection_recall"].value == 1.0
    assert html_metrics["table_integrity.record_match"].value == 1.0
    assert html_metrics["table_integrity.header_accuracy"].value == 1.0

    # PDF has reference_text only -> headings/tables must stay not_assessed!
    pdf_ev = by_name["synthetic_note.pdf"]
    pdf_metrics = {m.metric_name: m for m in pdf_ev.metrics}
    assert pdf_metrics["text_fidelity.nid"].availability == EvaluationAvailability.ASSESSED
    assert pdf_metrics["layout_quality.heading_recall"].availability == (
        EvaluationAvailability.NOT_ASSESSED
    )
    assert pdf_metrics["layout_quality.heading_recall"].value is None
    assert pdf_metrics["table_integrity.detection_recall"].availability == (
        EvaluationAvailability.NOT_ASSESSED
    )
    assert pdf_metrics["layout_quality.pdf_is_tagged"].value is False

    # DOCX and PPTX run cleanly in reference-free mode without fabricating GT metrics
    docx_ev = by_name["policy_memo.docx"]
    assert docx_ev.evaluation_mode == EvaluationMode.REFERENCE_FREE
    docx_metrics = {m.metric_name: m for m in docx_ev.metrics}
    assert docx_metrics["text_fidelity.nid"].availability == EvaluationAvailability.NOT_ASSESSED
    assert docx_metrics["table_integrity.table_count"].value == 1
    assert docx_metrics["rag_readiness.chunk_count"].value >= 1

    pptx_ev = by_name["ops_deck.pptx"]
    assert pptx_ev.evaluation_mode == EvaluationMode.REFERENCE_FREE
    assert pptx_ev.availability == EvaluationAvailability.ASSESSED

    # Security check: raw document text and reference text must NOT leak into evaluation.json
    serialized = eval_report.to_strict_json(indent=2)
    assert "Genflow synthetic test revenue rose cleanly" not in serialized
    assert "Recurring advisory engagements remained stable." not in serialized
    assert "Loopback Bind" not in serialized
    assert "extracted_text" not in serialized

    # Reload validation & round-trip determinism
    eval_path = tmp_path / "evaluation.json"
    eval_path.write_text(serialized, encoding="utf-8")
    reloaded = load_evaluation_report(eval_path)
    assert isinstance(reloaded, EvaluationReport)
    assert reloaded.summary == eval_report.summary

    # Repeat evaluation deterministically
    doc_evals_2 = []
    engine.audit_paths(
        inputs,
        run_id=eval_audit_report.run_id,
        result_callback=lambda item, cr, ad: doc_evals_2.append(
            runner.evaluate_document(
                source_file_path=item.resolved_path,
                audit_result=ad,
                conv_res=cr,
            )
        ),
    )
    assert [d.metrics for d in doc_evals_2] == [d.metrics for d in doc_evals]


def test_loader_rejects_malformed_or_unsupported_evaluation_json(tmp_path: Path) -> None:
    missing = tmp_path / "missing.json"
    with pytest.raises(EvaluationReportLoadError, match="does not exist"):
        load_evaluation_report(missing)

    bad = tmp_path / "bad.json"
    bad.write_text("{broken", encoding="utf-8")
    with pytest.raises(EvaluationReportLoadError, match="not valid JSON"):
        load_evaluation_report(bad)

    wrong_ver = tmp_path / "v2.json"
    wrong_ver.write_text(json.dumps({"schema_version": "2.0.0"}), encoding="utf-8")
    with pytest.raises(EvaluationReportLoadError, match="Unsupported"):
        load_evaluation_report(wrong_ver)


def test_unusable_conversion_yields_unavailable_metrics(tmp_path: Path) -> None:
    broken = tmp_path / "corrupt.pdf"
    broken.write_bytes(b"not actually a pdf")
    engine = AuditEngine(
        config=AuditConfig(engine=EngineConfig(pdf_pipeline="native", pdf_backend="pypdfium2"))
    )
    runner = EvaluationRunner(EvaluationConfig())
    doc_evals = []
    report = engine.audit_paths(
        [broken],
        result_callback=lambda item, cr, ad: doc_evals.append(
            runner.evaluate_document(
                source_file_path=item.resolved_path,
                audit_result=ad,
                conv_res=cr,
            )
        ),
    )
    assert report.documents[0].policy.quality_state == QualityState.FAIL
    ev_report = runner.finalize_report(audit_report=report, doc_evaluations=doc_evals)
    assert ev_report.documents[0].availability == EvaluationAvailability.UNAVAILABLE
    assert all(
        m.availability == EvaluationAvailability.UNAVAILABLE for m in ev_report.documents[0].metrics
    )
