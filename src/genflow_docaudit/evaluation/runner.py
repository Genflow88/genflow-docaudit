"""Post-conversion Document Fidelity & RAG-readiness evaluation runner."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from docling.datamodel.base_models import ConversionStatus
from docling.datamodel.document import ConversionResult

from genflow_docaudit.evaluation.ground_truth import (
    LoadedGroundTruthBundle,
    ResolvedGroundTruth,
    load_ground_truth_manifest,
)
from genflow_docaudit.evaluation.layout_quality import evaluate_layout_quality
from genflow_docaudit.evaluation.models import (
    DocumentEvaluation,
    EvaluationAvailability,
    EvaluationBatchSummary,
    EvaluationConfigSnapshot,
    EvaluationMethod,
    EvaluationMode,
    EvaluationReasonCode,
    EvaluationReport,
    MetricResult,
)
from genflow_docaudit.evaluation.retrieval_quality import (
    evaluate_rag_readiness,
    probe_docling_hierarchical_chunker,
)
from genflow_docaudit.evaluation.table_integrity import evaluate_table_integrity
from genflow_docaudit.evaluation.text_fidelity import evaluate_text_fidelity
from genflow_docaudit.models import BatchAuditReport, DocumentAuditResult


@dataclass(frozen=True)
class EvaluationConfig:
    """Configuration options for the Stage 7 Document Fidelity evaluation runner."""

    ground_truth_manifest: Path | None = None
    target_chunk_max_chars: int = 2000
    tiny_chunk_min_chars: int = 80
    near_empty_block_chars: int = 2
    duplicate_block_min_chars: int = 40
    force_fallback_chunker: bool = False


def _export_prediction_markdown_and_text(doc: Any | None) -> tuple[str, str]:
    if doc is None:
        return "", ""
    raw_text = ""
    try:
        raw_text = doc.export_to_text()
    except Exception:
        raw_text = ""

    md_text = ""
    try:
        md_text = doc.export_to_markdown()
    except Exception:
        md_text = raw_text

    return md_text, raw_text


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


class EvaluationRunner:
    """Runs post-conversion evaluation strictly without re-calling Docling conversion."""

    def __init__(self, config: EvaluationConfig | None = None) -> None:
        self.config = config or EvaluationConfig()
        self._ground_truth: LoadedGroundTruthBundle | None = (
            load_ground_truth_manifest(self.config.ground_truth_manifest)
            if self.config.ground_truth_manifest is not None
            else None
        )

    def evaluate_document(
        self,
        *,
        source_file_path: Path | None,
        audit_result: DocumentAuditResult,
        conv_res: ConversionResult | None,
    ) -> DocumentEvaluation:
        """Evaluate one already-converted document in memory without retaining body text."""
        diag = audit_result.diagnostics
        doc = getattr(conv_res, "document", None) if conv_res is not None else None
        usable = (
            conv_res is not None
            and doc is not None
            and getattr(conv_res, "status", None)
            in {ConversionStatus.SUCCESS, ConversionStatus.PARTIAL_SUCCESS}
        )

        # Always verify ground-truth binding cleanly even if conversion failed
        gt_entry: ResolvedGroundTruth | None = None
        if self._ground_truth is not None:
            gt_entry = self._ground_truth.resolve_for_document(
                source_sha256=diag.source_sha256,
                source_name=diag.source_name,
                safe_relative_path=diag.source_path,
            )

        pred_markdown, raw_text = _export_prediction_markdown_and_text(doc if usable else None)

        metrics: list[MetricResult] = []
        metrics.extend(
            evaluate_text_fidelity(
                doc=doc,
                usable=usable,
                predicted_markdown_text=pred_markdown,
                raw_exported_text=raw_text,
                reference_text=gt_entry.reference_text if gt_entry is not None else None,
                near_empty_block_chars=self.config.near_empty_block_chars,
                duplicate_block_min_chars=self.config.duplicate_block_min_chars,
            )
        )
        metrics.extend(
            evaluate_layout_quality(
                doc=doc,
                usable=usable,
                page_count=audit_result.metrics.page_count,
                input_format=diag.input_format,
                source_file_path=source_file_path,
                reference_headings=gt_entry.headings if gt_entry is not None else None,
            )
        )
        metrics.extend(
            evaluate_table_integrity(
                doc=doc,
                usable=usable,
                reference_tables=gt_entry.tables if gt_entry is not None else None,
            )
        )
        rag_metrics, _ = evaluate_rag_readiness(
            doc=doc,
            usable=usable,
            target_chunk_max_chars=self.config.target_chunk_max_chars,
            tiny_chunk_min_chars=self.config.tiny_chunk_min_chars,
            force_fallback_chunker=self.config.force_fallback_chunker,
        )
        metrics.extend(rag_metrics)

        # Determine document evaluation mode and summary availability
        has_ref_measured = any(
            m.evaluation_method == EvaluationMethod.REFERENCE_MEASURED
            and m.availability == EvaluationAvailability.ASSESSED
            for m in metrics
        )
        has_heuristic = any(
            m.evaluation_method == EvaluationMethod.HEURISTIC_DIAGNOSTIC
            and m.availability == EvaluationAvailability.ASSESSED
            for m in metrics
        )

        if has_ref_measured and has_heuristic:
            doc_mode = EvaluationMode.MIXED
        elif has_ref_measured:
            doc_mode = EvaluationMode.REFERENCE_BASED
        else:
            doc_mode = EvaluationMode.REFERENCE_FREE

        if not usable:
            availability = EvaluationAvailability.UNAVAILABLE
        elif has_ref_measured or has_heuristic:
            availability = EvaluationAvailability.ASSESSED
        else:
            availability = EvaluationAvailability.NOT_ASSESSED

        doc_reasons = _dedupe_preserve_order([code for m in metrics for code in m.reason_codes])
        if not usable and EvaluationReasonCode.CONVERSION_UNUSABLE.value not in doc_reasons:
            doc_reasons.insert(0, EvaluationReasonCode.CONVERSION_UNUSABLE.value)
        elif gt_entry is None and EvaluationReasonCode.NO_GROUND_TRUTH.value not in doc_reasons:
            doc_reasons.append(EvaluationReasonCode.NO_GROUND_TRUTH.value)

        limitations: list[str] = []
        if not usable:
            limitations.append("Conversion status precluded structural or fidelity evaluation.")
        elif gt_entry is None:
            limitations.append(
                "No ground-truth annotations matched; reference-based fidelity metrics remain "
                "not_assessed and heuristic diagnostics do not prove source fidelity."
            )
        elif len(gt_entry.modalities) < 3:
            limitations.append(
                "Partial ground-truth modalities supplied "
                f"({', '.join(gt_entry.modalities)}); unannotated dimensions remain not_assessed."
            )

        return DocumentEvaluation(
            source_path=diag.source_path,
            source_name=diag.source_name,
            source_sha256=diag.source_sha256,
            input_format=diag.input_format,
            conversion_status=diag.conversion_status,
            evaluation_mode=doc_mode,
            availability=availability,
            ground_truth_doc_id=gt_entry.doc_id if gt_entry is not None else None,
            ground_truth_modalities=gt_entry.modalities if gt_entry is not None else [],
            reason_codes=doc_reasons,
            limitations=limitations,
            metrics=metrics,
        )

    def finalize_report(
        self,
        *,
        audit_report: BatchAuditReport,
        doc_evaluations: list[DocumentEvaluation],
    ) -> EvaluationReport:
        """Compile batch summary statistics and produce versioned ``EvaluationReport``."""
        evaluated_at = datetime.now(timezone.utc)
        chunker_ok, _ = (
            (False, "forced")
            if self.config.force_fallback_chunker
            else probe_docling_hierarchical_chunker()
        )
        chunker_backend = (
            "docling_hierarchical_chunker" if chunker_ok else "genflow_docling_tree_fallback"
        )

        assessed_docs = sum(
            1 for d in doc_evaluations if d.availability == EvaluationAvailability.ASSESSED
        )
        not_assessed_docs = sum(
            1 for d in doc_evaluations if d.availability == EvaluationAvailability.NOT_ASSESSED
        )
        unavailable_docs = sum(
            1 for d in doc_evaluations if d.availability == EvaluationAvailability.UNAVAILABLE
        )
        ref_based_docs = sum(
            1 for d in doc_evaluations if d.evaluation_mode == EvaluationMode.REFERENCE_BASED
        )
        ref_free_docs = sum(
            1 for d in doc_evaluations if d.evaluation_mode == EvaluationMode.REFERENCE_FREE
        )
        mixed_docs = sum(1 for d in doc_evaluations if d.evaluation_mode == EvaluationMode.MIXED)

        heuristic_warnings = sum(
            1
            for d in doc_evaluations
            for m in d.metrics
            if m.evaluation_method == EvaluationMethod.HEURISTIC_DIAGNOSTIC
            and m.availability == EvaluationAvailability.ASSESSED
            and any(c != EvaluationReasonCode.CHUNKER_FALLBACK_USED.value for c in m.reason_codes)
        )
        ref_assessed_metrics = sum(
            1
            for d in doc_evaluations
            for m in d.metrics
            if m.evaluation_method == EvaluationMethod.REFERENCE_MEASURED
            and m.availability == EvaluationAvailability.ASSESSED
        )
        not_assessed_metrics = sum(
            1
            for d in doc_evaluations
            for m in d.metrics
            if m.availability == EvaluationAvailability.NOT_ASSESSED
        )

        if (ref_based_docs > 0 or mixed_docs > 0) and ref_free_docs > 0 or mixed_docs > 0:
            batch_mode = EvaluationMode.MIXED
        elif ref_based_docs > 0:
            batch_mode = EvaluationMode.REFERENCE_BASED
        else:
            batch_mode = EvaluationMode.REFERENCE_FREE

        paginated_pages = [
            doc.metrics.page_count
            for doc in audit_report.documents
            if doc.metrics.page_count is not None and doc.metrics.page_count > 0
        ]
        durations = [
            doc.metrics.duration_seconds
            for doc in audit_report.documents
            if doc.metrics.duration_seconds is not None and doc.metrics.duration_seconds > 0
        ]
        total_pages = sum(paginated_pages) if paginated_pages else None
        total_duration = round(sum(durations), 6) if durations else None
        agg_pps = (
            round(total_pages / total_duration, 4)
            if total_pages is not None and total_duration is not None and total_duration > 0
            else None
        )

        return EvaluationReport(
            audit_run_id=audit_report.run_id,
            audit_schema_version=audit_report.schema_version,
            evaluation_mode=batch_mode,
            evaluated_at=evaluated_at,
            environment=audit_report.environment,
            config_snapshot=EvaluationConfigSnapshot(
                ground_truth_configured=self._ground_truth is not None,
                chunker_backend=chunker_backend,
                target_chunk_max_chars=self.config.target_chunk_max_chars,
                tiny_chunk_min_chars=self.config.tiny_chunk_min_chars,
                near_empty_block_chars=self.config.near_empty_block_chars,
                duplicate_block_min_chars=self.config.duplicate_block_min_chars,
            ),
            summary=EvaluationBatchSummary(
                total_documents=len(doc_evaluations),
                assessed_documents=assessed_docs,
                not_assessed_documents=not_assessed_docs,
                unavailable_documents=unavailable_docs,
                reference_based_documents=ref_based_docs,
                reference_free_documents=ref_free_docs,
                mixed_documents=mixed_docs,
                heuristic_warning_count=heuristic_warnings,
                reference_assessed_metric_count=ref_assessed_metrics,
                not_assessed_metric_count=not_assessed_metrics,
                total_pages=total_pages,
                total_duration_seconds=total_duration,
                aggregate_pages_per_sec=agg_pps,
            ),
            documents=doc_evaluations,
        )
