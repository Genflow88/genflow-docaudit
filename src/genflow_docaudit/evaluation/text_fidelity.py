"""Pure-stdlib symmetric text normalization, reference NID/token fidelity, and text hygiene."""

from __future__ import annotations

import difflib
import html
import re
import unicodedata
from collections import Counter
from typing import Any

from genflow_docaudit.evaluation.models import (
    EvaluationAvailability,
    EvaluationMethod,
    EvaluationReasonCode,
    MetricResult,
)

# Private-Use-Area ranges (BMP U+E000-U+F8FF) + Replacement character U+FFFD
_PUA_RE = re.compile(r"[\ue000-\uf8ff\ufffd]")
_HTML_TAG_RE = re.compile(r"</?[a-zA-Z][^>]*>|<!--[\s\S]*?-->")
_LEADING_MARKUP_RE = re.compile(r"^\s*[#>*\-•‣▪·✓✔☑●○◦▸▹►▻▶▷➤]+\s*")
_EMPHASIS_RE = re.compile(r"[*_`]+")
_PIPE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
_SEPARATOR_ROW_RE = re.compile(r"^\s*\|?[\s:|-]+\|?\s*$")
_WORD_TOKEN_RE = re.compile(r"\w+", re.UNICODE)

# Bound exact O(N*M) bit-parallel character LCS to keep worst-case CPU strictly bounded.
_MAX_EXACT_BIT_LCS_CHARS = 50_000


def _pipe_cells(row: str) -> list[str]:
    parts = row.split("|")
    if parts and parts[0].strip() == "":
        parts = parts[1:]
    if parts and parts[-1].strip() == "":
        parts = parts[:-1]
    return [c.strip() for c in parts]


def reduce_pipe_tables_to_html(md_text: str) -> str:
    """Convert GFM pipe table blocks to inline HTML tables before symmetric tag stripping."""
    out: list[str] = []
    rows: list[str] = []

    def _flush() -> None:
        cells_rows = [_pipe_cells(r) for r in rows if not _SEPARATOR_ROW_RE.match(r)]
        if cells_rows:
            body = "".join(
                "<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>"
                for cells in cells_rows
            )
            out.append(f"<table>{body}</table>")
        rows.clear()

    for line in md_text.splitlines():
        if _PIPE_ROW_RE.match(line) or (rows and _SEPARATOR_ROW_RE.match(line)):
            rows.append(line)
        else:
            if rows:
                _flush()
            out.append(line)
    if rows:
        _flush()
    return "\n".join(out)


def normalize_for_fidelity(text: str) -> str:
    """Normalize text symmetrically for reference-based fidelity comparison.

    Steps: NFKC -> reduce GFM pipe tables -> strip Private-Use-Area & U+FFFD
    artifacts -> strip HTML tags cleanly before entity unescaping -> strip
    leading markdown markers & inline emphasis -> collapse whitespace while
    preserving character case.
    """
    t = unicodedata.normalize("NFKC", text)
    t = reduce_pipe_tables_to_html(t)
    t = _PUA_RE.sub(" ", t)
    t = _HTML_TAG_RE.sub(" ", t)
    t = html.unescape(t)
    cleaned_lines: list[str] = []
    for line in t.splitlines():
        line = _LEADING_MARKUP_RE.sub("", line)
        line = _EMPHASIS_RE.sub("", line)
        cleaned_lines.append(line)
    t = " ".join(cleaned_lines)
    return re.sub(r"\s+", " ", t).strip()


def _bit_parallel_lcs_length(a: str, b: str) -> int:
    """Exact Allison-Dix bit-parallel LCS length in pure Python without extra deps."""
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return 0
    m = len(b)
    mask = (1 << m) - 1
    peq: dict[str, int] = {}
    for idx, ch in enumerate(b):
        peq[ch] = peq.get(ch, 0) | (1 << idx)
    state = 0
    for ch in a:
        eq = peq.get(ch, 0)
        x = state | eq
        state = x & (~(x - ((state << 1) | 1)) & mask)
    return state.bit_count()


def compute_normalized_indel_similarity(
    reference_text: str,
    predicted_text: str,
) -> tuple[float, bool]:
    """Compute Normalized Indel Similarity (NID) in ``[0.0, 1.0]``.

    Returns ``(score, used_sequence_matcher_approximation)``.
    """
    norm_ref = normalize_for_fidelity(reference_text)
    norm_pred = normalize_for_fidelity(predicted_text)
    if not norm_ref and not norm_pred:
        return 1.0, False
    total = len(norm_ref) + len(norm_pred)
    if not norm_ref or not norm_pred:
        return 0.0, False

    if max(len(norm_ref), len(norm_pred)) <= _MAX_EXACT_BIT_LCS_CHARS:
        lcs = _bit_parallel_lcs_length(norm_ref, norm_pred)
        return round((2.0 * lcs) / total, 4), False

    approx_ratio = difflib.SequenceMatcher(None, norm_ref, norm_pred, autojunk=False).ratio()
    return round(approx_ratio, 4), True


