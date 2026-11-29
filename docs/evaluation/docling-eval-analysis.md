# Target Repository 1 Analysis: `docling-eval`

**Repository:** `https://github.com/docling-project/docling-eval`  
**Inspected Revision:** `main` (`f998acb`, `2026-07-03`, version `1.4.2`)  
**Repository License:** MIT License (`Copyright (c) 2024 International Business Machines`)

---

## 1. Repository Architecture & Package Structure

`docling-eval` is an official companion benchmarking and model-evaluation toolkit built for `docling` and `docling-core`. Its codebase is organized into six main subpackages under `docling_eval/`:

```text
docling_eval/
├── aggregations/          # Cross-run consolidation (consolidator.py, multi_evalutor.py)
├── campaign_tools/        # CVAT annotation workflows, S3/HF uploads, static review bundle builder
├── cli/                   # Typer CLI (docling_eval.cli.main:app: create, create-gt, create-eval, evaluate, visualize)
├── datamodels/            # BenchMarkColumns, EvaluationModality, DatasetRecord, DatasetRecordWithPrediction
├── dataset_builders/      # Builders for DP-Bench, OmniDocBench, DocLayNet, FinTabNet, PubTabNet, Pub1M, FUNSD, CVAT
├── evaluators/            # Metric evaluators subclassing BaseEvaluator
│   ├── base_evaluator.py
│   ├── bbox_text_evaluator.py
│   ├── doc_structure_evaluator.py
│   ├── keyvalue_evaluator.py
│   ├── layout_evaluator.py
│   ├── markdown_text_evaluator.py
│   ├── ocr_evaluator.py + ocr/
│   ├── pixel_layout_evaluator.py + pixel/
│   ├── readingorder_evaluator.py
│   ├── table_evaluator.py + table/teds.py
│   ├── timings_evaluator.py
│   └── stats.py
├── prediction_providers/  # DoclingProvider, FileProvider, TableFormerProvider, AWS/Azure/Google/DocTags
└── utils/ & visualisation/
```

**Dataset-Centric Execution Model:**  
Unlike Genflow DocAudit (which audits arbitrary local batches and produces per-run diagnostics/triage artifacts), `docling-eval` revolves around **HuggingFace `datasets` Parquet shards** defined by `BenchMarkColumns` and validated row-by-row via `DatasetRecordWithPrediction.model_validate(data)`.

---

## 2. Detailed Evaluation of Priority Capabilities

### 2.1 Text Fidelity Evaluation
* **Modules:** `docling_eval/evaluators/markdown_text_evaluator.py`, `bbox_text_evaluator.py`, `ocr_evaluator.py`
* **Key Symbols:**
  * `MarkdownTextEvaluator`, `PageMarkdownEvaluation`, `DatasetMarkdownEvaluation`
  * `compute_nltk_scores(true_txt, pred_txt)` -> `f1_score`, `precision`, `recall`, `edit_distance` (normalized token Levenshtein), `meteor`
  * `compute_bleu_score(bleu_eval, true_txt, pred_txt)` (uses `evaluate.load("bleu")`)
  * `BboxTextEvaluator`: Matches ground-truth and predicted `DoclingDocument` bounding boxes by maximum IoU before computing token text metrics (`bleu`, `f1_score`, `precision`, `recall`, `edit_distance`, `meteor`).
* **Runtime Suitability Finding (Critical):**
  * `MarkdownTextEvaluator.__init__()` executes `self._bleu_eval = evaluate.load("bleu")`, `nltk.download("popular", quiet=True)`, and `nltk.download("punkt_tab", quiet=True)`. `BboxTextEvaluator` similarly calls `nltk.download("popular", quiet=True)`.
  * These hidden initialization downloads violate Genflow DocAudit's strict offline / air-gapped requirement.
* **Classification:**
  * Token precision/recall/F1 and edit-distance math -> **Runtime-compatible if reimplemented cleanly with stdlib/lightweight packages (no `nltk`/`evaluate` auto-downloads)**.
  * Full `MarkdownTextEvaluator` / `BboxTextEvaluator` classes -> **Offline benchmark only** (and require HuggingFace Parquet shards).

### 2.2 Table Extraction Accuracy
* **Modules:** `docling_eval/evaluators/table_evaluator.py`, `docling_eval/evaluators/table/teds.py`
* **Key Symbols:**
  * `TEDScorer` (in `table/teds.py`, `Copyright IBM Corp. 2024 - 2024`, `SPDX-License-Identifier: MIT`): Computes Tree Edit Distance-based Similarity `[0.0, 1.0]` over HTML `<table>` DOM trees (`lxml.html` + `apted.APTED` + `distance.levenshtein`) in two modes: `structure_only=True` and `structure_only=False`.
  * `TableEvaluation`, `DatasetTableEvaluation`, `is_complex_table(table: TableItem)` (`row_span > 1 or col_span > 1`), `evaluate_tables(...)`.
* **Dependencies for `TEDScorer`:** Only `apted`, `Distance`, `lxml` — does **not** require `torch`, `datasets`, or `matplotlib`!
* **Classification:**
  * `TEDScorer` & `is_complex_table` -> **Runtime-compatible (with optional `[evaluation]` dependencies)** when paired with HTML/DOM ground-truth tables.
  * `TableEvaluator.__call__` -> **Offline benchmark only** (Parquet loading + `matplotlib` histogram saving).

