# Target Repository 2 Analysis: `BizDocBench`

**Repository:** `https://github.com/DocSlicer/BizDocBench`  
**Inspected Revision:** `main` (`c28e5fc`, `2026-07-28`, `Initial public release`)  
**Code License:** MIT License (`Copyright (c) 2026 Market Framer Inc.`)  
**Dataset Hosting:** HuggingFace (`DocSlicer/BizDocBench`, tag `v1.0`) — **NOT downloaded or redistributed** during this assessment.

---

## 1. Repository Architecture & Execution Model

`BizDocBench` is a clean, purpose-built document-parsing benchmark focused specifically on **native digital business documents** (`PDF`, `DOCX`, `PPTX`, `HTML`) used in enterprise RAG and AI agent workflows:

```text
BizDocBench/
├── documents.json            # Manifest of 77 documents (id, domain, format, pages, origin_url, ground_truth flags)
├── annotations/              # Human-authored ground truth (subset of 77 docs per axis)
│   ├── hierarchy/            # 9 *.headings.json + markdown outlines
│   ├── content/              # 9 *.content.md reading-order renderings
│   ├── tables/               # 12 *.tables.json + xlsx review workbooks
│   └── qa/                   # 19 *.qa.json (246 Q&A pairs + verbatim evidence spans) + HOWTO_qa_authoring.md
├── annotation_tools/         # Draft seeding & compiler scripts
├── eval/
│   ├── parse.py              # Step 1: Timing + parse caching + chunk generation
│   ├── hierarchy.py          # Step 2: heading_recall, heading_precision, parent_chain_accuracy
│   ├── faithfulness.py       # Step 3: Normalized Indel Similarity (nid)
│   ├── table.py              # Step 4: detection recall/precision, record_match, header_accuracy
│   ├── rag.py & embed_cache.py # Step 5: evidence_recall@2K/8K/32K (Ollama nomic-embed-text)
│   ├── score.py              # Step 6: Equal-weighted composite score & per-format breakdowns
│   └── parsers/              # 8 parser adapters + isolated-venv JSON-RPC workers
├── requirements/             # main.lock.txt (252 packages), marker.lock.txt, mineru.lock.txt
└── results/ & scripts/
```

---

## 2. Corpus Coverage & Ground-Truth Verification

Direct programmatic inspection of `documents.json` confirms the exact corpus claims:

* **Total Documents:** `77` real-world documents (`3` to `1,952` pages; note `eval/score.py` docstring mentions `78`, whereas `documents.json` and `README.md` accurately contain `77`).
* **Format Breakdown:** `46` PDF (`17` tagged / `29` untagged per `CONTRIBUTING.md`), `12` PPTX, `10` HTML, `9` DOCX. Scanned/handwritten OCR-dependent documents are explicitly out of scope.
* **Domain Breakdown:** Legal (`21`), Finance (`19`), Technical (`12`), Academic (`10`), Business (`8`), Policy (`7`).
* **Annotation Coverage (`ground_truth` flags in `documents.json`):**
  * **Speed & Coverage:** `77 / 77` documents (`parse_pages_per_sec`, `docs_parsed`)
  * **Hierarchy (`*.headings.json`):** `9 / 77`
  * **Faithfulness (`*.content.md`):** `9 / 77`
  * **Tables (`*.tables.json`):** `12 / 77`
  * **RAG Retrieval (`*.qa.json`):** `19 / 77` (`246` Q&A pairs reported)

---

## 3. Evaluation Methodology & Reported Dimensions

### 3.1 Coverage (`eval/score.py`)
* Fraction of in-scope documents parsed cleanly **without errors and without helper fallbacks** (`fetch_assisted` HTTP fallback or `parse_assisted` SGML preprocessing count as `0` for Coverage and quality axes, and are excluded from Speed).
* Matches Genflow DocAudit's philosophy of tracking pre-conversion rejections and `conversion_status` separately (`processed_count`, `pass/review/not_assessed/fail`).

### 3.2 Speed (`eval/parse.py`, `eval/score.py`)
* Measures uncached parse wall time (`parse()` only, excluding chunking), computing **aggregate throughput (`total_pages / total_seconds`)** separately from macro-averaged per-document throughput, normalized via `clamp(log10(1 + pps) / log10(1 + 50.0), 0, 1)` against a fixed `50 pages/sec` reference.
* Genflow DocAudit already records `duration_seconds` (`v1.1.0`) and `input_page_count`/`page_count`; adding aggregate `pages_per_sec` at batch summary level is trivial and purely stdlib arithmetic.

