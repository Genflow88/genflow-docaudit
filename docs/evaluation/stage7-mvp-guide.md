# Stage 7 MVP: Document Fidelity & RAG-Readiness Evaluation Guide

**Product:** Genflow DocAudit — powered by Docling  
**Evaluation Schema Version:** `1.0.0` (`SUPPORTED_EVALUATION_SCHEMA_VERSIONS = {"1.0.0"}`)  
**Ground-Truth Manifest Version:** `1.0.0` (`GROUND_TRUTH_MANIFEST_VERSION = "1.0.0"`)

---

## 1. Design Principle & Separation of Concerns

Genflow DocAudit explicitly distinguishes **operational conversion status** (`BatchAuditReport`: `PASS`, `REVIEW`, `FAIL`, `NOT_ASSESSED`) from **document fidelity** (`EvaluationReport` in `evaluation.json`):
- A document can convert cleanly (`SUCCESS`) while silently losing sections or headers.
- A heuristic warning (`HEADING_LEVEL_SKIP`, `UNTAGGED_PDF_STRUCTURE`, `CHUNKS_OVERSIZED`) is an indicator, **never** proof of extraction fidelity or inaccuracy.
- Missing ground-truth references ALWAYS produce `availability = "not_assessed"` (`value = null`), never `0.0`.
- When `--eval` / `--ground-truth-manifest` / `--eval-out` are **not** passed, `genflow-docaudit audit` runs identically to Stage 4–5 without creating `evaluation.json`.

---

## 2. Chunker Compatibility Under Base `docling-slim`

At Stage 7 verification on Python `3.12.16` with `docling-slim==2.154.0`:
- Probing `from docling.chunking import HierarchicalChunker` fails with `ModuleNotFoundError: No module named 'tree_sitter'` because optional `tree_sitter` is omitted in slim installations.
- Per Stage 7 design, `genflow_docaudit.evaluation.retrieval_quality.probe_docling_hierarchical_chunker()` checks availability dynamically without installing packages. When unavailable, `extract_chunks_with_fallback()` uses our deterministic `_fallback_structural_chunks()` over `DoclingDocument.iterate_items()`, recording `chunker_backend = "genflow_docling_tree_fallback"` and reason code `CHUNKER_FALLBACK_USED`.

---

## 3. CLI Usage & Dashboard Display

```bash
# Mode 2 (Reference-free structural & RAG-readiness diagnostics)
genflow-docaudit audit ./docs --pdf-pipeline native --eval -o ./audit-output --overwrite

# Mode 1 + Mode 2 (Mixed: measured GT metrics where matched, heuristics everywhere)
genflow-docaudit audit ./docs \
  --pdf-pipeline native \
  --ground-truth-manifest ./tests/fixtures/genflow_synthetic/ground-truth.manifest.json \
  -o ./audit-output \
  --overwrite

# View audit.json and sibling evaluation.json in the loopback dashboard
genflow-docaudit dashboard ./audit-output/audit.json
```

The dashboard automatically detects sibling `evaluation.json` via `/api/artifacts`, exposes `/api/evaluation` (read-only, `Cache-Control: no-store`), renders the **Fidelity & RAG** tab + Detail Inspector metric cards, and isolates malformed or missing `evaluation.json` safely without blocking operational audit triage.

---

## 4. Vendor-Neutral Ground-Truth Manifest Format (`manifest_version = "1.0.0"`)

Manifests are local JSON files validated via `load_ground_truth_manifest()` with strict path containment (`manifest_path.parent`), SHA-256 hex matching, symlink-escape rejection, and remote-URI rejection (`GroundTruthMismatchError` raised if `source_name`/`safe_relative_path` matches an entry with a different SHA-256).

Minimal synthetic example (from [tests/fixtures/genflow_synthetic/ground-truth.manifest.json](../../tests/fixtures/genflow_synthetic/ground-truth.manifest.json)):

```json
{
  "manifest_version": "1.0.0",
  "description": "Genflow Consulting clean-room manifest example.",
  "documents": [
    {
      "doc_id": "gf-synth-brief-html",
      "source_sha256": "<64-char-lowercase-sha256>",
      "source_name": "quarterly_brief.html",
      "reference_text": "Genflow Synthetic Brief ...",
      "headings": [
        {
          "text": "1. Executive Summary",
          "children": [
            { "text": "1.1 Revenue Breakdown", "children": [] }
          ]
        }
      ],
      "tables": [
        {
          "table_id": "rev-1",
          "rows": [
            { "header": true, "cells": ["Segment", "Revenue", "Growth"] },
            { "header": false, "cells": ["Advisory", "1.25M", "0.125"] }
          ]
        }
      ]
    }
  ]
}
```

---

## 5. Dependency & Licensing Status

- **Zero new mandatory or optional runtime dependencies added** in `pyproject.toml`. All text normalization, Allison-Dix bit-parallel LCS `nid`, heading Levenshtein & stack inference, native `TableItem.data.table_cells` grid parsing, and fallback structural chunking use Python standard library + existing `docling-core` / `pypdfium2` runtime APIs.
- Zero third-party corpora, external annotations, AGPL packages (`pymupdf`, `ultralytics`), `torch`, `datasets`, `nltk`, `evaluate`, or Ollama daemons are included.
