# Dependency and Architecture Decisions

## 1. `docling` vs. `docling-slim` Selection

### Context
Starting in Docling `2.x` (`2.154.0` verified), upstream splits distribution into:
- `docling`: A dependency-only meta-package pulling `docling-slim[standard]`.
- `docling-slim`: The package containing the `docling` Python module with a minimal 9-package base and granular optional extras (`convert-core`, `format-pdf-pypdfium2`, `format-pdf-docling`, `format-office`, `format-web`, `models-local`, `feat-ocr-*`, `standard`, `all`).

### Decision
`genflow-docaudit` declares **`docling-slim[convert-core,format-pdf-pypdfium2,format-office,format-web]>=2.154.0,<3.0.0`** in core `dependencies`, and exposes `standard` (`docling>=2.154.0,<3.0.0`) and `pdf-ml` (`docling-slim[models-local,feat-ocr-rapidocr]`) as optional extras.

### Trade-offs
| Criterion | `docling-slim` (Selected Base) | `docling` (Meta-package) |
| :--- | :--- | :--- |
| Install footprint | Lightweight (~50–100 MB wheels), no `torch` or model downloads by default | Heavy (multi-GB `torch`, `torchvision`, `rapidocr`, `docling-ibm-models`) |
| Cross-platform wheel availability | Pure wheels on macOS `x86_64`, `arm64`, Linux, Windows | `docling-parse==7.28.0` lacks macOS `x86_64` prebuilt wheels and triggers slow C++ builds |
| Declarative formats (DOCX, XLSX, PPTX, HTML, MD, CSV) | Works out of the box | Works out of the box |
| Model-free PDF (`NativePdfPipeline`) | Works out of the box via `pypdfium2` | Works out of the box |
| ML PDF + Confidence (`StandardPdfPipeline`) | Requires `[pdf-ml]` or `[standard]` extra | Works out of the box |

### Engine Adaptation
`engine.py` uses `importlib.util.find_spec("docling_parse")` when `pdf_backend="auto"` so it selects `ThreadedDoclingParseDocumentBackend` when `docling-parse` is installed and falls back cleanly to `PyPdfiumDocumentBackend` otherwise.

## 2. Version Detection Strategy
Because `DoclingVersion().docling_version` returns `"unknown"` when only `docling-slim` is installed, `get_docling_version_info()` checks `importlib.metadata.version(...)` across both `docling` and `docling-slim` (and `docling-core`).

## 3. Timing & Warning Isolation
- **Timings**: `docling.datamodel.settings.scoped(debug=DebugSettings(profile_pipeline_timings=True))` enables Docling's `TimeRecorder` temporarily for the duration of `audit_paths()` and restores previous settings on exit.
- **Warnings**: `_ScopedWarningCapture` captures Python warnings and `docling.*` log warnings only on the active thread when `doc_batch_concurrency == 1`, avoiding global warning suppression or cross-thread misattribution.
