# Proposed Stage 7+ Evaluation Architecture (`genflow_docaudit.evaluation`)

**Product:** Genflow DocAudit — powered by Docling  
**Design Goal:** Extend Genflow DocAudit with modular Document Fidelity & RAG-Readiness evaluation without altering `AuditEngine`, `QualityState`, or lightweight base installation.

---

## 1. Architectural Alignment & Boundaries

```mermaid
flowchart TB
    Inputs["Local Inputs (PDF/DOCX/PPTX/HTML/MD)"] --> Discovery["discovery.py (Safe Pre-Conversion Filtering)"]
    Discovery --> AuditEngine["engine.py (Single Docling Conversion Pass)"]
    AuditEngine --> BatchAudit["BatchAuditReport v1.1.0 (PASS / REVIEW / FAIL / NOT_ASSESSED)"]
    AuditEngine -. "In-memory ConversionResult / DoclingDocument (optional hook)" .-> EvalRunner["evaluation/runner.py (Optional Post-Conversion Stage)"]

    GT["Optional Local Ground Truth Bundle (Safe Ref Loader)"] --> EvalRunner
    BatchAudit --> Reports["Static HTML Report / CSV Queue / Local Dashboard"]
    EvalRunner --> EvalReport["EvaluationReport v1.0.0 (Linked by run_id & source_sha256)"]
    EvalReport -. "Optional read-only display (future Stage)" .-> Reports
```

### Non-Negotiable Invariants
1. **Zero Duplicate Conversion:** `evaluation/` NEVER calls `DocumentConverter.convert()`. It consumes `DoclingDocument` / `ConversionResult` already produced inside an `AuditEngine` pass, or persisted exported artifacts (`markdown`, `DoclingDocument` JSON, `BatchAuditReport`).
2. **Operational Policy Immunity:** `policy.py` (`FAIL > REVIEW > NOT_ASSESSED > PASS`) remains strictly untouched. Document Fidelity outcomes use separate evaluation verdicts (`EvaluationAvailability` & measured/heuristic indicator flags), never altering `BatchAuditReport.documents[].policy.quality_state`.
3. **Strict Two-Mode Epistemology:**
   - **Mode 1 — Reference-Based Evaluation:** Runs only when validated local reference artifacts exist for a document (`expected_text`, `expected_tables`, `expected_headings`, `expected_reading_order`, `expected_qa`). Emits measured quantitative scores (`0.0–1.0`).
   - **Mode 2 — Reference-Free Diagnostics:** Runs deterministically using `DoclingDocument` + `ConversionResult` structural signals alone. Emits structural indicators & anomaly warnings (e.g., untagged PDF lacking `StructTreeRoot`, heading level skips, tables missing `column_header` flags, oversized chunks). Never masquerades as ground-truth accuracy; fidelity metrics report `NOT_ASSESSED` when reference data is absent.

---

## 2. Evaluation of Proposed Package Structure

Assessing the candidate layout under `src/genflow_docaudit/evaluation/`:

