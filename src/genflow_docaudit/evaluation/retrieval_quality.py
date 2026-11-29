"""Reference-free structural chunking & RAG-readiness diagnostics (Mode 2 MVP)."""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from docling_core.types.doc.labels import DocItemLabel

from genflow_docaudit.evaluation.models import (
    EvaluationAvailability,
    EvaluationMethod,
    EvaluationReasonCode,
    MetricResult,
)


@dataclass(frozen=True)
class StructuralChunk:
    """Minimal chunk metadata used purely for deterministic size/hierarchy checks."""

    text: str
    headings: tuple[str, ...]


@lru_cache(maxsize=1)
def probe_docling_hierarchical_chunker() -> tuple[bool, str | None]:
    """Probe whether ``docling.chunking.HierarchicalChunker`` imports and runs cleanly.

    Base ``docling-slim`` installations typically omit ``tree_sitter``; this check
    detects availability without installing extra packages.
    """
    try:
        from docling.chunking import HierarchicalChunker
        from docling_core.types.doc import DoclingDocument

        probe_doc = DoclingDocument(name="genflow-chunker-probe")
        hdr = probe_doc.add_heading(text="Section 1", level=1)
        probe_doc.add_text(label=DocItemLabel.PARAGRAPH, text="Probe paragraph.", parent=hdr)
        list(HierarchicalChunker().chunk(probe_doc))
        return True, None
    except Exception as exc:  # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}"


def extract_chunks_with_fallback(
    doc: Any,
    *,
    force_fallback: bool = False,
) -> tuple[list[StructuralChunk], str]:
    """Chunk a DoclingDocument via HierarchicalChunker if available, else native fallback."""
    if not force_fallback:
        available, _ = probe_docling_hierarchical_chunker()
        if available:
            from docling.chunking import HierarchicalChunker

            chunks: list[StructuralChunk] = []
            for item in HierarchicalChunker().chunk(doc):
                headings_raw = getattr(getattr(item, "meta", None), "headings", None) or []
                txt = (getattr(item, "text", None) or "").strip()
                if txt:
                    chunks.append(
                        StructuralChunk(
                            text=txt,
                            headings=tuple(str(h) for h in headings_raw if str(h).strip()),
                        )
                    )
            return chunks, "docling_hierarchical_chunker"

    return _fallback_structural_chunks(doc), "genflow_docling_tree_fallback"


def _fallback_structural_chunks(doc: Any) -> list[StructuralChunk]:
    """Deterministic fallback chunker built purely over ``DoclingDocument.iterate_items()``.

    Maintains an active section-heading stack and groups non-heading body blocks per
    section, keeping tables as atomic units when present so RAG-readiness indicators
    remain well-defined under lightweight ``docling-slim`` installations.
    """
    heading_stack: list[str] = []
    chunks: list[StructuralChunk] = []
    buffer: list[str] = []

    def _flush() -> None:
        if not buffer:
            return
        joined = "\n\n".join(buffer).strip()
        buffer.clear()
        if joined:
            chunks.append(StructuralChunk(text=joined, headings=tuple(heading_stack)))

    for item, _ in doc.iterate_items():
        label_val = getattr(item, "label", None)
        label_str = label_val.value if isinstance(label_val, DocItemLabel) else str(label_val)

        if label_str == DocItemLabel.TITLE.value:
            txt = (getattr(item, "text", None) or "").strip()
            if txt:
                _flush()
                heading_stack = [txt]
            continue

        if label_str == DocItemLabel.SECTION_HEADER.value:
            txt = (getattr(item, "text", None) or "").strip()
            if txt:
                _flush()
                depth = max(1, int(getattr(item, "level", 1) or 1))
                heading_stack = heading_stack[: depth - 1]
                heading_stack.append(txt)
            continue

        # Tables emit cleanly as standalone structural chunks when non-empty
        data = getattr(item, "data", None)
        if data is not None and (getattr(data, "grid", None) or getattr(data, "table_cells", None)):
            _flush()
            grid = getattr(data, "grid", None)
            if grid:
                table_lines = [
                    " | ".join((getattr(c, "text", None) or "").strip() for c in row)
                    for row in grid
                ]
                table_txt = "\n".join(line for line in table_lines if line.strip(" |"))
            else:
                cells = getattr(data, "table_cells", None) or []
                table_txt = " | ".join(
                    (getattr(c, "text", None) or "").strip()
                    for c in cells
                    if (getattr(c, "text", None) or "").strip()
                )
            if table_txt:
                chunks.append(StructuralChunk(text=table_txt, headings=tuple(heading_stack)))
            continue

        txt = (getattr(item, "text", None) or "").strip()
        if txt:
            buffer.append(txt)

    _flush()
    return chunks


