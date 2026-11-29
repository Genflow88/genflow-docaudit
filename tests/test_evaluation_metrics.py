"""Unit tests for Stage 7 Document Fidelity & RAG-readiness evaluation metrics."""

from __future__ import annotations

from docling_core.types.doc import DoclingDocument, TableCell, TableData
from docling_core.types.doc.labels import DocItemLabel

from genflow_docaudit.evaluation.ground_truth import (
    GroundTruthHeadingNode,
    GroundTruthTable,
    GroundTruthTableRow,
)
from genflow_docaudit.evaluation.layout_quality import (
    count_heading_level_skips,
    evaluate_layout_quality,
    extract_docling_headings,
    headings_fuzzy_match,
    normalize_heading_text,
)
from genflow_docaudit.evaluation.models import (
    EvaluationAvailability,
    EvaluationMethod,
    EvaluationReasonCode,
)
from genflow_docaudit.evaluation.retrieval_quality import (
    evaluate_rag_readiness,
    extract_chunks_with_fallback,
    probe_docling_hierarchical_chunker,
)
from genflow_docaudit.evaluation.table_integrity import (
    compute_reference_table_metrics,
    evaluate_table_integrity,
    extract_docling_tables_native,
    normalize_table_value,
    table_values_equal,
)
from genflow_docaudit.evaluation.text_fidelity import (
    compute_normalized_indel_similarity,
    compute_token_overlap_metrics,
    evaluate_text_fidelity,
    normalize_for_fidelity,
)


def _metric_map(metrics):
    return {m.metric_name: m for m in metrics}


def test_text_normalization_nid_token_metrics_and_hygiene() -> None:
    ref = "# 1. Overview\n**Result**: p&lt;0.0001\n| A | B |\n|---|---|\n| 1 | 2 |"
    pred = "## 1. Overview\nResult: p<0.0001\n<table><tr><td>1</td><td>2</td></tr></table>"
    assert "p<0.0001" in normalize_for_fidelity(ref)
    assert "<td>" not in normalize_for_fidelity(pred)

    # PUA glyphs stripped cleanly
    assert normalize_for_fidelity("Item\uf09fone") == "Item one"

    nid_exact, used_approx = compute_normalized_indel_similarity(
        "Revenue rose 12% in Q4.", "Revenue rose 12% in Q4."
    )
    assert nid_exact == 1.0 and not used_approx

    nid_partial, _ = compute_normalized_indel_similarity(
        "The quick brown fox jumps over the lazy dog",
        "The quick brown cat jumps over the dog",
    )
    assert 0.7 < nid_partial < 1.0

    prec, rec, f1 = compute_token_overlap_metrics("alpha beta gamma delta", "alpha beta beta")
    assert prec == round(2 / 3, 4)
    assert rec == 0.5
    assert f1 > 0.5

    # Mode 2 duplicate & near-empty & PUA hygiene check
    doc = DoclingDocument(name="hygiene")
    repeated = "This exact synthetic paragraph appears verbatim twice in this fixture."
    doc.add_text(label=DocItemLabel.PARAGRAPH, text=repeated)
    doc.add_text(label=DocItemLabel.PARAGRAPH, text=repeated)
    doc.add_text(label=DocItemLabel.PARAGRAPH, text="  ")
    raw_text = f"{repeated}\n{repeated}\n\ufffd\ufffd\uf09f"

    metrics = _metric_map(
        evaluate_text_fidelity(
            doc=doc,
            usable=True,
            predicted_markdown_text=raw_text,
            raw_exported_text=raw_text,
            reference_text=None,
        )
    )
    assert metrics["text_fidelity.nid"].availability == EvaluationAvailability.NOT_ASSESSED
    assert metrics["text_fidelity.nid"].value is None
    assert metrics["text_fidelity.duplicate_block_ratio"].value == 0.5
    assert EvaluationReasonCode.DUPLICATE_CONTENT_BLOCKS.value in (
        metrics["text_fidelity.duplicate_block_ratio"].reason_codes
    )
    assert metrics["text_fidelity.empty_block_count"].value == 1
    assert metrics["text_fidelity.pua_or_replacement_char_ratio"].value > 0.005


def test_heading_hierarchy_normalization_and_mode2_skips() -> None:
    assert normalize_heading_text("1.2.3 Risk Factors") == "risk factors"
    assert normalize_heading_text("IV. Appendix A") == "appendix a"
    assert headings_fuzzy_match("1.1 Revenue Breakdown", "Revenue Breakdwn")  # <=2 edits

    doc = DoclingDocument(name="headings")
    doc.add_heading(text="1. Overview", level=1)
    doc.add_heading(text="1.1 Scope", level=3)  # Intentional skip 1 -> 3

    pred_headings, title_count = extract_docling_headings(doc)
    assert title_count == 0
    assert len(pred_headings) == 2
    assert count_heading_level_skips(pred_headings) == 1

    gt = [
        GroundTruthHeadingNode(
            text="1. Overview",
            children=[GroundTruthHeadingNode(text="1.1 Scope", children=[])],
        ),
        GroundTruthHeadingNode(text="2. Missing Section", children=[]),
    ]
    metrics = _metric_map(
        evaluate_layout_quality(
            doc=doc,
            usable=True,
            page_count=6,
            input_format="html",
            source_file_path=None,
            reference_headings=gt,
        )
    )
    assert metrics["layout_quality.heading_precision"].value == 1.0
    assert metrics["layout_quality.heading_recall"].value == round(2 / 3, 4)
    assert metrics["layout_quality.heading_parent_chain_accuracy"].value == 1.0
    assert metrics["layout_quality.heading_level_skip_count"].value == 1
    assert metrics["layout_quality.zero_headings_multi_page"].value is False
    assert (
        metrics["layout_quality.pdf_is_tagged"].availability == EvaluationAvailability.UNAVAILABLE
    )


