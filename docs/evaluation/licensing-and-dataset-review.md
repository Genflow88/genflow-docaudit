# Licensing & Open-Source Dataset Compliance Review

**Product:** Genflow DocAudit — powered by Docling (MIT License)  
**Assessment Scope:** Repository licenses, file-level notices, third-party dependencies, model terms, and dataset redistribution/commercial-use boundaries.

> **Disclaimer:** This is an engineering and SPDX/copyright factual inspection, not formal legal counsel. Final commercial distribution clearance on any third-party dataset or optional model dependency should be confirmed by Genflow Consulting legal review prior to bundling.

---

## 1. Repository & Code License Matrix

| Repository / File | Copyright Owner | License Verified | Copyleft / Restriction Risk | Commercial Use & Redistribution Compatibility |
| :--- | :--- | :--- | :--- | :--- |
| **`genflow-docaudit`** (`LICENSE`) | Genflow Consulting | **MIT** | None | Baseline product license |
| **`docling` / `docling-slim`** (`docling-upstream/LICENSE`) | IBM Corp. | **MIT** | Base `docling-slim[...]` already audited in Stage 1/2 (`pypdfium2` BSD/Apache-2.0, `docling-core` MIT, etc.) | Compatible; preserve `Genflow DocAudit — powered by Docling` attribution and `THIRD_PARTY_NOTICES` |
| **`docling-eval` root** (`LICENSE`) | `Copyright (c) 2024 International Business Machines` | **MIT** | None on IBM evaluation code itself | Code compatible with MIT attribution notice preservation if any MIT snippet is adapted |
| **`docling-eval` `teds.py`** (`docling_eval/evaluators/table/teds.py`) | `Copyright IBM Corp. 2024 - 2024` | **MIT** (`SPDX-License-Identifier: MIT`) | None | Compatible with notice preservation (`apted` + `Distance` + `lxml` deps must stay optional) |
| **`BizDocBench` root** (`LICENSE`) | `Copyright (c) 2026 Market Framer Inc.` | **MIT** (explicitly scoped in `README.md` to benchmark code only) | Zero test suite; clean-room implementation preferred over copying multi-parser harness | Benchmark code MIT; **does NOT license datasets or annotations' underlying text excerpts** |

---

## 2. Dataset & Ground-Truth Annotation Compliance Matrix

> **CRITICAL FINDING:** An MIT license on benchmark code (`BizDocBench/LICENSE` or `docling-eval/LICENSE`) **NEVER** overrides copyrights or licenses of the underlying documents, ground-truth text quotes, or datasets.

| Dataset / Artifact | Source / Hosting | Document Provenance | Copyright / License Terms | Genflow Commercial Bundling / Redistribution Decision |
| :--- | :--- | :--- | :--- | :--- |
| **`BizDocBench` 77-Document Corpus** | HuggingFace (`DocSlicer/BizDocBench` v1.0) | Apple, JP Morgan, HSBC, Aston Martin, Alphabet, Pfizer, AstraZeneca, McKinsey, BCG, KPMG, Lazard, Wachtell, Skadden, Wells Fargo, Microsoft, Adobe, NVIDIA, Novo Nordisk, Boeing 737 flight manual, Land Rover manual, arXiv papers, EU legislation, etc. (`documents.json`) | Explicitly **"remain under their original publishers' terms"** (`BizDocBench/README.md:347`). Mostly proprietary commercial corporate/consulting/legal artifacts without open redistribution grants | **PROHIBITED** from copying, bundling, redistributing, or using as shipped product fixtures |
| **`BizDocBench` `annotations/`** (`content/*.content.md`, `qa/*.qa.json`, `tables/*.tables.json`) | GitHub repo `DocSlicer/BizDocBench` | Verbatim extracts, tables, headings, and answers quoted from the 77 source documents | Even though repo root carries MIT `LICENSE`, ground-truth markdown, table cells, and verbatim QA spans reproduce text from non-MIT proprietary sources | **DO NOT BUNDLE OR REDISTRIBUTE** inside `genflow-docaudit` |
| **`docling-eval` external benchmarks** (`DP-Bench`, `OmniDocBench`, `DocLayNet`, `PubTabNet`, `FinTabNet`, `DocVQA`, `FUNSD`, `XFUND`) | HuggingFace datasets / IBM / academic mirrors | Various academic & corporate collections (e.g., CDLA-Permissive, CC-BY, NC-restricted research sets like FUNSD/XFUND/DocVQA, etc.) | Per-dataset upstream licenses vary wildly; several research datasets restrict commercial use (`CC-BY-NC` / non-commercial research terms) | **DO NOT BUNDLE**; keep offline benchmark adapters (`[benchmarks]`) strictly bring-your-own-dataset (BYOD) |
| **`docling-eval/tests/data/` CVAT & synthetic invoice fixtures** | GitHub repo `docling-eval` | PDFs, PNGs, CVAT XMLs, Canva/SDG test samples | Subject to mixed upstream/test provenance | **DO NOT RELY ON OR COPY**; author fresh Genflow-owned fixtures instead |
| **Genflow-Owned Clean-Room Business Fixtures (Proposed)** | Created natively by Genflow Consulting inside `genflow-docaudit/tests/fixtures/` | Synthetically authored financial report, contract, multi-column memo, PPTX summary, HTML spec (tagged + untagged PDFs, DOCX, PPTX, HTML) | **100% Genflow Consulting copyright (MIT)** | **SAFE** for commercial shipping, CI testing, demos, and public documentation |