def evaluate_rag_readiness(
    *,
    doc: Any | None,
    usable: bool,
    target_chunk_max_chars: int = 2000,
    tiny_chunk_min_chars: int = 80,
    force_fallback_chunker: bool = False,
) -> tuple[list[MetricResult], str]:
    """Produce Mode 2 reference-free RAG chunkability diagnostics (never retrieval recall)."""
    results: list[MetricResult] = []
    chunker_ok, _ = (
        (False, "forced") if force_fallback_chunker else probe_docling_hierarchical_chunker()
    )
    resolved_backend = (
        "docling_hierarchical_chunker" if chunker_ok else "genflow_docling_tree_fallback"
    )

    if not usable or doc is None:
        for name, unit in (
            ("rag_readiness.chunk_count", "count"),
            ("rag_readiness.mean_chunk_chars", "chars"),
            ("rag_readiness.max_chunk_chars", "chars"),
            ("rag_readiness.oversized_chunk_ratio", "ratio"),
            ("rag_readiness.headingless_chunk_ratio", "ratio"),
            ("rag_readiness.fragmented_chunk_ratio", "ratio"),
        ):
            results.append(
                MetricResult(
                    metric_name=name,
                    dimension="rag_readiness",
                    value=None,
                    unit=unit,
                    availability=EvaluationAvailability.UNAVAILABLE,
                    evaluation_method=EvaluationMethod.NOT_EVALUATED,
                    evidence_source="conversion_result",
                    limitations="Document conversion did not yield a usable DoclingDocument.",
                    reason_codes=[EvaluationReasonCode.CONVERSION_UNUSABLE.value],
                )
            )
        return results, resolved_backend

    chunks, backend_used = extract_chunks_with_fallback(doc, force_fallback=force_fallback_chunker)
    fallback_reasons = (
        [EvaluationReasonCode.CHUNKER_FALLBACK_USED.value]
        if backend_used == "genflow_docling_tree_fallback"
        else []
    )
    evidence_src = (
        "docling.chunking.HierarchicalChunker"
        if backend_used == "docling_hierarchical_chunker"
        else "docling_document_tree_fallback_chunker"
    )

    chunk_count = len(chunks)
    results.append(
        MetricResult(
            metric_name="rag_readiness.chunk_count",
            dimension="rag_readiness",
            value=chunk_count,
            unit="count",
            availability=EvaluationAvailability.ASSESSED,
            evaluation_method=EvaluationMethod.HEURISTIC_DIAGNOSTIC,
            evidence_source=evidence_src,
            limitations=(
                "Heuristic structural chunk count; does not measure semantic retrieval recall."
            ),
            reason_codes=fallback_reasons,
        )
    )

    if chunk_count == 0:
        for name, unit in (
            ("rag_readiness.mean_chunk_chars", "chars"),
            ("rag_readiness.max_chunk_chars", "chars"),
            ("rag_readiness.oversized_chunk_ratio", "ratio"),
            ("rag_readiness.headingless_chunk_ratio", "ratio"),
            ("rag_readiness.fragmented_chunk_ratio", "ratio"),
        ):
            results.append(
                MetricResult(
                    metric_name=name,
                    dimension="rag_readiness",
                    value=None,
                    unit=unit,
                    availability=EvaluationAvailability.UNAVAILABLE,
                    evaluation_method=EvaluationMethod.NOT_EVALUATED,
                    evidence_source=evidence_src,
                    limitations="No non-empty structural chunks were extracted.",
                    reason_codes=[
                        *fallback_reasons,
                        EvaluationReasonCode.NO_CHUNKS_EXTRACTED.value,
                    ],
                )
            )
        return results, backend_used

    lengths = [len(c.text) for c in chunks]
    mean_chars = round(statistics.mean(lengths), 2)
    max_chars = max(lengths)
    oversized_ratio = round(
        sum(1 for length in lengths if length > target_chunk_max_chars) / chunk_count, 4
    )
    headingless_ratio = round(sum(1 for c in chunks if len(c.headings) == 0) / chunk_count, 4)
    fragmented_ratio = round(
        sum(1 for length in lengths if length < tiny_chunk_min_chars) / chunk_count, 4
    )

    results.append(
        MetricResult(
            metric_name="rag_readiness.mean_chunk_chars",
            dimension="rag_readiness",
            value=mean_chars,
            unit="chars",
            availability=EvaluationAvailability.ASSESSED,
            evaluation_method=EvaluationMethod.HEURISTIC_DIAGNOSTIC,
            evidence_source=evidence_src,
            limitations="Mean character length across extracted structural chunks.",
            reason_codes=fallback_reasons,
        )
    )
    results.append(
        MetricResult(
            metric_name="rag_readiness.max_chunk_chars",
            dimension="rag_readiness",
            value=max_chars,
            unit="chars",
            availability=EvaluationAvailability.ASSESSED,
            evaluation_method=EvaluationMethod.HEURISTIC_DIAGNOSTIC,
            evidence_source=evidence_src,
            limitations="Maximum single-chunk character length; unsplit sections raise max size.",
            reason_codes=fallback_reasons,
        )
    )
    results.append(
        MetricResult(
            metric_name="rag_readiness.oversized_chunk_ratio",
            dimension="rag_readiness",
            value=oversized_ratio,
            unit="ratio",
            availability=EvaluationAvailability.ASSESSED,
            evaluation_method=EvaluationMethod.HEURISTIC_DIAGNOSTIC,
            evidence_source=evidence_src,
            limitations=(
                f"Fraction of chunks exceeding {target_chunk_max_chars} characters (heuristic "
                "context-budget risk only)."
            ),
            reason_codes=(
                [*fallback_reasons, EvaluationReasonCode.CHUNKS_OVERSIZED.value]
                if oversized_ratio > 0.0
                else fallback_reasons
            ),
        )
    )
    results.append(
        MetricResult(
            metric_name="rag_readiness.headingless_chunk_ratio",
            dimension="rag_readiness",
            value=headingless_ratio,
            unit="ratio",
            availability=EvaluationAvailability.ASSESSED,
            evaluation_method=EvaluationMethod.HEURISTIC_DIAGNOSTIC,
            evidence_source=evidence_src,
            limitations=(
                "Fraction of chunks without enclosing section/title context; front-matter or "
                "unstructured documents elevate this ratio."
            ),
            reason_codes=(
                [*fallback_reasons, EvaluationReasonCode.CHUNKS_HEADINGLESS.value]
                if headingless_ratio > 0.5
                else fallback_reasons
            ),
        )
    )
    results.append(
        MetricResult(
            metric_name="rag_readiness.fragmented_chunk_ratio",
            dimension="rag_readiness",
            value=fragmented_ratio,
            unit="ratio",
            availability=EvaluationAvailability.ASSESSED,
            evaluation_method=EvaluationMethod.HEURISTIC_DIAGNOSTIC,
            evidence_source=evidence_src,
            limitations=(f"Fraction of micro-chunks under {tiny_chunk_min_chars} characters."),
            reason_codes=(
                [*fallback_reasons, EvaluationReasonCode.CHUNKS_FRAGMENTED.value]
                if fragmented_ratio > 0.4
                else fallback_reasons
            ),
        )
    )

    return results, backend_used