def test_native_table_extraction_numeric_normalization_and_missing_headers() -> None:
    val, _ = normalize_table_value("$1,250,000")
    assert val == 1_250_000.0
    assert table_values_equal("$1,250,000", "1.25M")
    assert table_values_equal("(45.5%)", "-0.455")
    assert table_values_equal("Policy &amp; Control", "Policy & Control")

    # Build DoclingDocument with headerless TableItem directly
    doc = DoclingDocument(name="tables")
    td = TableData(
        num_rows=2,
        num_cols=2,
        table_cells=[
            TableCell(
                text="Advisory",
                start_row_offset_idx=0,
                end_row_offset_idx=1,
                start_col_offset_idx=0,
                end_col_offset_idx=1,
                column_header=False,
            ),
            TableCell(
                text="$1,250,000",
                start_row_offset_idx=0,
                end_row_offset_idx=1,
                start_col_offset_idx=1,
                end_col_offset_idx=2,
                column_header=False,
            ),
            TableCell(
                text="Platform",
                start_row_offset_idx=1,
                end_row_offset_idx=2,
                start_col_offset_idx=0,
                end_col_offset_idx=1,
                column_header=False,
            ),
            TableCell(
                text="(5.0%)",
                start_row_offset_idx=1,
                end_row_offset_idx=2,
                start_col_offset_idx=1,
                end_col_offset_idx=2,
                column_header=False,
            ),
        ],
    )
    doc.add_table(data=td)

    native_tables = extract_docling_tables_native(doc)
    assert len(native_tables) == 1
    assert all(not r.header for r in native_tables[0].rows)

    gt_tables = [
        GroundTruthTable(
            table_id="t1",
            rows=[
                GroundTruthTableRow(header=True, cells=["Segment", "Amount"]),
                GroundTruthTableRow(header=False, cells=["Advisory", "1.25M"]),
                GroundTruthTableRow(header=False, cells=["Platform", "-0.05"]),
            ],
        )
    ]
    det_p, det_r, rec_match, hdr_acc = compute_reference_table_metrics(gt_tables, native_tables)
    assert det_p == 1.0 and det_r == 1.0
    assert rec_match == round(2 / 3, 4)
    assert hdr_acc == 0.0  # Native column_header flags were False

    mode2 = _metric_map(evaluate_table_integrity(doc=doc, usable=True, reference_tables=None))
    assert mode2["table_integrity.detection_precision"].availability == (
        EvaluationAvailability.NOT_ASSESSED
    )
    assert mode2["table_integrity.header_marked_ratio"].value == 0.0
    assert (
        EvaluationReasonCode.TABLE_MISSING_HEADERS.value
        in mode2["table_integrity.header_marked_ratio"].reason_codes
    )

    # Empty table doc reports unavailable instead of 0.0
    no_tbl_doc = DoclingDocument(name="no-tables")
    no_tbl = _metric_map(
        evaluate_table_integrity(doc=no_tbl_doc, usable=True, reference_tables=None)
    )
    assert no_tbl["table_integrity.table_count"].value == 0
    assert no_tbl["table_integrity.header_marked_ratio"].value is None
    assert (
        no_tbl["table_integrity.header_marked_ratio"].availability
        == EvaluationAvailability.UNAVAILABLE
    )


def test_rag_readiness_chunker_probe_and_deterministic_fallback() -> None:
    # Under base docling-slim (no tree_sitter), probe handles unavailability gracefully
    ok, _err = probe_docling_hierarchical_chunker()
    assert isinstance(ok, bool)

    doc = DoclingDocument(name="rag")
    h1 = doc.add_heading(text="Section 1", level=1)
    doc.add_text(
        label=DocItemLabel.PARAGRAPH,
        text="Short fragment.",
        parent=h1,
    )
    doc.add_heading(text="Section 2", level=1)
    doc.add_text(
        label=DocItemLabel.PARAGRAPH,
        text="Long sentence content. " * 120,
    )

    chunks, backend = extract_chunks_with_fallback(doc, force_fallback=True)
    assert backend == "genflow_docling_tree_fallback"
    assert len(chunks) == 2
    assert chunks[0].headings == ("Section 1",)
    assert chunks[1].headings == ("Section 2",)

    rag_metrics, used_backend = evaluate_rag_readiness(
        doc=doc,
        usable=True,
        target_chunk_max_chars=500,
        tiny_chunk_min_chars=40,
        force_fallback_chunker=True,
    )
    assert used_backend == "genflow_docling_tree_fallback"
    by_name = _metric_map(rag_metrics)
    assert by_name["rag_readiness.chunk_count"].value == 2
    assert by_name["rag_readiness.oversized_chunk_ratio"].value == 0.5
    assert by_name["rag_readiness.fragmented_chunk_ratio"].value == 0.5
    assert by_name["rag_readiness.oversized_chunk_ratio"].evaluation_method == (
        EvaluationMethod.HEURISTIC_DIAGNOSTIC
    )
    assert (
        EvaluationReasonCode.CHUNKER_FALLBACK_USED.value
        in by_name["rag_readiness.chunk_count"].reason_codes
    )