### 2.3 Reading-Order Evaluation
* **Module:** `docling_eval/evaluators/readingorder_evaluator.py`
* **Key Symbols:** `ReadingOrderEvaluator`, `PageReadingOrderEvaluation`, `DatasetReadingOrderEvaluation`, `ReadingOrderEvaluator._compute_ard(reading_order)`
* **Important Limitation Observed in Source:**
  * Lines 89–95 explicitly raise `ValueError` if `external_document_loader is not None`: `ReadingOrderEvaluator` **only** runs `docling_ibm_models.reading_order.reading_order_rb.ReadingOrderPredictor()` directly on `ground_truth_doc` items rather than comparing external/predicted `DoclingDocument` reading order sequences against ground truth!
  * However, `_compute_ard()` implements a pure mathematical metric: **Normalized Average Relative Distance (`ard_norm` in `[0, 1]`)** and area-weighted **`w_ard_norm`**.
* **Classification:**
  * `_compute_ard` index-displacement math -> **Runtime-compatible** if adapted to align predicted vs ground-truth elements first.
  * `ReadingOrderEvaluator` class -> **Research / internal Docling reading-order model benchmark only** (`docling_ibm_models` + CVAT/Parquet).

### 2.4 Layout & Structural Accuracy
* **Modules:**
  * `docling_eval/evaluators/layout_evaluator.py` (`LayoutEvaluator`, `ImageLayoutEvaluation`, `DatasetLayoutEvaluation`): Imports `torch` and `torchmetrics.detection.mean_ap.MeanAveragePrecision`; computes COCO `mAP@[0.5:0.05:0.95]`, `map_50`, `map_75`, area-weighted IoU, and pixel/segmentation precision/recall/F1.
  * `docling_eval/evaluators/pixel_layout_evaluator.py` + `pixel/`: Raster-level pixel confusion matrix over segmented pages (`pycocotools`, Pillow, concurrency pools — note commit `835a73d` addressed OOM on large datasets).
  * `docling_eval/evaluators/doc_structure_evaluator.py` (`DocStructureEvaluator`, `_compute_struct_scores`): Uses `apted.APTED` (`PerEditOperationConfig`) over `true_doc.body` vs `pred_doc.body` label trees (`DoclingDocument`).
* **Classification:**
  * `LayoutEvaluator` & `PixelLayoutEvaluator` -> **Offline benchmark only** (requires bounding-box/mask ground truth, `torch`, `torchmetrics`, `pycocotools`).
  * `DocStructureEvaluator._compute_struct_scores` -> **Optional evaluation / reference-based mode** (`apted` only, compares two `DoclingDocument` trees).

### 2.5 Ground-Truth Models, Annotations & Timings
* **Models (`datamodels/types.py`, `datamodels/dataset_record.py`):** Strong typed Pydantic models (`BenchMarkColumns`, `EvaluationModality`, `BenchMarkNames`, `PredictionFormats`), plus `FileDatasetBuilder` (`dataset_builders/file_dataset_builder.py`) and `ExternalDoclingDocumentLoader`.
* **Campaign / Review Tools (`campaign_tools/`):** CVAT annotation export/import pipelines and static `review_bundle_builder.py` (HTML/CSS/JS review bundle for human annotation inspection).
* **Timings (`timings_evaluator.py`):** `TimingsEvaluator` aggregates `pipeline_total` and per-stage page timings from dataset prediction metadata. Genflow DocAudit already captures monotonic wall-clock `duration_seconds` (`v1.1.0`) and Docling `TimingStage` metrics (`metrics.py:extract_timings`), so `TimingsEvaluator` offers no new runtime capability.
* **Key-Value / OCR (`keyvalue_evaluator.py`, `ocr_evaluator.py`):** Domain-specific (`FUNSD`/`XFUND` Hungarian `scipy.optimize.linear_sum_assignment` on `KeyValueItem` graphs, and word-level OCR boxes on `SegmentedPage`). Deferred / research-only for Stage 7+ unless form-extraction auditing is requested.

---

## 3. Existing Docling Integration & Test Coverage
- **Docling Coupling:** Depends on `docling>=2.56.1,<3.0.0` (the full meta-package, NOT `docling-slim`) and `docling-core>=2.48.0,<3.0.0`. Genflow DocAudit's core currently runs cleanly on `docling-slim>=2.154.0,<3.0.0`.
- **Tests:** `tests/` contains **32 test modules** plus sample fixtures under `tests/data/` (`annotations_cvat.zip`, CVAT cases, DocLayNet Doctags samples, synthetic `doclingsdg` invoice/table samples), indicating strong test discipline.
- **Reusability Summary:** Selective extraction/adaptation of MIT-licensed `TEDScorer` (`table/teds.py`), ARD reading-order formula, and `DoclingDocument` structure edit distance fits cleanly inside an optional `evaluation` module without dragging `docling-eval`'s core dependencies (`torch`, `datasets`, `nltk`, `evaluate`, `pycocotools`, `docling`) into Genflow DocAudit's runtime.