### 3.3 Heading Hierarchy (`eval/hierarchy.py`)
* **Metrics:** `heading_recall`, `heading_precision`, `parent_chain_accuracy`.
* **Algorithm:** Pure Python stdlib (`re`, Levenshtein `edit_distance`). Normalizes headings by lowercasing, collapsing whitespace, and stripping leading decimal (`1.2.3`), Roman (`IV.`), or alpha (`A.`) numbering; fuzzy match accepts `edit_distance <= 2`. `extract_docling()` reconstructs parent edges via a depth stack over `DoclingDocument.iterate_items()` (`label == "section_header"` + `item.level`).
* **Caveat Identified:** `compute_metrics()` performs two independent greedy sweeps rather than strict 1-to-1 bipartite assignment, which is forgiving when identical heading titles repeat in a document (e.g., repeated `"Summary"` or `"Appendix"`). Genflow should document this exact behavior or offer strict duplicate-aware matching as well.

### 3.4 Content Faithfulness (`eval/faithfulness.py`)
* **Metric:** Normalized Indel Distance similarity (`nid = rapidfuzz.fuzz.ratio(norm(gold), norm(pred)) / 100.0`).
* **Algorithm Highlights:**
  * Carefully addresses real parser/ground-truth normalization pitfalls: strips Private-Use-Area symbol bullets (`U+E000–U+F8FF`), strips real HTML tags *before* `html.unescape()` (so `p<0.0001` is preserved safely), converts GFM pipe tables to HTML tags before tag stripping so pipe tables and `<table>` HTML collapse to identical cell text, preserves letter case, and collapses whitespace.
* **Caveat:** Requires whole-document human-authored reading-order Markdown/text gold (`*.content.md`), which is the hardest reference artifact for enterprise users to author.

### 3.5 Table Integrity (`eval/table.py`)
* **Metrics:** `table_detection_recall`, `table_detection_precision`, `table_record_match`, `table_header_accuracy`.
* **Algorithm Highlights:**
  * Two-phase fingerprint overlap matcher (`>= 0.50` threshold; phase 1 strict 1-to-1 greedy, phase 2 attaches split fragments of already-matched gold tables so split tables don't count as false positives).
  * Numeric normalization (`normalize_value`) parses currency symbols (`$€£¥`), percentages (`-> ratio`), parenthesized negatives (`(12.5)` -> `-12.5`), thousands separators, and `k`/`m`/`b`/`thousand`/`million`/`billion` suffixes with `1%` relative tolerance, falling back to `difflib.SequenceMatcher` (`>= 0.90`).
  * `header_accuracy_score` scores per gold header column whether its normalized content appears in a row **explicitly flagged as a header**.
* **Important Docling Bug/Caveat Found in `eval/table.py:307-311`:**
  * `extract_docling(doc)` calls `table.export_to_dataframe(doc=doc)` and treats `df.columns` as `header_rows`! As `eval/table.py` itself notes, `export_to_dataframe()` *always* synthesizes `df.columns` (so Docling can never signal "headerless table" through that path) and introduces a `pandas` dependency. Genflow DocAudit's native evaluation engine should read `TableItem.data.table_cells` (`column_header` / `row_header` flags natively provided by `docling-core`) instead of `export_to_dataframe()`!

### 3.6 Retrieval Quality (`eval/rag.py`, `eval/embed_cache.py`)
* **Metric:** `evidence_recall@{2000, 8000, 32000}` character budgets (`evidence_recall`).
* **Algorithm:** Chunks parsed outputs (using `docling.chunking.HierarchicalChunker`, prepending `c.meta.headings[-1]` when separated), embeds via **local Ollama (`http://localhost:11434/api/embeddings`, `nomic-embed-text`)** with SHA-256 disk caching, ranks chunks by cosine similarity, truncates at `2K / 8K / 32K` chars, and checks whitespace-normalized verbatim span recall (falling back to verbatim answer match).
* **Operational Trade-Off:** Requires an external running **Ollama daemon** and downloaded `nomic-embed-text` model weights, violating zero-service simplicity for base CLI runs. Better suited as an optional `benchmarks` / local RAG harness integration (with an optional local lexical BM25/token fallback or user-configured local embedder).

---

## 4. Critical Gaps, Maintenance & Dataset Risks
1. **Zero Test Coverage:** No `tests/` directory exists in `BizDocBench`. Any algorithm inspired by `BizDocBench` MUST be re-verified with comprehensive Genflow unit tests (including edge cases like empty strings, duplicate headings, malformed numeric cells, spanning multi-row headers, and Unicode).
2. **Dataset Copyright & Publisher Terms:** Every document in the 77-file HuggingFace corpus originates from external issuers (corporate 10-Ks, McKinsey/BCG/Lazard decks, Boeing 737 manual, AmLaw firm memos, EU statutes). Even though `eval/` Python scripts are MIT-licensed (`Market Framer Inc.`), **dataset redistribution or commercial reuse in Genflow products is legally restricted without per-publisher clearance**, and `annotations/content/` + `annotations/qa/` + `annotations/tables/` contain verbatim quotes from those works.
3. **Methodology Reusability:** Metric definitions and evaluation methodology themselves are mathematical/procedural specifications — Genflow Consulting can independently implement clean-room equivalents inside `src/genflow_docaudit/evaluation/` and validate them against **100% Genflow-authored, MIT-licensed synthetic and clean-room business/RAG test fixtures**.