| Module / Submodule | Stage 6 Design Verdict | Justification & Responsibilities |
| :--- | :--- | :--- |
| **`evaluation/__init__.py`** | **Keep** | Public evaluation exports (`EvaluationRunner`, `EvaluationReport`, `EvaluationConfig`, `EvaluationAvailability`). |
| **`evaluation/models.py`** | **Keep** | Strictly typed Pydantic v2 models (`EvaluationReport`, `DocumentEvaluation`, `MetricResult`, `MetricAvailability`, `GroundTruthManifest`, `EvaluationConfigSnapshot`). Enforces strict JSON (`allow_nan=False`). |
| **`evaluation/ground_truth.py`** | **Keep** | Safe local ground-truth loader mirroring `discovery.py` security rules (no remote URLs, symlink escape check, size limit, SHA-256/`source_path` matching, schema validation). |
| **`evaluation/runner.py`** | **Keep** | Orchestrates Mode 1 (if ground truth matched for doc) and Mode 2 (structural/RAG heuristics) over `DoclingDocument` + `AuditConfig`/`EvaluationConfig`, isolating per-document evaluation errors safely. |
| **`evaluation/text_fidelity.py`** | **Keep (MVP)** | Mode 1 symmetric NFKC/`nid` faithfulness, token/char edit metrics, whitespace-normalized omission/duplication checks. Mode 2 repeated-block/duplication & control-character/PUA anomaly checks. |
| **`evaluation/table_integrity.py`** | **Keep (MVP)** | Mode 1 fingerprint detection recall/precision, numeric/text row record match, per-column header flag accuracy, and optional HTML `TEDS` (`[evaluation]`). Mode 2 native `TableItem` structure checks (empty cell ratio, header presence, irregular column grid). |
| **`evaluation/layout_quality.py`** | **Keep (MVP)** | Mode 1 heading tree `heading_recall`, `heading_precision`, `parent_chain_accuracy`. Mode 2 heading hierarchy checks (missing H1, skipped heading levels e.g. H1->H3, zero-heading long docs, tagged vs untagged PDF `StructTreeRoot` signal). |
| **`evaluation/retrieval_quality.py`** | **Keep (Phase 2 MVP+)** | Mode 2 structural chunking & RAG-readiness indicators (chunk token/char distribution, orphan/headingless chunk ratio, context-window overflow rate, split table risk). Optional Mode 1 `evidence_recall@budget` when QA ground truth + explicit local embedder/lexical scorer are enabled. |
| **`evaluation/reading_order.py`** | **Keep (Phase 2/3)** | Mode 1 element-order `ard_norm` / rank correlation when GT order is supplied; Mode 2 multi-column coordinate monotonicity / page-jump inversion heuristics on `DocItem.prov` bounding boxes. |
| **`evaluation/business_quality.py`** | **Merge / Defer** | **Recommendation:** Avoid premature hard-coded domain rules in initial MVP. Fold domain-agnostic business document checks (table completeness, financial hierarchy depth, numeric density, multi-format PPTX/DOCX/PDF coverage) into `layout_quality.py` and `table_integrity.py`, introducing `business_quality.py` only when domain-specific packs (Financial/Legal contracts) are added in Phase 3+. |
| **`evaluation/benchmarks.py`** | **Keep (Isolated Optional Extra)** | Offline benchmark harness (aggregate `pages_per_sec`, fixed reference speed curve, CSV/JSON benchmark summary) for Genflow internal benchmarking on BYOD corpora. Never required for normal CLI audits. |
| **`evaluation/adapters/docling.py`** | **Keep** | Extracts normalized headings, native `TableItem` cell grids (`column_header`/`row_header`), provenance bounding boxes, reading-order items, and optional chunks directly from `DoclingDocument` (already in memory!). |
| **`evaluation/adapters/docling_eval.py`** | **Optional / Defer to `[benchmarks]`** | Only needed if exporting/converting `BatchAuditReport` + `DoclingDocument` into `docling-eval`'s Parquet `DatasetRecordWithPrediction` for external offline research. Do **not** couple runtime paths to `docling-eval`. |
| **`evaluation/adapters/bizdocbench.py`** | **Drop / Replace with Native Format Loader** | Instead of coupling to `BizDocBench`'s un-tested `cache/` layout or proprietary corpus, support **Genflow Ground-Truth Manifest JSON** (`headings`, `tables`, `reference_text`, `qa`) documented openly for Genflow fixtures & customer gold sets. Optionally support schema import converters cleanly without shipping external data. |

---

## 3. Core Integration Points with Existing Codebase

| Existing Module | Current Role | Stage 7+ Interaction |
| :--- | :--- | :--- |
| **`models.py`** | `BatchAuditReport` `v1.1.0` | Untouched in Stage 6. Stage 7+ links `EvaluationReport` externally by `(run_id, source_sha256)` (or additive nullable summary pointer — see [schema-integration-proposal.md](schema-integration-proposal.md)). |
| **`config.py`** | `DiscoveryConfig`, `EngineConfig`, `PolicyConfig`, `AuditConfig` | Future additive `EvaluationConfig` (ground-truth directory, mode flags, max reference size, PII redaction flag — defaulting to disabled when `--eval` not requested). |
| **`engine.py`** | `AuditEngine.audit_paths()` | Single `DocumentConverter.convert()` call remains authoritative; optional callback/return can pass `(DocumentAuditResult, DoclingDocument)` to `EvaluationRunner` in-process when evaluation is enabled, avoiding re-conversion and avoiding saving `extracted_text` on disk. |
| **`reports/` & `dashboard/`** | Offline HTML/CSV + Read-only loopback dashboard | Stage 7+ renders additive optional Evaluation views strictly from `EvaluationReport` without recomputing scores in JS or altering existing KPIs. |