def compute_token_overlap_metrics(
    reference_text: str,
    predicted_text: str,
) -> tuple[float, float, float]:
    """Compute bag-of-words token precision, recall, and F1 over normalized text."""
    norm_ref = normalize_for_fidelity(reference_text)
    norm_pred = normalize_for_fidelity(predicted_text)

    ref_counts = Counter(_WORD_TOKEN_RE.findall(norm_ref))
    pred_counts = Counter(_WORD_TOKEN_RE.findall(norm_pred))

    total_ref = sum(ref_counts.values())
    total_pred = sum(pred_counts.values())

    if total_ref == 0 and total_pred == 0:
        return 1.0, 1.0, 1.0
    if total_ref == 0 or total_pred == 0:
        return 0.0, 0.0, 0.0

    matched = sum(min(ref_counts[tok], pred_counts[tok]) for tok in ref_counts)
    precision = matched / total_pred
    recall = matched / total_ref
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return round(precision, 4), round(recall, 4), round(f1, 4)


def compute_text_hygiene_signals(
    doc: Any,
    raw_exported_text: str,
    *,
    near_empty_block_chars: int = 2,
    duplicate_block_min_chars: int = 40,
) -> tuple[float, float, int]:
    """Compute Mode 2 reference-free text hygiene metrics over DoclingDocument."""
    total_chars = len(raw_exported_text)
    if total_chars > 0:
        artifact_count = len(_PUA_RE.findall(raw_exported_text))
        artifact_ratio = round(artifact_count / total_chars, 6)
    else:
        artifact_ratio = 0.0

    text_items = getattr(doc, "texts", None) or []
    empty_blocks = 0
    seen_blocks: set[str] = set()
    eligible_blocks = 0
    duplicate_blocks = 0

    for item in text_items:
        txt = getattr(item, "text", None)
        if not isinstance(txt, str):
            empty_blocks += 1
            continue
        stripped = txt.strip()
        if len(stripped) <= near_empty_block_chars:
            empty_blocks += 1
            continue
        norm_block = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", stripped))
        if len(norm_block) >= duplicate_block_min_chars:
            eligible_blocks += 1
            if norm_block in seen_blocks:
                duplicate_blocks += 1
            else:
                seen_blocks.add(norm_block)

    dup_ratio = round(duplicate_blocks / eligible_blocks, 4) if eligible_blocks > 0 else 0.0
    return artifact_ratio, dup_ratio, empty_blocks


