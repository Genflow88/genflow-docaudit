# Genflow DocAudit

**Genflow DocAudit — powered by Docling**

A local-first Python CLI, static HTML reporter, and document quality audit engine developed by **Genflow Consulting** for RAG, LLM, and AI document ingestion workflows.

> **Independent Product Notice:** Genflow DocAudit is an independent product built by Genflow Consulting. It wraps upstream [Docling](https://github.com/docling-project/docling) (`>=2.154.0,<3.0.0`) as a runtime dependency and is **not** a fork of Docling, nor is it authored or endorsed by the Docling contributors.

---

## Overview

Genflow DocAudit transforms local document ingestion batches into:

1. **`audit.json`** — Versioned (`schema_version: "1.1.0"`, backward-compatible with `"1.0.0"`), strict RFC 8259 JSON bundle (`allow_nan=False`) containing diagnostics, structural metrics, confidence summaries, effective configuration snapshot (`config_snapshot`), and per-document monotonic duration (`duration_seconds`).
2. **`report.html`** — Self-contained, offline, printable, WCAG 2.2 AA-aligned static HTML audit report with zero external CDN or script dependencies.
3. **`review-queue.csv`** — Deterministic, formula-injection-protected UTF-8 CSV triage queue listing `FAIL`, `REVIEW`, and `NOT_ASSESSED` documents (`PASS` excluded).
4. **Local Web Dashboard** (`genflow-docaudit dashboard`) — Interactive, strictly loopback-only (`127.0.0.1`) read-only review UI served by Python stdlib HTTP + vanilla ES modules without rerunning conversion or modifying policy results.
5. **`evaluation.json`** *(Stage 7 MVP, optional `--eval`)* — Versioned (`schema_version: "1.0.0"`), strict RFC 8259 JSON Document Fidelity & RAG-readiness artifact linked to `audit.json` via `audit_run_id` and `source_sha256`, strictly separating measured ground-truth fidelity (`reference_measured`) from structural heuristics (`heuristic_diagnostic`) and `not_assessed` states.

---

## Supported Python Versions & Dependencies

* **Python**: `>=3.10,<4.0` (tested on Python `3.12.16`).
* **Base installation** (`pip install -e .`): Installs `docling-slim[convert-core,format-pdf-pypdfium2,format-office,format-web]>=2.154.0,<3.0.0`, `pydantic`, and `pydantic-settings`. Supports DOCX, XLSX, PPTX, HTML, Markdown, CSV, and model-free `NativePdfPipeline` (`pypdfium2`) without pulling multi-GB ML wheels.
* **Optional extras**:
  * `.[standard]` — Full upstream `docling` meta-package (`StandardPdfPipeline`, RapidOCR, `docling-parse`).
  * `.[pdf-ml]` — `docling-slim[models-local,feat-ocr-rapidocr]` using `pypdfium2`.
  * `.[all-formats]` — Additional declarative formats (ODT/ODS/ODP, LaTeX, email, iWork).
  * `.[dev]` — `pytest`, `pytest-cov`, `ruff`, `mypy`.

No ML model weights are bundled. For air-gapped environments, pre-download models using `docling-tools models download` and pass `--artifacts-path`.

---

## Installation & Quick Start

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Run a local audit (writes audit.json, report.html, review-queue.csv into ./audit-output)
genflow-docaudit audit ./documents --pdf-pipeline native --pdf-backend pypdfium2

# Or invoke via Python module
python -m genflow_docaudit --version
```

---

## CLI Usage Examples

### `audit` — Discover, Convert & Generate Artifacts

```bash
# Audit a folder using default StandardPdfPipeline (requires [standard] or [pdf-ml])
genflow-docaudit audit ./corpus --output-dir ./audit-output

# Audit using model-free NativePdfPipeline + pypdfium2 and fail CI on REVIEW too
genflow-docaudit audit ./corpus \
  --pdf-pipeline native \
  --pdf-backend pypdfium2 \
  --fail-on-review \
  --output-dir ./audit-output \
  --overwrite

# CI machine-readable JSON on stdout (progress/logs stay on stderr)
genflow-docaudit audit ./corpus --pdf-pipeline native --stdout-json --quiet > audit.json

# Run Document Fidelity & RAG-readiness evaluation (writes sibling evaluation.json)
genflow-docaudit audit ./corpus --pdf-pipeline native --eval --output-dir ./audit-output --overwrite

# Run reference-based evaluation against a local SHA-256-bound manifest
genflow-docaudit audit ./corpus \
  --pdf-pipeline native \
  --ground-truth-manifest ./ground-truth.manifest.json \
  --output-dir ./audit-output \
  --overwrite
```

### `report` — Re-render HTML / CSV Without Reconverting

```bash
# Generate report.html and review-queue.csv from an existing v1.0.0 or v1.1.0 audit.json
genflow-docaudit report ./audit-output/audit.json --output-dir ./shared-reports --overwrite
```

### `dashboard` — Interactive Loopback Review UI

```bash
# Start the local read-only dashboard for an existing v1.0.0 or v1.1.0 audit.json
genflow-docaudit dashboard ./audit-output/audit.json

# Customize loopback host/port and attempt opening default browser
genflow-docaudit dashboard ./audit-output/audit.json --host 127.0.0.1 --port 8765 --open
```

* **Startup & Shutdown**: Prints the bound loopback URL (`http://127.0.0.1:8765/` by default) on `stdout`. Stop cleanly at any time with `Ctrl+C` (`KeyboardInterrupt`, exit code `0`).
* **Local Security Boundary**: Only `127.0.0.1`, `::1`, and `localhost` (normalized to `127.0.0.1`) are accepted; non-loopback bind hosts (`0.0.0.0`, `::`, LAN IPs) are rejected with exit code `2`. Only `GET` and `HEAD` requests are permitted (`405` on mutations), strict `Content-Security-Policy` (`default-src 'self'`, `script-src 'self'`) and `Cache-Control: no-store` on `/api/*` are enforced, `extracted_text` is stripped on `/api/report`, and sibling `report.html` / `review-queue.csv` artifacts must reside directly inside the `audit.json` directory without escaping via symlinks.
* **Browser Requirements**: Any modern evergreen browser supporting standard ES2020 modules, `fetch()`, `Intl`, and CSS logical properties. No external CDN fonts, scripts, build tools, or database are used.

### Overwrite Policy
Existing output files are **never** silently overwritten:
* Interactive TTY sessions prompt before overwriting unless `--overwrite` is supplied.
* Non-interactive / CI runs refuse to overwrite and exit with code `2` unless `--overwrite` is supplied.
* When `--stdout-json` is passed without `--output-dir` or `--output-format`, JSON is written only to `stdout` without creating files on disk.

---

## Output Artifacts

Default directory (`./audit-output`):

* **`audit.json`**: Strict RFC 8259 JSON `BatchAuditReport` (`schema_version = "1.1.0"`).
* **`report.html`**: Self-contained offline HTML report (inline CSS using `--gf-*` tokens, native `<details>` diagnostics, responsive mobile/print layout, strict HTML escaping).
* **`review-queue.csv`**: UTF-8 RFC 4180 CSV (`FAIL`, `REVIEW`, `NOT_ASSESSED` sorted by severity then `safe_relative_path`; `PASS` excluded). Untrusted strings starting with `=`, `+`, `-`, `@`, `\t`, or `\r` (including after leading spaces) are prefixed with `'` to prevent spreadsheet formula injection without altering `audit.json`.

---

## Exit Code Semantics

| Code | Meaning |
|---|---|
| **`0`** | Audit or report completed without a quality-gate failure |
| **`1`** | Quality gate triggered (`FAIL` always; `REVIEW` when `--fail-on-review` is supplied; `NOT_ASSESSED` alone does not trigger `1`) |
| **`2`** | Invalid command, configuration, schema version, missing input path, or refused overwrite |
| **`3`** | Unexpected operational or internal error |

Reports are always written before returning exit code `1`.

---

## Quality-State Semantics (`FAIL > REVIEW > NOT_ASSESSED > PASS`)

* **`FAIL`**: Conversion status is `failure`, `skipped`, `pending`, or `started`, or an unhandled runtime error occurred.
* **`REVIEW`**: `partial_success`, recorded errors, empty/near-empty output, low confidence grades (when available), captured warnings, or structural anomalies.
* **`NOT_ASSESSED`**: Conversion succeeded with nonempty output, **but confidence scoring is unavailable or unspecified**. Never treated as `PASS`.
* **`PASS`**: Conversion succeeded with nonempty output, zero errors/warnings, and assessed confidence satisfied configured thresholds. Indicates no configured heuristic triggered — **not** a guarantee of source fidelity or accuracy.

---

## Local-First Privacy & Security

* **Local-only**: Remote URLs and URI schemes (`http://`, `https://`, `s3://`, etc.) are rejected during discovery; Docling remote services, external plugins, and remote resource fetching are disabled.
* **Safe inputs**: Rejects generic ZIP/archive files, enforces pre-conversion `max_file_size_bytes`, and blocks symlinks escaping permitted input roots.
* **No text or host-path leakage by default**: Extracted body text (`extracted_text`) is `None` by default and omitted from HTML/CSV; absolute host directory prefixes are stripped from `source_path` and sanitized in errors/warnings.

---

## Known Limitations

* **Live `StandardPdfPipeline` confidence**: Not executed in the lightweight test environment (requires `genflow-docaudit[standard]` / `[pdf-ml]` and downloaded HuggingFace weights); tested via realistic `ConversionResult` / `ConfidenceReport` fixtures.
* **Confidence coverage**: Docling `2.154.0` computes confidence only in `StandardPdfPipeline`, and `table_score` is unimplemented (`NaN` normalized to `None`).
* **`docling-parse` on macOS `x86_64`**: `docling-parse==7.28.0` lacks prebuilt macOS `x86_64` wheels; use `--pdf-backend pypdfium2` on platforms without `docling-parse` wheels.
* **Interactive dashboard scope**: The Stage 5 dashboard reads one validated `audit.json` file per invocation as a strictly read-only loopback session without persisting reviewer edits or running document conversions in the web process.

---

## Licensing and Attribution

* Genflow DocAudit is licensed under the **MIT License** ([LICENSE](LICENSE)).
* Upstream Docling (`https://github.com/docling-project/docling`, MIT License) and third-party notices are preserved in [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES).
