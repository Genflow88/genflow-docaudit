# Dependency, Runtime, Security & Performance Impact Assessment

**Product:** Genflow DocAudit — powered by Docling  
**Baseline Footprint:** Python `>=3.10`, `docling-slim[convert-core,format-pdf-pypdfium2,format-office,format-web]>=2.154.0,<3.0.0`, `pydantic`, `pydantic-settings` (no PyTorch or multi-GB ML wheels in base install).

---

## 1. Comparative Resource & Dependency Footprint

| Aspect | `docling-eval` (`pyproject.toml`) | `BizDocBench` (`requirements/main.lock.txt`) | Proposed Genflow Native `evaluation/` |
| :--- | :--- | :--- | :--- |
| **Heavy ML / GPU Frameworks** | `torch>=2.5.1`, `torchmetrics>=1.6.0` (core deps!) | `torch==2.13.0`, `torchvision`, `transformers`, `timm`, `ultralytics` (benchmark lockfile) | **None** in base or MVP `[evaluation]` |
| **Native Compilers / Non-Python Runtimes** | `pycocotools` (C/Cython wheel/compiler), `docling` full meta-package | `Java 11+ JRE` (OpenDataLoader), `llama-server` (Marker), `Ollama` (`nomic-embed-text`) | **None** for core heuristics/hierarchy; prebuilt pure wheels only in optional `[evaluation]` |
| **Implicit Network Downloads** | **Yes:** `MarkdownTextEvaluator` / `BboxTextEvaluator` call `nltk.download()` & `evaluate.load("bleu")`; HF `datasets` loads Parquet hubs | `eval/parse.py` falls back to `fallback_fetch` on HTTP errors; `embed_cache.py` posts to `localhost:11434` (requires prior `ollama pull`) | **Zero implicit network access.** Strictly air-gapped local files; `fail-closed` on URLs/remote refs |
| **CPU / Memory Cost per Document** | High when pixel rasterization / COCO mAP runs (`PixelLayoutEvaluator` needed batch bounding for OOM prevention in commit `835a73d`) | Low–Moderate (`rapidfuzz` is C++-fast; `eval/rag.py` embeds chunks sequentially via Ollama) | **Milliseconds** for Mode 2 heuristics, hierarchy, and table cell match; `< 50 MB` incremental RAM |

---

## 2. Optional Dependency Group Design (Unpopulated Pending Stage 7 Verification)

Per Stage 6 constraints, `[project.optional-dependencies]` in `pyproject.toml` is **NOT populated now**. Recommended future grouping structure:

```toml
[project.optional-dependencies]
# Future Stage 7+ optional groups — exact versions & PyPI wheel licenses to verify prior to adding:
evaluation = []   # Target lightweight pure/prebuilt libs (e.g., rapidfuzz for NID, apted + lxml for HTML TEDS)
benchmarks = []   # Target offline BYOD benchmark orchestration / optional docling-eval Parquet adapter
```

### Mandatory Pre-Population Checklist (Stage 7 Gate)
1. **Base CLI Must Not Break:** Normal `genflow-docaudit audit`, `report`, and `dashboard` commands MUST run with zero imports from optional evaluation packages; missing optional libraries cleanly degrade individual optional metrics (e.g., `table_integrity.teds_score` -> `availability: "unavailable_extra_missing"`).
2. **Verify Each Wheel's License & Pure/Prebuilt Status:** Confirm MIT/BSD license metadata on PyPI (`rapidfuzz`, `apted`, `lxml`) and verify prebuilt wheels exist on macOS (`arm64` + `x86_64`) and Linux (`x86_64` + `aarch64`), especially rejecting unmaintained `Distance==0.1.3` and any AGPL packages (`pymupdf`, `ultralytics`).
3. **Never Pull Full `docling` or `torch` Into `[evaluation]`:** Keep `docling-slim` compatibility intact so air-gapped CI containers stay under a few hundred MB rather than multi-GB CUDA stacks.

---

## 3. Security & Privacy Controls for Reference-Based Evaluation

1. **Path-Traversal & Symlink Escape Prevention:** `evaluation/ground_truth.py` MUST reuse `discovery.py` root-containment validation: reject `..` escaping the declared `--ground-truth-dir`, reject symlinks resolving outside the reference root, enforce strict file size bounds (e.g., `<= 50 MiB` per reference file), and reject any remote URLs (`http://`, `https://`, `file://` external hosts, `s3://`).
2. **SHA-256 Content Binding:** Prefer matching documents to reference entries via `source_sha256` (with safe relative path fallback) so corrupted/swapped files never cross-pollinate reference text or scores.
3. **No Extracted Text or Reference Leakage:** Strip both `extracted_text` and ground-truth text spans before writing default `evaluation.json`, static HTML, CSV, or `/api/evaluation`. Diagnostic mismatch snippets (if opted into `--verbose` CLI) should stay concise, truncated, and opt-in only.
4. **No Untrusted Code Execution:** Parse reference YAML/JSON/HTML/Markdown using `json.loads` / `pydantic` / `lxml.html` safely without `eval`, `pickle`, `yaml.load` (unsafe), or external network resolution (disable external DTD/entity loading in `lxml`).
5. **No Telemetry & No Implicit Model Pulls:** Even for future RAG retrieval tests, never silently query remote embedding APIs (`OpenAI`, `Anthropic`, HF Inference) or spawn background model downloads.