---

## 3. Third-Party Dependency & Model License Review

Before adding any optional extra (`[evaluation]` or `[benchmarks]`) in Stage 7+, every candidate library and model weight must clear **license compatibility (zero GPL/AGPL contagion in install graphs)**:

| Candidate Package / Runtime | Typical Role | Observed Risk / Concern | Action Needed Before `pyproject.toml` Change |
| :--- | :--- | :--- | :--- |
| **`rapidfuzz`** | Fast C++/Cython indel distance (`nid` faithfulness) | Historically MIT-licensed on PyPI; avoids pure-Python slowdown | **Verify exact PyPI metadata / wheel `LICENSE` before adding** (`[evaluation]` candidate) |
| **`apted`** | Tree edit distance for HTML `TEDS` & `DoclingDocument` trees | Lightweight pure Python tree edit distance | Verify MIT license in package metadata (`pip show` / `RECORD`) |
| **`lxml`** | HTML `<table>` parsing for `TEDS` | BSD-3-Clause (verify wheel binary `libxml2`/`libxslt` notices) | Safe optional dependency for `TEDS` |
| **`Distance` / `editdistance`** | Levenshtein helper (`teds.py`, `keyvalue_evaluator.py`) | `Distance` (`0.1.3`) is unmaintained (2013, GPL/BSD check required!); easily replaced in 15 lines of pure Python or `rapidfuzz` | **Avoid unmaintained `Distance` (`0.1.3`)** — replace `distance.levenshtein` cleanly with `rapidfuzz.distance.Levenshtein` or stdlib/clean-room DP! |
| **`pymupdf` / `pymupdf4llm` / `ultralytics`** (seen in `BizDocBench/requirements/main.lock.txt`) | Competing parsers in BizDocBench | **AGPLv3** (strong copyleft incompatible with MIT commercial distribution without AGPL obligations) | **HARD BLOCK** — NEVER install or link into `genflow-docaudit` |
| **`torch` / `torchmetrics` / `pycocotools` / `datasets` / `nltk` / `evaluate`** (`docling-eval` core) | `docling-eval` research/HF/ML stack | Multi-GB footprint, silent `nltk`/`evaluate` HF network calls, C extensions | **EXCLUDE from core & `[evaluation]`**; consider only if user supplies external `docling-eval` in isolated `[benchmarks]` |
| **`Ollama` + `nomic-embed-text`** (`BizDocBench/eval/embed_cache.py`) | Local chunk embedding for RAG retrieval check | External daemon (`localhost:11434`), separate `nomic-embed-text` model pull (~274 MB) | Never auto-start or auto-pull; support **user-supplied explicit local endpoint or deterministic lexical BM25/TF-IDF readiness check** |

---

## 4. Attribution & Notice Obligations

1. Preserve `Genflow DocAudit — powered by Docling` and existing `THIRD_PARTY_NOTICES` for upstream `docling` and `docling-core`.
2. If any MIT-licensed code/algorithm from `docling-eval` (such as `TEDScorer` pattern from `table/teds.py`, `Copyright IBM Corp. 2024`) is adapted or ported, preserve copyright and MIT permission notices cleanly in `THIRD_PARTY_NOTICES` and file header attribution.
3. Because Genflow DocAudit's Stage 6 design specifies **clean-room independent implementation** of metric formulas inspired by published `BizDocBench` specs (`hierarchy`, `faithfulness`, `table`, `retrieval`, `speed`) rather than verbatim copying of `BizDocBench` parser harnesses or datasets, copyright hygiene remains clean while avoiding `BizDocBench`'s lack of unit tests and `pandas`/`requests`/`Ollama` hard-wiring.
