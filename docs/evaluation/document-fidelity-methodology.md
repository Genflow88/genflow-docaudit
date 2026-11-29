# Document Fidelity & RAG-Readiness Evaluation Methodology

**Product:** Genflow DocAudit — powered by Docling  
**Epistemology Principle:** Strictly separate **measured accuracy against verified ground truth (Mode 1)** from **deterministic structural/statistical heuristics (Mode 2)**. Never promise source-document fidelity when ground truth is absent; missing reference evidence always evaluates to `NOT_ASSESSED`.

---

## 1. Two-Mode Evaluation Framework

| Aspect | Mode 1: Reference-Based Evaluation | Mode 2: Reference-Free Diagnostics |
| :--- | :--- | :--- |
| **Inputs Required** | Converted `DoclingDocument` + validated local reference artifact (`text`, `headings`, `tables`, `reading_order`, or `qa`) | Converted `DoclingDocument` + `ConversionResult` + optional source PDF metadata only |
| **Output Claim** | Empirical similarity / recall / precision / edit-distance against supplied reference | Structural completeness, formatting hygiene, and RAG chunkability risk indicators |
| **Default Availability** | `NOT_ASSESSED` unless matching reference record is supplied & validated | `MEASURED_HEURISTIC` whenever document converted cleanly (`SUCCESS` / `PARTIAL_SUCCESS`) |
| **Can It Guarantee Accuracy?** | Bounded by reference annotation quality (`Limitations` recorded explicitly) | **No.** Heuristic signals cannot detect silent text drops or subtle OCR hallucinations |

Every emitted metric in Stage 7+ MUST include the standardized metadata contract (Section 10):
- `metric_name`: stable dotted identifier (e.g. `text_fidelity.nid`, `table_integrity.header_accuracy`)
- `value`: numeric float/int/bool or `None` (`null` in JSON; never `NaN`/`Inf` and never fabricated `0.0` when unavailable)
- `evaluation_method`: `"reference_measured"` vs `"heuristic_diagnostic"`
- `evidence_source`: `"user_ground_truth_manifest"`, `"docling_document_tree"`, `"pdf_catalog_metadata"`, etc.
- `availability`: `"measured"`, `"heuristic_only"`, `"not_assessed"`, or `"unavailable_in_pipeline"`
- `limitations`: explicit human-readable caveat string
- `reason_codes`: deterministic machine-readable codes explaining anomalies or unavailability

---

## 2. Ground-Truth Input Design (`Mode 1`)

To stay secure, format-agnostic, and free of third-party corpus dependencies, Genflow DocAudit defines a **local-only Ground-Truth Bundle** validated with `discovery.py`-equivalent path-safety controls:

