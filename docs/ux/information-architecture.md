# Information Architecture

**Product:** Genflow DocAudit — powered by Docling  
**Data Source:** `BatchAuditReport` (`schema_version = "1.0.0"`)

---

## 1. Cross-Interface Hierarchy Principles

All three interfaces (CLI, Static HTML Report, Local Dashboard) organize information along the same **three-tier progressive disclosure funnel**:

```text
Tier 1: Batch Overview & Trust Context
  ├── Product identity ("Genflow DocAudit — powered by Docling") + Run ID / Timestamp
  ├── Privacy & Execution Badge (Local-only, Offline mode, Body text excluded)
  ├── Overall Batch Outcome & 4-State Distribution (FAIL / REVIEW / NOT_ASSESSED / PASS)
  └── Pre-Conversion Rejections Count & Summary

Tier 2: Actionable Triage Queues
  ├── Priority Review Queue (FAIL + REVIEW documents, sorted by severity)
  ├── Rejected Inputs Table (files blocked before conversion by discovery rules)
  └── Full Document Inventory (all processed documents, filterable/searchable)

Tier 3: Per-Document Diagnostic Evidence (Progressive Disclosure)
  ├── Primary Diagnostics: QualityState + ReasonCode(s) + human explanations
  ├── Structural Metrics: format, page_count (with semantics), chars, texts, tables, pictures
  ├── Confidence Summary: available/unavailable, mean_grade, low_grade, component scores
  └── Advanced Technical Details (collapsed by default): sanitized errors, captured warnings,
      stage timings, SHA-256 hash, Docling distribution/version
```

---

## 2. Required Batch & Document Signals

Every audit experience must communicate the following core facts without burying critical alerts:

| Concept | Exact `BatchAuditReport` Source | Presentation Tier | UX Rule |
| :--- | :--- | :--- | :--- |
| **Overall batch status** | Derived from `summary.fail_count`, `summary.review_count`, `summary.rejected_count` | Tier 1 | Headline banner summarizing whether action is required (`FAIL` > `REVIEW` > `NOT_ASSESSED` only > `PASS`). |
| **Total files processed** | `summary.input_count`, `summary.discovered_count`, `summary.processed_count`, `summary.rejected_count` | Tier 1 | Show both `input_count` (discovered + rejected) and `processed_count` so rejected files are never silent. |
| **4-state counts** | `summary.fail_count`, `review_count`, `not_assessed_count`, `pass_count` | Tier 1 | Always display in precedence order: `FAIL`, `REVIEW`, `NOT_ASSESSED`, `PASS`. |
| **Conversion failures** | `diagnostics.conversion_status == "failure"` / `"skipped"` + `ReasonCode` | Tier 2 & 3 | Paired with sanitized `SanitizedError` category and message. |
| **Empty & near-empty documents** | `ReasonCode.EMPTY_OUTPUT`, `NEAR_EMPTY_OUTPUT` | Tier 2 & 3 | Clearly distinguished from `FAIL`; flagged as `REVIEW` with `text_character_count` and `table_count`. |
| **Partial conversions** | `diagnostics.conversion_status == "partial_success"` + `ReasonCode.PARTIAL_CONVERSION` | Tier 2 & 3 | Surface page-level error count / timeout category where recorded. |
| **Confidence availability** | `metrics.confidence.available`, `pages_assessed`, `mean_grade`, `low_grade` | Tier 1, 2 & 3 | Distinguish "Confidence unavailable" (`NOT_ASSESSED`) from "Low confidence" (`REVIEW`). Never render `None` as `0`. |
| **Review reasons** | `policy.reasons[]` (`code`, `message`, `severity`) | Tier 2 & 3 | Displayed directly alongside every non-`PASS` status. |
| **Processing metadata** | `environment` (`docling_version`, `docling_distribution`, `pdf_pipeline`, `pdf_backend`, `offline_mode`) + `started_at`/`completed_at` | Tier 1 & 3 | Concise summary in header/footer; full environment table in metadata section. |
| **Privacy & local processing** | `environment.offline_mode`, `extracted_text is None`, sanitized `source_path` | Tier 1 & Footer | Explicit assurance that processing ran locally and body text is excluded by default. |

---

## 3. Status and Policy Semantics

All three interfaces must present identical policy semantics computed exclusively by `genflow_docaudit.policy.evaluate_policy` (`FAIL > REVIEW > NOT_ASSESSED > PASS`):

| State | Severity Order | Icon + Text Label | Semantic Meaning | UI Must Never Do |
| :--- | :--- | :--- | :--- | :--- |
| **`FAIL`** | 1 (Highest) | Octagon-X `FAIL` | Conversion failed, was skipped, or did not complete. Usable output is unavailable. | Never collapse into `REVIEW` or omit from summary. |
| **`REVIEW`** | 2 | Triangle-Alert `REVIEW` | Conversion finished, but a configured condition needs human attention (e.g., partial conversion, errors, empty/near-empty output, poor confidence, captured warnings, structural anomaly). | Never bury `EMPTY_OUTPUT` inside `PASS`. |
| **`NOT_ASSESSED`** | 3 | Dashed-Circle `NOT ASSESSED` | Conversion succeeded with nonempty output, **but available diagnostics do not support a reliable quality assessment** (e.g., DOCX, CSV, HTML, MD, or `NativePdfPipeline` where confidence is unavailable/unspecified). | **Never style `NOT_ASSESSED` like `PASS`** (no green checkmark, no "healthy/verified" phrasing). |
| **`PASS`** | 4 | Check-Circle `PASS` | Conversion succeeded with nonempty output, zero errors/warnings, and assessed confidence satisfied configured thresholds. **Means only that no configured heuristic triggered — NOT a guarantee of source fidelity, completeness, or factual correctness.** | Never claim "100% accurate" or "guaranteed complete". |

---

## 4. Progressive Disclosure Rules

1. **Default View (Scannable)**: Shows `source_path`, `input_format`, `quality_state`, primary `ReasonCode` summary, `page_count` (or `N/A — Unpaginated`), `text_character_count`, `table_count`, and `confidence.mean_grade` (or `Unavailable`).
2. **Secondary Expansion (Per-Document Details)**: Reveals `source_sha256`, `source_size_bytes`, `conversion_status`, full list of `policy.reasons`, `errors[]`, `warnings[]`, `warning_attribution_note`, component confidence scores (`parse_score`, `layout_score`, `ocr_score`, and explicit `table_score: Not implemented in Docling`), and `timings` breakdown.
3. **CLI Alignment**: Default terminal summary shows Tier 1 + capped Tier 2; `--verbose` exposes Tier 3 diagnostics; `--json` writes the full `BatchAuditReport` payload cleanly.
