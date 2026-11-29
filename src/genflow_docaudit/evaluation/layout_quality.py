"""Heading hierarchy & structural layout quality evaluation (Mode 1 & Mode 2)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from docling_core.types.doc.labels import DocItemLabel

from genflow_docaudit.evaluation.ground_truth import GroundTruthHeadingNode
from genflow_docaudit.evaluation.models import (
    EvaluationAvailability,
    EvaluationMethod,
    EvaluationReasonCode,
    MetricResult,
)

# Strip leading decimal (1 / 1.2 / 1.2.3.), Roman (IV.), or single-letter (A.) numbering.
_LEADING_NUMBER_RE = re.compile(
    r"^(?:"
    r"\d+(?:\.\d+)*\.?\s+"
    r"|[IVXLCDM]+\.\s+"
    r"|[A-Z]\.\s+"
    r")"
)
_HEADING_FUZZY_MAX_DISTANCE = 2


@dataclass(frozen=True)
class NormalizedHeading:
    """Flattened heading entry with inferred parent context."""

    text: str
    page: int | None
    level: int
    parent: str | None


def normalize_heading_text(text: str) -> str:
    """Lowercase, normalize whitespace, and strip leading section numbers."""
    cleaned = text.strip()
    cleaned = _LEADING_NUMBER_RE.sub("", cleaned).strip().lower()
    return re.sub(r"\s+", " ", cleaned)


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i]
        for j, cb in enumerate(b, start=1):
            curr.append(min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = curr
    return prev[-1]


def headings_fuzzy_match(a: str, b: str, *, threshold: int = _HEADING_FUZZY_MAX_DISTANCE) -> bool:
    """Return True when normalized heading texts are within edit distance ``threshold``."""
    na = normalize_heading_text(a)
    nb = normalize_heading_text(b)
    if na == nb:
        return True
    return _levenshtein(na, nb) <= threshold


def flatten_ground_truth_headings(
    nodes: list[GroundTruthHeadingNode],
    *,
    level: int = 1,
    parent: str | None = None,
) -> list[NormalizedHeading]:
    """Flatten nested ground-truth heading tree preserving parent-child links."""
    out: list[NormalizedHeading] = []
    for node in nodes:
        out.append(
            NormalizedHeading(
                text=node.text,
                page=node.page,
                level=level,
                parent=parent,
            )
        )
        if node.children:
            out.extend(
                flatten_ground_truth_headings(
                    node.children,
                    level=level + 1,
                    parent=node.text,
                )
            )
    return out


def extract_docling_headings(doc: Any) -> tuple[list[NormalizedHeading], int]:
    """Extract section headings and count distinct Title items from DoclingDocument."""
    headings: list[NormalizedHeading] = []
    level_stack: list[str] = []
    title_count = 0

    for item, _ in doc.iterate_items():
        label_val = getattr(item, "label", None)
        label_str = label_val.value if isinstance(label_val, DocItemLabel) else str(label_val)

        if label_str == DocItemLabel.TITLE.value:
            txt = (getattr(item, "text", None) or "").strip()
            if txt:
                title_count += 1
            continue

        if label_str != DocItemLabel.SECTION_HEADER.value:
            continue

        text = (getattr(item, "text", None) or "").strip()
        if not text:
            continue

        raw_level = getattr(item, "level", 1)
        depth = max(1, int(raw_level) if raw_level is not None else 1)
        prov = getattr(item, "prov", None) or []
        page_no = getattr(prov[0], "page_no", None) if prov else None

        level_stack = level_stack[: depth - 1]
        parent = level_stack[-1] if level_stack else None
        level_stack.append(text)

        headings.append(NormalizedHeading(text=text, page=page_no, level=depth, parent=parent))

    return headings, title_count


def _best_heading_match_index(
    query: str,
    candidates: list[NormalizedHeading],
    *,
    used: set[int] | None = None,
) -> int | None:
    nq = normalize_heading_text(query)
    best_dist = _HEADING_FUZZY_MAX_DISTANCE + 1
    best_idx: int | None = None
    for idx, cand in enumerate(candidates):
        if used is not None and idx in used:
            continue
        nc = normalize_heading_text(cand.text)
        dist = _levenshtein(nq, nc)
        if dist < best_dist:
            best_dist = dist
            best_idx = idx
    return best_idx if best_dist <= _HEADING_FUZZY_MAX_DISTANCE else None


def compute_heading_hierarchy_metrics(
    gold: list[NormalizedHeading],
    pred: list[NormalizedHeading],
) -> tuple[float, float, float | None]:
    """Compute heading precision, recall, and parent-chain accuracy cleanly."""
    if not gold and not pred:
        return 1.0, 1.0, None
    if not gold:
        return 0.0, 1.0, None
    if not pred:
        return 0.0, 0.0, 0.0 if any(g.parent is not None for g in gold) else None

    # 1-to-1 greedy matching by edit distance preserves precision under repeated titles
    used_pred: set[int] = set()
    gold_to_pred_idx: dict[int, int] = {}
    for gi, gh in enumerate(gold):
        match_idx = _best_heading_match_index(gh.text, pred, used=used_pred)
        if match_idx is not None:
            used_pred.add(match_idx)
            gold_to_pred_idx[gi] = match_idx

    recall = len(gold_to_pred_idx) / len(gold)

    used_gold_for_prec: set[int] = set()
    matched_pred = 0
    for ph in pred:
        match_gi = _best_heading_match_index(ph.text, gold, used=used_gold_for_prec)
        if match_gi is not None:
            used_gold_for_prec.add(match_gi)
            matched_pred += 1
    precision = matched_pred / len(pred)

    parent_edges = [(gi, gh) for gi, gh in enumerate(gold) if gh.parent is not None]
    if not parent_edges:
        parent_accuracy: float | None = None
    else:
        correct_edges = 0
        for gi, gh in parent_edges:
            pi = gold_to_pred_idx.get(gi)
            if pi is None:
                continue
            pred_parent = pred[pi].parent
            if (
                pred_parent is not None
                and gh.parent is not None
                and headings_fuzzy_match(pred_parent, gh.parent)
            ):
                correct_edges += 1
        parent_accuracy = round(correct_edges / len(parent_edges), 4)

    return round(precision, 4), round(recall, 4), parent_accuracy


def count_heading_level_skips(headings: list[NormalizedHeading]) -> int:
    """Count hierarchy depth discontinuities (e.g., jumping H1 -> H3 without H2)."""
    if not headings:
        return 0
    skips = 0
    if headings[0].level > 1:
        skips += 1
    prev_level = headings[0].level
    for h in headings[1:]:
        if h.level > prev_level + 1:
            skips += 1
        prev_level = h.level
    return skips


def detect_pdf_is_tagged(
    source_file_path: Path | None,
    input_format: str | None,
) -> bool | None:
    """Check whether a local PDF declares a logical ``StructTreeRoot`` via pypdfium2."""
    if input_format != "pdf" or source_file_path is None or not source_file_path.is_file():
        return None
    try:
        import pypdfium2 as pdfium  # type: ignore[import-untyped]
        import pypdfium2.raw as pdfium_c  # type: ignore[import-untyped]

        if not hasattr(pdfium_c, "FPDFCatalog_IsTagged"):
            return None
        pdf_doc = pdfium.PdfDocument(str(source_file_path))
        try:
            return bool(pdfium_c.FPDFCatalog_IsTagged(pdf_doc.raw))
        finally:
            pdf_doc.close()
    except Exception:
        return None


def evaluate_layout_quality(
    *,
    doc: Any | None,
    usable: bool,
    page_count: int | None,
    input_format: str | None,
    source_file_path: Path | None,
    reference_headings: list[GroundTruthHeadingNode] | None,
) -> list[MetricResult]:
    """Evaluate Mode 1 heading hierarchy accuracy and Mode 2 layout diagnostics."""
    results: list[MetricResult] = []

    if not usable or doc is None:
        for name, unit in (
            ("layout_quality.heading_precision", "score"),
            ("layout_quality.heading_recall", "score"),
            ("layout_quality.heading_parent_chain_accuracy", "score"),
            ("layout_quality.heading_count", "count"),
            ("layout_quality.heading_level_skip_count", "count"),
            ("layout_quality.zero_headings_multi_page", "bool"),
            ("layout_quality.pdf_is_tagged", "bool"),
        ):
            results.append(
                MetricResult(
                    metric_name=name,
                    dimension="layout_quality",
                    value=None,
                    unit=unit,
                    availability=EvaluationAvailability.UNAVAILABLE,
                    evaluation_method=EvaluationMethod.NOT_EVALUATED,
                    evidence_source="conversion_result",
                    limitations="Document conversion did not yield a usable DoclingDocument.",
                    reason_codes=[EvaluationReasonCode.CONVERSION_UNUSABLE.value],
                )
            )
        return results

    pred_headings, title_count = extract_docling_headings(doc)

    # --- Mode 1: Reference-based heading hierarchy metrics ---
    if reference_headings is None:
        for name in (
            "layout_quality.heading_precision",
            "layout_quality.heading_recall",
            "layout_quality.heading_parent_chain_accuracy",
        ):
            results.append(
                MetricResult(
                    metric_name=name,
                    dimension="layout_quality",
                    value=None,
                    unit="score",
                    availability=EvaluationAvailability.NOT_ASSESSED,
                    evaluation_method=EvaluationMethod.NOT_EVALUATED,
                    evidence_source="no_reference_headings",
                    limitations="Heading hierarchy annotations not provided in manifest.",
                    reason_codes=[EvaluationReasonCode.NO_GROUND_TRUTH.value],
                )
            )
    else:
        gold_headings = flatten_ground_truth_headings(reference_headings)
        h_prec, h_rec, h_parent = compute_heading_hierarchy_metrics(gold_headings, pred_headings)
        results.append(
            MetricResult(
                metric_name="layout_quality.heading_precision",
                dimension="layout_quality",
                value=h_prec,
                unit="score",
                availability=EvaluationAvailability.ASSESSED,
                evaluation_method=EvaluationMethod.REFERENCE_MEASURED,
                evidence_source="user_ground_truth_manifest:headings",
                limitations=(
                    "Uses section-number-stripped fuzzy Levenshtein matching (<=2 edits); "
                    "excludes TitleItem unless explicitly annotated as section_header."
                ),
                reason_codes=(
                    [EvaluationReasonCode.HEADING_PRECISION_LOW.value] if h_prec < 0.7 else []
                ),
            )
        )
        results.append(
            MetricResult(
                metric_name="layout_quality.heading_recall",
                dimension="layout_quality",
                value=h_rec,
                unit="score",
                availability=EvaluationAvailability.ASSESSED,
                evaluation_method=EvaluationMethod.REFERENCE_MEASURED,
                evidence_source="user_ground_truth_manifest:headings",
                limitations=(
                    "Uses section-number-stripped fuzzy Levenshtein matching (<=2 edits) "
                    "over section_header items."
                ),
                reason_codes=(
                    [EvaluationReasonCode.HEADING_RECALL_LOW.value] if h_rec < 0.7 else []
                ),
            )
        )
        if h_parent is None:
            results.append(
                MetricResult(
                    metric_name="layout_quality.heading_parent_chain_accuracy",
                    dimension="layout_quality",
                    value=None,
                    unit="score",
                    availability=EvaluationAvailability.NOT_ASSESSED,
                    evaluation_method=EvaluationMethod.NOT_EVALUATED,
                    evidence_source="user_ground_truth_manifest:headings",
                    limitations=(
                        "Reference headings contain no nested parent-child edges to score."
                    ),
                    reason_codes=[EvaluationReasonCode.PARTIAL_GROUND_TRUTH.value],
                )
            )
        else:
            results.append(
                MetricResult(
                    metric_name="layout_quality.heading_parent_chain_accuracy",
                    dimension="layout_quality",
                    value=h_parent,
                    unit="score",
                    availability=EvaluationAvailability.ASSESSED,
                    evaluation_method=EvaluationMethod.REFERENCE_MEASURED,
                    evidence_source="user_ground_truth_manifest:headings",
                    limitations=(
                        "Evaluates gold parent->child edges via Docling section_header level "
                        "stack inference."
                    ),
                    reason_codes=(
                        [EvaluationReasonCode.HEADING_PARENT_CHAIN_MISMATCH.value]
                        if h_parent < 0.7
                        else []
                    ),
                )
            )

    # --- Mode 2: Reference-free layout & hierarchy diagnostics ---
    heading_count = len(pred_headings)
    skip_count = count_heading_level_skips(pred_headings)
    zero_headings_multi = bool(
        page_count is not None and page_count >= 5 and heading_count == 0 and title_count == 0
    )

    results.append(
        MetricResult(
            metric_name="layout_quality.heading_count",
            dimension="layout_quality",
            value=heading_count,
            unit="count",
            availability=EvaluationAvailability.ASSESSED,
            evaluation_method=EvaluationMethod.HEURISTIC_DIAGNOSTIC,
            evidence_source="docling_document.section_header",
            limitations=(f"Counts section_header items only (TitleItem count={title_count})."),
            reason_codes=[],
        )
    )
    results.append(
        MetricResult(
            metric_name="layout_quality.heading_level_skip_count",
            dimension="layout_quality",
            value=skip_count,
            unit="count",
            availability=EvaluationAvailability.ASSESSED,
            evaluation_method=EvaluationMethod.HEURISTIC_DIAGNOSTIC,
            evidence_source="docling_document.section_header.level",
            limitations=(
                "Heuristic check for discontinuous heading levels (e.g. level 1 to level 3); "
                "stylistic typography shifts can trigger false positives."
            ),
            reason_codes=(
                [EvaluationReasonCode.HEADING_LEVEL_SKIP.value] if skip_count > 0 else []
            ),
        )
    )
    results.append(
        MetricResult(
            metric_name="layout_quality.zero_headings_multi_page",
            dimension="layout_quality",
            value=zero_headings_multi,
            unit="bool",
            availability=EvaluationAvailability.ASSESSED,
            evaluation_method=EvaluationMethod.HEURISTIC_DIAGNOSTIC,
            evidence_source="docling_document.section_header",
            limitations=(
                "Heuristic flag for paginated documents >=5 pages with zero detected titles or "
                "section headers; prose-only filings without headings may trigger cleanly."
            ),
            reason_codes=(
                [EvaluationReasonCode.ZERO_HEADINGS_MULTI_PAGE.value] if zero_headings_multi else []
            ),
        )
    )

    tagged = detect_pdf_is_tagged(source_file_path, input_format)
    if tagged is None:
        results.append(
            MetricResult(
                metric_name="layout_quality.pdf_is_tagged",
                dimension="layout_quality",
                value=None,
                unit="bool",
                availability=EvaluationAvailability.UNAVAILABLE,
                evaluation_method=EvaluationMethod.NOT_EVALUATED,
                evidence_source="pdf_catalog_metadata",
                limitations=(
                    "Applies only to readable local PDF inputs via pypdfium2 FPDFCatalog_IsTagged."
                ),
                reason_codes=[EvaluationReasonCode.PDF_TAG_CHECK_UNAVAILABLE.value],
            )
        )
    else:
        results.append(
            MetricResult(
                metric_name="layout_quality.pdf_is_tagged",
                dimension="layout_quality",
                value=tagged,
                unit="bool",
                availability=EvaluationAvailability.ASSESSED,
                evaluation_method=EvaluationMethod.HEURISTIC_DIAGNOSTIC,
                evidence_source="pdf_catalog_metadata",
                limitations=(
                    "Untagged PDFs lack declared PDF structure trees and rely solely on layout "
                    "geometry inference."
                ),
                reason_codes=(
                    [EvaluationReasonCode.UNTAGGED_PDF_STRUCTURE.value] if not tagged else []
                ),
            )
        )

    return results