- **Manifest (`ground-truth.manifest.json`):** Maps each target file by `(source_sha256, safe_relative_path)` so moved or renamed files still verify cryptographically, rejecting symlinks escaping the manifest root and rejecting remote URIs (`http://`, `https://`, `s3://`).
- **Supported Reference Modalities (all optional per document):**
  1. **Expected Text / Reading-Order Content (`reference_text_path`):** UTF-8 `.md` or `.txt` (plain reading-order text with inline `<table>` HTML matching BizDocBench's `content.md` specification).
  2. **Expected Heading Hierarchy (`reference_headings_path`):** JSON array of `{ "text": str, "page": int | null, "children": [...] }`.
  3. **Expected Tables (`reference_tables_path`):** JSON array of normalized tables `{ "table_id": str, "page": int | null, "rows": [{ "header": bool, "cells": list[str] }] }`.
  4. **Expected Reading Order (`reference_order_path`):** Optional ordered element list with page + normalized bbox / text anchors.
  5. **Expected RAG QA & Evidence (`reference_qa_path`):** JSON array of `{ "id": str, "question": str, "answer": str | null, "evidence": [{ "text": str, "page": int | null }] }`.

**Security & Privacy Rule for Ground Truth:** Loaded strictly in memory during evaluation; full reference text is NEVER copied into `EvaluationReport` summaries or dashboard payloads (consistent with `extracted_text=None` in Stage 2–5).

---

## 3. Six Evaluation Dimensions (Mode 1 vs Mode 2 Breakdown)

### Dimension A: Text Fidelity
- **Mode 1 (`reference_measured`):**
  - `text_fidelity.nid` (`[0.0, 1.0]`): Normalized Indel Similarity (`rapidfuzz.fuzz.ratio(norm(ref), norm(pred)) / 100.0`) after symmetric NFKC normalization, PUA symbol glyph removal (`U+E000–U+F8FF`), HTML tag stripping before entity unescaping, pipe-table-to-HTML reduction, and case-preserving whitespace normalization.
  - `text_fidelity.word_precision`, `word_recall`, `word_f1`: Token set coverage identifying systematic omissions vs spurious insertions.
  - `text_fidelity.normalized_char_edit_distance`: Character error indicator where exact verbatim fidelity matters (legal/financial clauses).
- **Mode 2 (`heuristic_diagnostic`):**
  - `text_fidelity.duplicate_block_ratio`: Fraction of adjacent or repeated normalized text paragraphs (`>= 40` chars) duplicated cleanly (detects broken repeating header/body extraction loops).
  - `text_fidelity.pua_replacement_char_ratio`: Ratio of Unicode Replacement Characters (`U+FFFD`) and undecoded PUA glyphs (`U+E000–U+F8FF`) per total characters (flags broken custom font encodings without OCR/reference!).

### Dimension B: Table Integrity
- **Mode 1 (`reference_measured`):**
  - `table_integrity.detection_recall` & `detection_precision`: Cell-content fingerprint matching (`>= 0.50` overlap threshold, two-phase primary 1-to-1 + split-fragment phase).
  - `table_integrity.record_match`: Row-by-row column-index-aligned numeric (`$`, `€`, `£`, `¥`, `%`, `(neg)`, `k/M/B` with `1%` tolerance) + fuzzy text (`>= 0.90`) match at `>= 0.80` row threshold.
  - `table_integrity.header_accuracy`: Per gold header column, fraction preserved inside a predicted row explicitly flagged `column_header=True` directly from Docling `TableItem.data.table_cells` (avoiding `export_to_dataframe()` synthetic headers).
  - `table_integrity.teds_score` & `teds_struct_only` (optional `[evaluation]` extra): Adapted MIT `TEDScorer` (`apted` + `lxml`) over HTML tables.
- **Mode 2 (`heuristic_diagnostic`):**
  - `table_integrity.header_marked_ratio`: Fraction of detected `DoclingDocument.tables` containing at least one `column_header=True` cell (alerts when `0%` of multi-row tables mark headers).
  - `table_integrity.empty_cell_ratio` & `irregular_row_width_count`: Checks extracted grid density and ragged columns inside `TableItem.data`.

### Dimension C: Reading Order
- **Mode 1 (`reference_measured`):**
  - Captures global ordering fidelity inside `text_fidelity.nid` automatically (without bounding-box matching), plus optional `reading_order.ard_norm` / `w_ard_norm` (`1 - sum(|pred_idx - gt_idx|) / n^2`) adapted from `docling-eval` when aligned element sequences exist.
- **Mode 2 (`heuristic_diagnostic`):**
  - `reading_order.backward_vertical_jump_count`: Counts large upward vertical Y-coordinate jumps within single-column or non-multicolumn transitions using `DocItem.prov[0].bbox` (flags interleaved multi-column jumps conservatively without claiming global correctness).

### Dimension D: Layout Quality & Hierarchy
- **Mode 1 (`reference_measured`):**
  - `layout_quality.heading_recall`, `heading_precision`, `parent_chain_accuracy`: Case/whitespace/section-number (`1.2.3`, `IV.`, `A.`) normalized fuzzy heading matching (`edit_distance <= 2`) reconstructed from `DocItemLabel.SECTION_HEADER` + `level`.
  - `layout_quality.doc_structure_edit_distance` (optional): `APTED` body-tree edit distance comparing `true_doc.body` vs `pred_doc.body`.
- **Mode 2 (`heuristic_diagnostic`):**
  - `layout_quality.heading_level_skip_count`: Counts hierarchy jumps (`level N -> N+2+`, e.g., H1 -> H3 without H2) and rootless headings.
  - `layout_quality.zero_heading_long_doc_flag`: Flags multi-page documents (`page_count >= 5`) yielding `0` `section_header` items.
  - `layout_quality.pdf_is_tagged`: Native PDF catalog `StructTreeRoot` boolean signal (lightweight `pypdfium2`/PDF dict read without heavy deps; highlights untagged PDFs that rely on geometric inference vs tagged PDFs).

### Dimension E: Business-Document Quality
- Rather than inventing fragile domain classifiers in Stage 7, business quality combines cross-cutting enterprise signals:
  - Numeric/currency/table extraction density across multi-format batches (`PDF`, `DOCX`, `PPTX`, `HTML`).
  - `speed.aggregate_pages_per_sec`: Batch throughput (`total_pages / total_duration_seconds`) alongside per-format coverage breakdown (`coverage_by_format`), preventing short memos from masking latency bottlenecks on 100+ page contracts.

### Dimension F: RAG Readiness
- **Mode 2 (`heuristic_diagnostic`, Local-Only / Zero External Services):**
  - Uses `docling.chunking.HierarchicalChunker` (already shipped inside `docling-core` / `docling-slim` dependency graph; verify availability dynamically without extra model downloads!):
    - `rag_readiness.chunk_count`, `mean_chunk_chars`, `max_chunk_chars`.
    - `rag_readiness.oversized_chunk_ratio`: Fraction of chunks exceeding configurable target RAG token/char budget (e.g., `2,000` chars).
    - `rag_readiness.headingless_chunk_ratio`: Fraction of non-trivial chunks lacking `meta.headings` parent context (which severely degrades dense retrieval precision on contracts & 10-Ks).
    - `rag_readiness.tiny_fragment_ratio`: Fraction of orphan micro-chunks (`< 80` chars) indicating fragmented PDF line/header splitting.
- **Mode 1 (`reference_measured`, Optional `[benchmarks]`):**
  - `rag_readiness.evidence_recall@{2000, 8000, 32000}` over user-supplied QA spans, either via deterministic lexical ranking (BM25 / TF-IDF cosine, **zero external services**) OR user-configured local embedding service (never hardcoded or auto-started).
