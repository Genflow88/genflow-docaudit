# Genflow DocAudit

**Genflow DocAudit — powered by Docling**

A local-first Python document quality diagnostics and audit engine developed by **Genflow Consulting** for RAG, LLM, and AI document ingestion workflows.

> **Independent Product Notice:** Genflow DocAudit is an independent product built by Genflow Consulting. It wraps upstream [Docling](https://github.com/docling-project/docling) (`>=2.154.0,<3.0.0`) as a runtime dependency and is **not** a fork of Docling, nor is it authored or endorsed by the Docling contributors.

---

## Overview

Document ingestion pipelines for RAG and AI often fail silently: scanned PDFs yield zero text, partial page timeouts go unnoticed, or declarative documents (DOCX, CSV, HTML) lack confidence scores altogether.

Genflow DocAudit transforms local document conversion runs into:

- **Typed, versioned audit diagnostics (`schema_version: 1.0.0`)** serialized to strict RFC 8259 JSON (no `NaN` or `Infinity`).
- **Deterministic quality states** (`PASS`, `REVIEW`, `FAIL`, `NOT_ASSESSED`) with strict precedence (`FAIL > REVIEW > NOT_ASSESSED > PASS`) and explicit machine-readable reason codes.
- **Privacy-preserving reports** that exclude document body text and absolute host paths by default.

## Relationship to Docling

- **Upstream dependency**: Uses Docling's `DocumentConverter.convert_all(..., raises_on_error=False)` public SDK API, `ConversionResult`, `ConfidenceReport`, and `DoclingDocument`.
- **No upstream modifications**: Genflow DocAudit does not copy, vendor, or modify Docling source code.
- **No bundled weights**: ML model weights are never bundled in this repository or package. Air-gapped deployments can supply pre-downloaded models via `EngineConfig(artifacts_path=...)`.

## Local-First Architecture

All discovery, hashing, conversion, metrics extraction, and policy evaluation run locally on the host machine:

- **Safe Discovery (`discovery.py`)**: Rejects remote URLs/URI schemes, rejects generic ZIP/archive files, enforces pre-conversion `max_file_size_bytes`, verifies symlink containment within permitted input roots, and computes incremental SHA-256 digests.
- **Isolated Conversion (`engine.py`)**: Disables remote fetching (`enable_remote_services=False`, `enable_remote_fetch=False`, `allow_external_plugins=False`), captures scoped per-document warnings and Docling timings without permanently mutating global settings, and isolates per-document failures.
- **Normalized Metrics (`metrics.py`)**: Distinguishes paginated (`PDF`, `IMAGE`, `METS_GBS`) from unpaginated declarative formats (`DOCX`, `CSV`, `HTML`, `MD`), counts both `texts` and `tables`/`pictures` plus `export_to_text()`, and converts `NaN`/unimplemented scores (such as `table_score`) to `None`.
- **Deterministic Policy (`policy.py`)**: Evaluates `FAIL > REVIEW > NOT_ASSESSED > PASS`. Missing or unspecified confidence **never** produces `PASS` and never causes an automatic `FAIL` on its own.

## Current Capabilities & Stage 2 Scope

**Implemented in Stage 2 (Core Engine Foundation):**
- Safe local input discovery (`discover_inputs`)
- Core local conversion & audit engine (`AuditEngine`)
- Structural & confidence metrics extraction (`extract_metrics`, `extract_confidence`)
- Deterministic policy classifier (`evaluate_policy`)
- Versioned Pydantic v2 audit models (`BatchAuditReport`, `DocumentAuditResult`)
- Isolated test suite covering discovery, engine, metrics, policy, and security

**Planned for Future Stages (Not Yet Implemented):**
- Full CLI experience (`genflow_docaudit.cli`)
- Static HTML audit report generator (`genflow_docaudit.reports.html`)
- Local interactive review dashboard (`genflow_docaudit.dashboard`)

## Current Limitations

- **Python requirement**: Requires Python `>=3.10,<4.0` (matching Docling `2.154.0`).
- **Confidence availability**: Docling `2.154.0` populates confidence scores only in `StandardPdfPipeline`. Declarative formats (`DOCX`, `CSV`, `HTML`, `MD`, etc.) and `NativePdfPipeline` return `UNSPECIFIED` confidence and therefore evaluate to `NOT_ASSESSED` (or `REVIEW`/`FAIL` if empty/errored).
- **`table_score` unimplemented**: Upstream Docling leaves `table_score` as `NaN`; Genflow DocAudit normalizes it to `None`.
- **Standard ML PDF pipeline extra**: Base installation uses `docling-slim` with `pypdfium2`, Office, and Web extras so lightweight environments install cleanly without multi-GB ML wheels or C++ source builds on platforms lacking `docling-parse` wheels (e.g., macOS `x86_64`). Full `StandardPdfPipeline` ML inference requires installing `[pdf-ml]` or `[standard]`.
- **Concurrent warning attribution**: Document-level warning capture requires single-threaded conversion (`doc_batch_concurrency == 1`); if concurrent batch execution is enabled, attribution is explicitly marked unavailable.

## Installation & Development Setup

```bash
# 1. Create an isolated Python >=3.10 virtual environment
python3.12 -m venv .venv
source .venv/bin/activate

# 2. Install lightweight local-first engine + dev tools
pip install -e ".[dev]"

# Optional: install full Docling ML PDF stack (StandardPdfPipeline + RapidOCR + docling-parse)
# pip install -e ".[standard,dev]"

# 3. Run test suite and checks
pytest
ruff check src tests
mypy src
```

See [examples/basic_audit.py](examples/basic_audit.py) for programmatic usage of `AuditEngine`.

## Licensing and Attribution

- Genflow DocAudit is licensed under the **MIT License** ([LICENSE](LICENSE)).
- Upstream Docling notices and third-party dependency attributions are preserved in [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES).
