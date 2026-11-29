# Repository Comparison: `docling-eval` vs `BizDocBench` for Genflow DocAudit

**Date:** 2026-11-29  
**Product:** Genflow DocAudit — powered by Docling (Genflow Consulting)  
**Scope:** Stage 6 Technical, Architectural, and Licensing Assessment (Read-Only Evaluation; No Source Code Modified)

---

## 1. Executive Summary

Genflow DocAudit currently provides **operational conversion auditing** (`discovery.py`, `engine.py`, `metrics.py`, `policy.py`) producing `BatchAuditReport` (`v1.1.0`), deterministic `PASS / REVIEW / FAIL / NOT_ASSESSED` quality states, offline HTML reports, CSV review queues, and a read-only local dashboard. Expanding into **Document Fidelity & RAG-Readiness Evaluation** requires capabilities that neither `docling-eval` nor `BizDocBench` satisfies cleanly as a drop-in runtime dependency, though **both offer high-value algorithms and patterns**:

- **`docling-eval` ([docling-project/docling-eval](https://github.com/docling-project/docling-eval))** is a mature, well-tested (32 test files, v`1.4.2`) **model & benchmark harness** natively built around `DoclingDocument` and HuggingFace `datasets` Parquet shards. However, its core `pyproject.toml` installs `torch`, `torchmetrics`, `pycocotools`, `datasets`, `evaluate`, `matplotlib`, `nltk`, and the full `docling` meta-package, and several evaluators (`MarkdownTextEvaluator`, `BboxTextEvaluator`) call `nltk.download()` / `evaluate.load("bleu")` at runtime. Its **TEDS** scorer (`docling_eval/evaluators/table/teds.py`), **ARD reading-order metric** (`ReadingOrderEvaluator._compute_ard`), and **APTED document structure edit distance** (`DocStructureEvaluator._compute_struct_scores`) are high value, while the batch Parquet framework is suited for offline/optional `benchmarks` only.
- **`BizDocBench` ([DocSlicer/BizDocBench](https://github.com/DocSlicer/BizDocBench))** is a multi-format (`PDF`, `DOCX`, `PPTX`, `HTML`) document-level RAG & enterprise quality benchmark whose **metric formulas** (`eval/hierarchy.py`, `eval/faithfulness.py`, `eval/table.py`, `eval/rag.py`, `eval/score.py`) map directly to Genflow Consulting's business/RAG audit positioning. Its benchmark scripts require only minimal libraries (`eval/hierarchy.py` is stdlib-only; `eval/faithfulness.py` uses MIT-licensed `rapidfuzz`), **but** it ships zero unit tests (`tests/` absent), has single-commit maintenance history (`c28e5fc`, 2026-07-28), pins AGPL/proprietary parsers (`pymupdf`, `ultralytics`, `marker`, `mineru`, `docslicer`) in `requirements/main.lock.txt` for multi-parser comparison, and evaluates over a HuggingFace corpus of 77 third-party corporate/publisher documents whose publisher terms are NOT MIT-licensed.

**Architectural Verdict:** Do **not** merge either repository or add `docling-eval` / `BizDocBench` into core runtime dependencies. Instead, implement a lightweight native `src/genflow_docaudit/evaluation/` extension using MIT-compatible algorithms/clean-room re-implementations, self-authored Genflow test fixtures, strict `Mode 1 (Reference-based)` vs `Mode 2 (Reference-free heuristic)` separation, and optional `[project.optional-dependencies]` extras only after transitive PyPI license verification.

---

## 2. Side-by-Side Comparison Matrix

| Dimension | `docling-eval` (`v1.4.2`) | `BizDocBench` (`c28e5fc`) | Fit for Genflow DocAudit |
| :--- | :--- | :--- | :--- |
| **Upstream URL** | `https://github.com/docling-project/docling-eval` | `https://github.com/DocSlicer/BizDocBench` | Verified via metadata-only Git inspection |
| **Maintainer & Activity** | IBM (`docling-project`), active through `2026-07-03`, `v1.4.2` | Market Framer Inc. (`DocSlicer`), 1 public commit (`2026-07-28`) | `docling-eval` active; `BizDocBench` young/single-release |
| **Code License** | MIT (`Copyright (c) 2024 IBM`) + per-file MIT SPDX in `table/teds.py` | MIT (`Copyright (c) 2026 Market Framer Inc.`) | Code MIT; parser/dataset locks differ carefully |
| **Dataset / Model License** | Datasets (`DP-Bench`, `OmniDocBench`, `DocLayNet`, `PubTabNet`, etc.) carry independent upstream licenses | 77 real corporate/legal/academic files on HF remain under **original publisher terms** (not MIT) | **Never** bundle third-party corpora in `genflow-docaudit` |
| **Evaluation Granularity** | Page/element/table/doc-level over `DoclingDocument` & `DatasetRecordWithPrediction` | Whole-document (`PDF`, `DOCX`, `PPTX`, `HTML`) + chunk retrieval | Whole-document + native multi-format fits Genflow directly |
| **Text Fidelity Metrics** | Token precision/recall/F1, word edit distance, BLEU (`evaluate`), METEOR (`nltk`) | Whole-document Normalized Indel Similarity (`nid` via `rapidfuzz.fuzz.ratio`) | Symmetric NFKC/`nid` + char/word edit distance is fast, offline, deterministic |
| **Table Integrity Metrics** | `TEDScorer` (HTML APTED structure-only + with-text), row/col delta | Detection recall/precision, row-level normalized numeric/text match, per-column header `<th>` accuracy | Complementary: BizDocBench cell/numeric/header + Docling-eval `TEDScorer` |
| **Reading Order** | `ReadingOrderEvaluator` (`ard_norm`, `w_ard_norm`; Note: runs `ReadingOrderPredictor` on GT!) | Captured indirectly inside `nid` global sequence order | `ard_norm`/`w_ard_norm` math usable if comparing predicted vs GT order |
| **Layout / Structure** | COCO `mAP` (`torchmetrics`, `pycocotools`), IoU, `APTED` body-tree `DocStructureEvaluator` | `heading_recall`, `heading_precision`, `parent_chain_accuracy` | Heading tree accuracy + reference-free structure anomalies high value |
| **RAG Readiness** | Not evaluated directly | `evidence_recall@{2K, 8K, 32K}` using `Docling.HierarchicalChunker` + Ollama `nomic-embed-text` | Structural RAG diagnostics local; embedding retrieval optional/offline-gated |
| **Reference-Free Mode?** | No (all evaluators compare against dataset ground truth; `TimingsEvaluator` is run profiling only) | Partial (`Coverage`, `Speed`, and structural extraction only; quality axes require gold) | Genflow must strictly separate `Mode 1 (GT)` and `Mode 2 (Heuristic)` |
| **Core Runtime Footprint** | Very heavy (`torch`, `torchmetrics`, `pycocotools`, `datasets`, `nltk`, `matplotlib`, `docling`) | Code deps light (`rapidfuzz`, `requests`), lockfile includes AGPL parsers (`pymupdf`, `ultralytics`) + Java + Ollama | Must NOT enter base `genflow-docaudit` install |
| **Test Suite** | `32` test files covering evaluators, CVAT, prediction providers, builders | **None** (`tests/` directory absent) | Genflow must write full deterministic unit tests for every adopted formula |

---

## 3. Alignment with Genflow DocAudit Constraints

| Genflow Product Principle | `docling-eval` Impact | `BizDocBench` Impact | Architectural Conclusion |
| :--- | :--- | :--- | :--- |
| **Lightweight base install (`docling-slim`)** | Breaks constraint if added directly (pulls `torch` & full `docling`) | Lockfile includes `pymupdf` (AGPL) & `torch` for rival tools | Keep core `genflow-docaudit` slim; implement pure/minimal metrics in `evaluation/` |
| **Strictly offline / zero silent downloads** | Violated by `MarkdownTextEvaluator.__init__()` calling `nltk.download()` and `evaluate.load()` | Violated only if `fallback_fetch` or Ollama remote pulls are allowed | Disable implicit downloads; gate optional embedding/BLEU behind explicit offline paths |
| **Preserve `AuditEngine` & `QualityState`** | Consumes Parquet datasets, not `BatchAuditReport` | Evaluates raw parser adapters via `eval/parse.py` | Build post-conversion evaluator consuming `ConversionResult`/`DoclingDocument`/`BatchAuditReport` without altering `FAIL/REVIEW/NOT_ASSESSED/PASS` |
| **No `extracted_text` leakage** | Evaluators store full `true_md` / `pred_md` in output models | Caches full markdown/chunks on disk | Strip full reference/predicted text from default `EvaluationReport` summaries |

---

## 4. Recommended Synthesis Strategy

1. **Adopt Clean-Room Whole-Document & Table/Hierarchy Fidelity (inspired by `BizDocBench`):**
   - Implement symmetric normalization + global `nid` text fidelity (`rapidfuzz`), heading hierarchy accuracy (`heading_recall`, `heading_precision`, `parent_chain_accuracy`), and business table numeric/header integrity directly against `DoclingDocument` items (`TableItem.data.grid`/`table_cells`, avoiding `pandas` dependency caveats).
2. **Adopt Selective Structural Algorithms (from `docling-eval`, MIT):**
   - Selectively reuse/adapt MIT-licensed `TEDScorer` (`apted` + `lxml`), `_compute_ard` normalized ARD formula, and `DocStructureEvaluator` label-tree edit distance strictly inside optional `[evaluation]` extras or offline benchmark helpers.
3. **Add Native Reference-Free Diagnostics (`Mode 2`):**
   - Introduce deterministic **Reference-Free Structural & RAG-Readiness Heuristics** (e.g., PDF `StructTreeRoot` tagged check, heading depth/skip anomalies, table header presence ratio, chunk size/orphan heading statistics) that never fabricate ground-truth accuracy scores (`NOT_ASSESSED` when reference data is absent).
4. **Build Genflow-Owned Licensed Fixtures:**
   - Author original, clean-room synthetic business/RAG documents (PDF tagged + untagged, DOCX, PPTX, HTML) owned by Genflow Consulting for regression testing and Stage 7+ validation.
