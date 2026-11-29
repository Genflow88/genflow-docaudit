# Prioritized Implementation Roadmap & MVP Definition (Stage 7+)

**Product:** Genflow DocAudit — powered by Docling  
**Planning Horizon:** Initial Stage 7 MVP + Fast-Follow Releases (Capped at 5 Prioritized Capabilities)

---

## 1. Capability Prioritization Matrix

Ranked strictly by: **User Value**, **Technical Feasibility**, **Licensing Safety**, **Complexity**, **Runtime Impact**, **Maintenance Burden**, and **Product Differentiation**.

| Rank | Capability | Modes Supported | Source Inspiration & Exact Mechanism | Dependencies Added (Future) | User Value & Differentiation | Complexity / Runtime Impact | Licensing & Security Risk |
| :---: | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **Reference-Free Structural & RAG-Readiness Diagnostics** *(Header hierarchy hygiene, tagged PDF check, table header/grid completeness, `HierarchicalChunker` chunk stats)* | **Mode 2 (Heuristic)** | Original Genflow heuristics + `BizDocBench/eval/hierarchy.py` (`section_header` + `level`), `table.py` native `TableItem` flags, `docling_adapter.py` (`HierarchicalChunker`) | **Zero extra runtime deps** (`docling-core` + `pypdfium2` already installed!) | **Very High** — works on 100% of customer batches immediately with **zero ground truth needed** | Low complexity; `< 20 ms`/doc runtime overhead | **None** (100% clean-room; no external datasets/models) |
| **2** | **Heading Hierarchy & Table Integrity Fidelity Evaluator** *(`heading_recall`/`precision`/`parent_chain_accuracy`, table `detection_recall`/`precision`, normalized numeric `record_match`, native `header_accuracy`)* | **Mode 1 (Reference-Based)** | Clean-room implementation from `BizDocBench/eval/hierarchy.py` & `eval/table.py` adapted directly to `DoclingDocument` `TableItem.data.table_cells` | **Zero extra runtime deps** (pure stdlib `re`, `difflib`, `json`) | **High** — solves real financial/legal enterprise failures (`$1.2M` vs `(1,200,000)`, missing `<th>` headers, flattened section trees) | Medium complexity; `< 50 ms`/doc | **Clean** (MIT-safe clean-room algorithms; validated on Genflow fixtures) |
| **3** | **Global & Token Text Fidelity (`nid` + Token Diff)** | **Mode 1 (Measured) & Mode 2 (Dup/Encoding Hygiene)** | Symmetric normalization + Normalized Indel Similarity (`BizDocBench/eval/faithfulness.py`) + token precision/recall/F1 (`docling-eval/markdown_text_evaluator.py` math without `nltk`/`evaluate` network calls) | Optional `[evaluation]` `rapidfuzz` (or `difflib` stdlib fallback when `[evaluation]` not installed!) | **High** — gives RAG engineers measurable text extraction regression gates in CI | Low–Medium complexity; fast in C++ (`rapidfuzz`) | **Clean** (`rapidfuzz` MIT verify before adding; zero network) |
| **4** | **Batch Throughput & Multi-Format Coverage Reporting + `EvaluationReport` (`evaluation.json`) & UI Exposure** | **Both Modes** | `BizDocBench/eval/score.py` aggregate `total_pages / total_seconds`, per-format coverage split, plus Stage 5 sibling-artifact pattern | **Zero extra runtime deps** (`pydantic` already installed) | **High** — ties evaluation into CLI, HTML, and local dashboard cleanly without breaking `BatchAuditReport` `v1.1.0` | Low–Medium complexity; negligible overhead | **None** |
| **5** | **Deterministic RAG Retrieval Survival (`evidence_recall@budget`) & Optional HTML `TEDS`** | **Mode 1 (Measured, Optional)** | Clean-room `BizDocBench/eval/rag.py` chunk recall (`@2K/@8K/@32K`) using deterministic local lexical/BM25 ranker by default (+ optional user-supplied local embedder) & optional `TEDScorer` (`docling-eval/evaluators/table/teds.py`, MIT) | Optional `[evaluation]` (`apted`, `lxml`) / explicit user embedder only for vector mode | **High Differentiation** for Genflow Consulting — proves chunks retain answers inside context windows | Medium–High complexity | **Verify MIT/BSD wheel notices** for `apted`, `lxml` prior to Stage 7 |

*Explicitly Deferred Beyond Top 5:* COCO layout `mAP` (`torch` / `torchmetrics` / `pycocotools`), pixel-level segmentation masks, key-value graph Hungarian matching, reading-order model training/eval requiring `docling_ibm_models` weights, and offline multi-parser comparison (`Marker`/`MinerU`/`AGPL` tools).

---

## 2. Smallest Useful MVP (Stage 7 Scope)

The **Smallest Useful MVP** delivers immediate value to both reference-free everyday users and regression-testing teams while adding **zero mandatory dependencies**:

1. **Package Core (`src/genflow_docaudit/evaluation/`):**
   - `models.py` (`EvaluationReport` `v1.0.0`, `DocumentEvaluation`, `MetricResult` with explicit `availability`, `evaluation_method`, `limitations`, `reason_codes`)
   - `ground_truth.py` (safe local `ground-truth.manifest.json` loader with SHA-256 verification and containment checks)
   - `adapters/docling.py` (extracts `DocItem` headings, `TableItem.data.table_cells`, provenance bboxes, and optional `HierarchicalChunker` chunks from already-converted `DoclingDocument`)
   - `layout_quality.py`, `table_integrity.py`, `text_fidelity.py`, `retrieval_quality.py` (Mode 2 structural/RAG chunkability diagnostics + Mode 1 hierarchy/table/text metrics cleanly using stdlib + optional `rapidfuzz`)
   - `runner.py` (single post-conversion hook consuming in-memory `ConversionResult` / `DoclingDocument` — never re-converting!)
2. **Genflow-Owned Test & Benchmark Corpus (`tests/fixtures/`):**
   - Hand-authored, MIT-safe Genflow synthetic corporate corpus: tagged + untagged financial PDF, legal clause DOCX, executive summary PPTX, and technical spec HTML with Genflow-authored ground-truth manifest.
3. **Minimal Additive UX:**
   - Optional `--eval` / `--ground-truth-dir` flags writing sibling `evaluation.json` alongside `audit.json` (`BatchAuditReport` `v1.1.0` unchanged).
   - Keep `genflow-docaudit audit` default runtime and dependencies **100% untouched** when `--eval` is not invoked.

---

## 3. Recommended Phase Breakdown After Approval

- **Phase A (Stage 7 MVP):** Implement `evaluation/` core (`models`, `ground_truth`, `adapters/docling`, `layout_quality`, `table_integrity`, `text_fidelity`, Mode 2 RAG chunk diagnostics, `runner`), Genflow-owned synthetic fixtures, CLI `--eval` flag writing `evaluation.json`, and full unit tests (`0` new core runtime deps).
- **Phase B (Stage 8 — Optional Extras & UI):** Verify PyPI licenses (`rapidfuzz`, `apted`, `lxml`), enable optional `genflow-docaudit[evaluation]` (`TEDScorer` + fast `nid`), add read-only `Fidelity & RAG` section to HTML report and Stage 5 local dashboard (`/api/evaluation`).
- **Phase C (Stage 9 — Offline Benchmark Suite `[benchmarks]`):** Optional offline BYOD benchmark CLI (`aggregate pages/sec`, lexical + optional user-configured local embedder `evidence_recall@{2K,8K,32K}`, and optional `docling-eval` Parquet export adapter) — isolated strictly in `[benchmarks]`.