def evaluate_text_fidelity(
    *,
    doc: Any | None,
    usable: bool,
    predicted_markdown_text: str,
    raw_exported_text: str,
    reference_text: str | None,
    near_empty_block_chars: int = 2,
    duplicate_block_min_chars: int = 40,
) -> list[MetricResult]:
    """Produce Mode 1 reference metrics (or not_assessed) and Mode 2 hygiene signals."""
    results: list[MetricResult] = []

    if not usable or doc is None:
        for name, unit in (
            ("text_fidelity.nid", "score"),
            ("text_fidelity.token_precision", "score"),
            ("text_fidelity.token_recall", "score"),
            ("text_fidelity.token_f1", "score"),
            ("text_fidelity.pua_or_replacement_char_ratio", "ratio"),
            ("text_fidelity.duplicate_block_ratio", "ratio"),
            ("text_fidelity.empty_block_count", "count"),
        ):
            results.append(
                MetricResult(
                    metric_name=name,
                    dimension="text_fidelity",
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

    # --- Mode 1: Reference-based metrics ---
    if reference_text is None:
        for name in (
            "text_fidelity.nid",
            "text_fidelity.token_precision",
            "text_fidelity.token_recall",
            "text_fidelity.token_f1",
        ):
            results.append(
                MetricResult(
                    metric_name=name,
                    dimension="text_fidelity",
                    value=None,
                    unit="score",
                    availability=EvaluationAvailability.NOT_ASSESSED,
                    evaluation_method=EvaluationMethod.NOT_EVALUATED,
                    evidence_source="no_reference_text",
                    limitations=(
                        "Reference text not provided in ground-truth manifest; accuracy "
                        "cannot be measured without reference ground truth."
                    ),
                    reason_codes=[EvaluationReasonCode.NO_GROUND_TRUTH.value],
                )
            )
    else:
        nid_score, used_approx = compute_normalized_indel_similarity(
            reference_text, predicted_markdown_text
        )
        t_prec, t_rec, t_f1 = compute_token_overlap_metrics(reference_text, predicted_markdown_text)
        approx_note = (
            " Approximated via Ratcliff/Obershelp SequenceMatcher due to >50k char length."
            if used_approx
            else ""
        )
        nid_reason = (
            EvaluationReasonCode.REFERENCE_FIDELITY_HIGH.value
            if nid_score >= 0.85
            else EvaluationReasonCode.REFERENCE_TEXT_DIVERGENCE.value
        )
        results.append(
            MetricResult(
                metric_name="text_fidelity.nid",
                dimension="text_fidelity",
                value=nid_score,
                unit="score",
                availability=EvaluationAvailability.ASSESSED,
                evaluation_method=EvaluationMethod.REFERENCE_MEASURED,
                evidence_source="user_ground_truth_manifest:reference_text",
                limitations=(
                    "Measures case-preserving NFKC-normalized reading-order similarity; "
                    f"bound to reference text completeness.{approx_note}"
                ),
                reason_codes=[nid_reason],
            )
        )
        for name, val in (
            ("text_fidelity.token_precision", t_prec),
            ("text_fidelity.token_recall", t_rec),
            ("text_fidelity.token_f1", t_f1),
        ):
            results.append(
                MetricResult(
                    metric_name=name,
                    dimension="text_fidelity",
                    value=val,
                    unit="score",
                    availability=EvaluationAvailability.ASSESSED,
                    evaluation_method=EvaluationMethod.REFERENCE_MEASURED,
                    evidence_source="user_ground_truth_manifest:reference_text",
                    limitations=(
                        "Token-frequency multiset overlap ignores global sequence order; "
                        "read alongside text_fidelity.nid."
                    ),
                    reason_codes=[nid_reason],
                )
            )

    # --- Mode 2: Reference-free text hygiene heuristics ---
    artifact_ratio, dup_ratio, empty_blocks = compute_text_hygiene_signals(
        doc,
        raw_exported_text,
        near_empty_block_chars=near_empty_block_chars,
        duplicate_block_min_chars=duplicate_block_min_chars,
    )
    results.append(
        MetricResult(
            metric_name="text_fidelity.pua_or_replacement_char_ratio",
            dimension="text_fidelity",
            value=artifact_ratio,
            unit="ratio",
            availability=EvaluationAvailability.ASSESSED,
            evaluation_method=EvaluationMethod.HEURISTIC_DIAGNOSTIC,
            evidence_source="docling_document_exported_text",
            limitations=(
                "Heuristic encoding hygiene check for Unicode replacement/PUA glyphs; "
                "zero does not prove faithful source transcription."
            ),
            reason_codes=(
                [EvaluationReasonCode.PUA_OR_REPLACEMENT_CHARS.value]
                if artifact_ratio > 0.005
                else []
            ),
        )
    )
    results.append(
        MetricResult(
            metric_name="text_fidelity.duplicate_block_ratio",
            dimension="text_fidelity",
            value=dup_ratio,
            unit="ratio",
            availability=EvaluationAvailability.ASSESSED,
            evaluation_method=EvaluationMethod.HEURISTIC_DIAGNOSTIC,
            evidence_source="docling_document.texts",
            limitations=(
                "Heuristic check over repeated text blocks (>=40 chars); repeated legal "
                "boilerplate or running page headers can intentionally elevate ratio."
            ),
            reason_codes=(
                [EvaluationReasonCode.DUPLICATE_CONTENT_BLOCKS.value] if dup_ratio > 0.25 else []
            ),
        )
    )
    results.append(
        MetricResult(
            metric_name="text_fidelity.empty_block_count",
            dimension="text_fidelity",
            value=empty_blocks,
            unit="count",
            availability=EvaluationAvailability.ASSESSED,
            evaluation_method=EvaluationMethod.HEURISTIC_DIAGNOSTIC,
            evidence_source="docling_document.texts",
            limitations=(
                "Counts extracted text items at or below near_empty_block_chars; heuristic "
                "indicator only."
            ),
            reason_codes=(
                [EvaluationReasonCode.EMPTY_OR_NEAR_EMPTY_BLOCKS.value] if empty_blocks > 0 else []
            ),
        )
    )

    return results
