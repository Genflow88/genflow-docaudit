"""Native TableItem grid extraction & reference table integrity metrics."""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from typing import Any

from genflow_docaudit.evaluation.ground_truth import GroundTruthTable
from genflow_docaudit.evaluation.models import (
    EvaluationAvailability,
    EvaluationMethod,
    EvaluationReasonCode,
    MetricResult,
)

DETECTION_OVERLAP_THRESHOLD = 0.50
RECORD_MATCH_THRESHOLD = 0.80
TEXT_SIMILARITY_THRESHOLD = 0.90

_CURRENCY_RE = re.compile(r"[$€£¥]")
_PAREN_NEG_RE = re.compile(r"^\((.*)\)$")
_SUFFIX_MULT: dict[str, float] = {
    "billion": 1e9,
    "bn": 1e9,
    "b": 1e9,
    "million": 1e6,
    "m": 1e6,
    "thousand": 1e3,
    "k": 1e3,
}
_SUFFIX_RE = re.compile(
    r"^(-?[\d.,]+)\s*(billion|bn|million|thousand|[bmk])$",
    re.IGNORECASE,
)
_MARKDOWN_EMPHASIS_RE = re.compile(r"[*_`]+")
_HTML_ENTITIES = {
    "&amp;": "&",
    "&lt;": "<",
    "&gt;": ">",
    "&quot;": '"',
    "&#39;": "'",
    "&apos;": "'",
}


@dataclass(frozen=True)
class NormalizedTableRow:
    """Single row of a normalized table carrying explicit header flag."""

    header: bool
    cells: list[str]


@dataclass(frozen=True)
class NormalizedTable:
    """Extracted or gold table normalized without export_to_dataframe()."""

    table_id: str
    page: int | None
    rows: list[NormalizedTableRow]
    flat_values: list[str]
    irregular_grid: bool = False


def _strip_formatting(raw: str) -> str:
    text = raw
    for entity, char in _HTML_ENTITIES.items():
        text = text.replace(entity, char)
    return _MARKDOWN_EMPHASIS_RE.sub("", text)


def normalize_table_value(raw: str) -> tuple[float | None, str]:
    """Normalize currency, percentages, parenthesized negatives, commas, and k/M/B units."""
    stripped = _strip_formatting(raw.strip()) if raw else ""
    text_norm = re.sub(r"\s+", " ", stripped.lower()).strip()
    if not stripped:
        return None, ""

    work = stripped.strip()
    is_neg = False
    paren_match = _PAREN_NEG_RE.match(work)
    if paren_match:
        is_neg = True
        work = paren_match.group(1).strip()

    work = _CURRENCY_RE.sub("", work).strip()
    is_pct = work.endswith("%")
    if is_pct:
        work = work[:-1].strip()

    mult = 1.0
    suffix_match = _SUFFIX_RE.match(work)
    if suffix_match:
        work = suffix_match.group(1)
        mult = _SUFFIX_MULT[suffix_match.group(2).lower()]

    work = work.replace(",", "").strip()
    try:
        numeric = float(work) * mult
    except ValueError:
        return None, text_norm

    if is_pct:
        numeric /= 100.0
    if is_neg:
        numeric = -abs(numeric)
    return numeric, text_norm


def table_values_equal(a_raw: str, b_raw: str) -> bool:
    """Compare two cells using normalized numeric tolerance (1%) or fuzzy text."""
    a_num, a_text = normalize_table_value(a_raw)
    b_num, b_text = normalize_table_value(b_raw)
    if a_num is not None and b_num is not None:
        if a_num == 0.0 and b_num == 0.0:
            return True
        denom = max(abs(a_num), abs(b_num), 1e-9)
        return abs(a_num - b_num) / denom <= 0.01
    if not a_text or not b_text:
        return a_text == b_text
    if a_text == b_text:
        return True
    return difflib.SequenceMatcher(None, a_text, b_text).ratio() >= TEXT_SIMILARITY_THRESHOLD


def _flat_cell_values(rows: list[NormalizedTableRow]) -> list[str]:
    return [cell.strip() for row in rows for cell in row.cells if cell.strip()]


def extract_docling_tables_native(doc: Any) -> list[NormalizedTable]:
    """Extract normalized tables directly from ``TableItem.data.table_cells`` and ``grid``.

    Avoids ``table.export_to_dataframe()``, which synthesizes synthetic headers even
    for headerless tables and requires ``pandas``.
    """
    extracted: list[NormalizedTable] = []
    raw_tables = getattr(doc, "tables", None) or []

    for idx, table in enumerate(raw_tables):
        prov = getattr(table, "prov", None) or []
        page_no = getattr(prov[0], "page_no", None) if prov else None
        data = getattr(table, "data", None)
        if data is None:
            extracted.append(
                NormalizedTable(
                    table_id=str(idx),
                    page=page_no,
                    rows=[],
                    flat_values=[],
                    irregular_grid=False,
                )
            )
            continue

        grid = getattr(data, "grid", None)
        cells = getattr(data, "table_cells", None) or []
        rows_out: list[NormalizedTableRow] = []
        irregular = False

        if grid:
            expected_cols = int(getattr(data, "num_cols", len(grid[0]) if grid else 0))
            for grid_row in grid:
                if len(grid_row) != expected_cols and expected_cols > 0:
                    irregular = True
                row_texts: list[str] = []
                is_header_row = False
                for cell in grid_row:
                    row_texts.append((getattr(cell, "text", None) or "").strip())
                    if getattr(cell, "column_header", False):
                        is_header_row = True
                if any(row_texts):
                    rows_out.append(NormalizedTableRow(header=is_header_row, cells=row_texts))
        elif cells:
            num_rows = int(getattr(data, "num_rows", 0))
            num_cols = int(getattr(data, "num_cols", 0))
            if num_rows <= 0 or num_cols <= 0:
                num_rows = max((int(getattr(c, "end_row_offset_idx", 1)) for c in cells), default=0)
                num_cols = max((int(getattr(c, "end_col_offset_idx", 1)) for c in cells), default=0)
                irregular = True
            grid_text = [["" for _ in range(num_cols)] for _ in range(num_rows)]
            row_is_hdr = [False for _ in range(num_rows)]
            for cell in cells:
                r0 = int(getattr(cell, "start_row_offset_idx", 0))
                r1 = int(getattr(cell, "end_row_offset_idx", r0 + 1))
                c0 = int(getattr(cell, "start_col_offset_idx", 0))
                c1 = int(getattr(cell, "end_col_offset_idx", c0 + 1))
                txt = (getattr(cell, "text", None) or "").strip()
                is_col_hdr = bool(getattr(cell, "column_header", False))
                if r0 < 0 or c0 < 0 or r1 > num_rows or c1 > num_cols:
                    irregular = True
                for r in range(max(0, r0), min(num_rows, r1)):
                    if is_col_hdr:
                        row_is_hdr[r] = True
                    for c in range(max(0, c0), min(num_cols, c1)):
                        grid_text[r][c] = txt
            for r in range(num_rows):
                if any(grid_text[r]):
                    rows_out.append(NormalizedTableRow(header=row_is_hdr[r], cells=grid_text[r]))

        extracted.append(
            NormalizedTable(
                table_id=str(idx),
                page=page_no,
                rows=rows_out,
                flat_values=_flat_cell_values(rows_out),
                irregular_grid=irregular,
            )
        )

    return extracted


def _from_ground_truth_tables(tables: list[GroundTruthTable]) -> list[NormalizedTable]:
    out: list[NormalizedTable] = []
    for t in tables:
        rows = [
            NormalizedTableRow(header=r.header, cells=[c.strip() for c in r.cells]) for r in t.rows
        ]
        out.append(
            NormalizedTable(
                table_id=t.table_id,
                page=t.page,
                rows=rows,
                flat_values=_flat_cell_values(rows),
            )
        )
    return out


def _fingerprint_overlap(gold_vals: list[str], pred_vals: list[str]) -> float:
    if not gold_vals:
        return 0.0
    used: set[int] = set()
    matched = 0
    for gv in gold_vals:
        for pi, pv in enumerate(pred_vals):
            if pi in used:
                continue
            if table_values_equal(gv, pv):
                matched += 1
                used.add(pi)
                break
    return matched / len(gold_vals)


def _match_tables_two_phase(
    gold: list[NormalizedTable],
    pred: list[NormalizedTable],
) -> dict[int, list[int]]:
    """Two-phase fingerprint matching: strict 1-to-1 primary + split fragment attachment."""
    candidates: list[tuple[float, int, int]] = []
    for gi, g in enumerate(gold):
        for pi, p in enumerate(pred):
            score = _fingerprint_overlap(g.flat_values, p.flat_values)
            if score >= DETECTION_OVERLAP_THRESHOLD:
                candidates.append((score, gi, pi))
    candidates.sort(key=lambda t: -t[0])

    primary: dict[int, int] = {}
    used_pred: set[int] = set()
    for _, gi, pi in candidates:
        if gi not in primary and pi not in used_pred:
            primary[gi] = pi
            used_pred.add(pi)

    matched: dict[int, list[int]] = {gi: [pi] for gi, pi in primary.items()}
    for _, gi, pi in candidates:
        if gi in matched and pi not in used_pred:
            matched[gi].append(pi)
            used_pred.add(pi)
    return matched


def _row_similarity(gold_cells: list[str], pred_cells: list[str]) -> float:
    max_len = max(len(gold_cells), len(pred_cells))
    if max_len == 0:
        return 1.0
    matches = 0
    for idx in range(min(len(gold_cells), len(pred_cells))):
        if table_values_equal(gold_cells[idx], pred_cells[idx]):
            matches += 1
    return matches / max_len


def compute_reference_table_metrics(
    gold_tables_raw: list[GroundTruthTable],
    pred_tables: list[NormalizedTable],
) -> tuple[float, float, float | None, float | None]:
    """Compute detection precision/recall, row record match, and native header accuracy."""
    gold_tables = _from_ground_truth_tables(gold_tables_raw)
    if not gold_tables and not pred_tables:
        return 1.0, 1.0, None, None
    if not gold_tables:
        return 0.0, 1.0, None, None
    if not pred_tables:
        has_gold_rows = any(g.rows for g in gold_tables)
        has_gold_headers = any(
            r.header and any(c.strip() for c in r.cells) for g in gold_tables for r in g.rows
        )
        return (
            0.0,
            0.0,
            0.0 if has_gold_rows else None,
            0.0 if has_gold_headers else None,
        )

    matches = _match_tables_two_phase(gold_tables, pred_tables)
    matched_pred_indices = {pi for pis in matches.values() for pi in pis}

    det_recall = len(matches) / len(gold_tables)
    det_precision = len(matched_pred_indices) / len(pred_tables)

    total_gold_rows = 0
    matched_gold_rows = 0
    total_header_cols = 0
    matched_header_cols = 0

    for gi, g_tbl in enumerate(gold_tables):
        p_fragments = [pred_tables[pi] for pi in matches.get(gi, [])]
        pred_rows = [r for pf in p_fragments for r in pf.rows]

        # Record matching pools header + data rows cleanly by column index
        for g_row in g_tbl.rows:
            if not any(c.strip() for c in g_row.cells):
                continue
            total_gold_rows += 1
            best_sim = max(
                (_row_similarity(g_row.cells, p_row.cells) for p_row in pred_rows),
                default=0.0,
            )
            if best_sim >= RECORD_MATCH_THRESHOLD:
                matched_gold_rows += 1

        # Header accuracy scored per gold header column against predicted header-flagged rows
        gold_header_rows = [r for r in g_tbl.rows if r.header]
        if gold_header_rows:
            n_cols = max((len(r.cells) for r in gold_header_rows), default=0)
            pred_header_rows = [r for r in pred_rows if r.header]
            for col_idx in range(n_cols):
                col_tokens = [
                    r.cells[col_idx].strip()
                    for r in gold_header_rows
                    if col_idx < len(r.cells) and r.cells[col_idx].strip()
                ]
                if not col_tokens:
                    continue
                total_header_cols += 1
                expected_col_text = " ".join(col_tokens)
                captured = any(
                    table_values_equal(
                        expected_col_text,
                        p_row.cells[col_idx] if col_idx < len(p_row.cells) else "",
                    )
                    or all(
                        any(table_values_equal(tok, pc) for pc in p_row.cells) for tok in col_tokens
                    )
                    for p_row in pred_header_rows
                )
                if captured:
                    matched_header_cols += 1

    record_match = round(matched_gold_rows / total_gold_rows, 4) if total_gold_rows > 0 else None
    header_accuracy = (
        round(matched_header_cols / total_header_cols, 4) if total_header_cols > 0 else None
    )
    return round(det_precision, 4), round(det_recall, 4), record_match, header_accuracy


def evaluate_table_integrity(
    *,
    doc: Any | None,
    usable: bool,
    reference_tables: list[GroundTruthTable] | None,
) -> list[MetricResult]:
    """Evaluate Mode 1 reference table metrics and Mode 2 native table diagnostics."""
    results: list[MetricResult] = []

    if not usable or doc is None:
        for name, unit in (
            ("table_integrity.detection_precision", "score"),
            ("table_integrity.detection_recall", "score"),
            ("table_integrity.record_match", "score"),
            ("table_integrity.header_accuracy", "score"),
            ("table_integrity.table_count", "count"),
            ("table_integrity.header_marked_ratio", "ratio"),
            ("table_integrity.empty_cell_ratio", "ratio"),
            ("table_integrity.irregular_grid_count", "count"),
        ):
            results.append(
                MetricResult(
                    metric_name=name,
                    dimension="table_integrity",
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

    pred_tables = extract_docling_tables_native(doc)

    # --- Mode 1: Reference-based table integrity metrics ---
    if reference_tables is None:
        for name in (
            "table_integrity.detection_precision",
            "table_integrity.detection_recall",
            "table_integrity.record_match",
            "table_integrity.header_accuracy",
        ):
            results.append(
                MetricResult(
                    metric_name=name,
                    dimension="table_integrity",
                    value=None,
                    unit="score",
                    availability=EvaluationAvailability.NOT_ASSESSED,
                    evaluation_method=EvaluationMethod.NOT_EVALUATED,
                    evidence_source="no_reference_tables",
                    limitations="Table annotations not provided in ground-truth manifest.",
                    reason_codes=[EvaluationReasonCode.NO_GROUND_TRUTH.value],
                )
            )
    else:
        det_p, det_r, rec_match, hdr_acc = compute_reference_table_metrics(
            reference_tables, pred_tables
        )
        det_reasons = (
            [EvaluationReasonCode.TABLE_DETECTION_INCOMPLETE.value]
            if (det_p < 0.8 or det_r < 0.8)
            else []
        )
        results.append(
            MetricResult(
                metric_name="table_integrity.detection_precision",
                dimension="table_integrity",
                value=det_p,
                unit="score",
                availability=EvaluationAvailability.ASSESSED,
                evaluation_method=EvaluationMethod.REFERENCE_MEASURED,
                evidence_source="user_ground_truth_manifest:tables",
                limitations=(
                    "Matched by >=50% normalized cell-fingerprint overlap with two-phase split "
                    "fragment handling."
                ),
                reason_codes=det_reasons,
            )
        )
        results.append(
            MetricResult(
                metric_name="table_integrity.detection_recall",
                dimension="table_integrity",
                value=det_r,
                unit="score",
                availability=EvaluationAvailability.ASSESSED,
                evaluation_method=EvaluationMethod.REFERENCE_MEASURED,
                evidence_source="user_ground_truth_manifest:tables",
                limitations="Matched by >=50% normalized cell-fingerprint overlap.",
                reason_codes=det_reasons,
            )
        )
        if rec_match is None:
            results.append(
                MetricResult(
                    metric_name="table_integrity.record_match",
                    dimension="table_integrity",
                    value=None,
                    unit="score",
                    availability=EvaluationAvailability.NOT_ASSESSED,
                    evaluation_method=EvaluationMethod.NOT_EVALUATED,
                    evidence_source="user_ground_truth_manifest:tables",
                    limitations="Reference tables contain no populated rows to score.",
                    reason_codes=[EvaluationReasonCode.PARTIAL_GROUND_TRUTH.value],
                )
            )
        else:
            results.append(
                MetricResult(
                    metric_name="table_integrity.record_match",
                    dimension="table_integrity",
                    value=rec_match,
                    unit="score",
                    availability=EvaluationAvailability.ASSESSED,
                    evaluation_method=EvaluationMethod.REFERENCE_MEASURED,
                    evidence_source="user_ground_truth_manifest:tables",
                    limitations=(
                        "Aligned by column index with currency/percent/(neg)/suffix numeric "
                        "normalization (1% tolerance) and 0.80 row agreement threshold."
                    ),
                    reason_codes=(
                        [EvaluationReasonCode.TABLE_RECORD_MISMATCH.value]
                        if rec_match < 0.8
                        else []
                    ),
                )
            )
        if hdr_acc is None:
            results.append(
                MetricResult(
                    metric_name="table_integrity.header_accuracy",
                    dimension="table_integrity",
                    value=None,
                    unit="score",
                    availability=EvaluationAvailability.NOT_ASSESSED,
                    evaluation_method=EvaluationMethod.NOT_EVALUATED,
                    evidence_source="user_ground_truth_manifest:tables",
                    limitations="Reference tables do not declare header rows.",
                    reason_codes=[EvaluationReasonCode.PARTIAL_GROUND_TRUTH.value],
                )
            )
        else:
            results.append(
                MetricResult(
                    metric_name="table_integrity.header_accuracy",
                    dimension="table_integrity",
                    value=hdr_acc,
                    unit="score",
                    availability=EvaluationAvailability.ASSESSED,
                    evaluation_method=EvaluationMethod.REFERENCE_MEASURED,
                    evidence_source="user_ground_truth_manifest:tables",
                    limitations=(
                        "Scored per gold header column against native Docling TableCell "
                        "column_header=True flags."
                    ),
                    reason_codes=(
                        [EvaluationReasonCode.TABLE_HEADER_ACCURACY_LOW.value]
                        if hdr_acc < 0.8
                        else []
                    ),
                )
            )

    # --- Mode 2: Reference-free native table structure diagnostics ---
    table_count = len(pred_tables)
    results.append(
        MetricResult(
            metric_name="table_integrity.table_count",
            dimension="table_integrity",
            value=table_count,
            unit="count",
            availability=EvaluationAvailability.ASSESSED,
            evaluation_method=EvaluationMethod.HEURISTIC_DIAGNOSTIC,
            evidence_source="docling_document.tables.data",
            limitations="Count of TableItem elements emitted by Docling.",
            reason_codes=[],
        )
    )

    if table_count == 0:
        for name, unit in (
            ("table_integrity.header_marked_ratio", "ratio"),
            ("table_integrity.empty_cell_ratio", "ratio"),
            ("table_integrity.irregular_grid_count", "count"),
        ):
            results.append(
                MetricResult(
                    metric_name=name,
                    dimension="table_integrity",
                    value=None,
                    unit=unit,
                    availability=EvaluationAvailability.UNAVAILABLE,
                    evaluation_method=EvaluationMethod.NOT_EVALUATED,
                    evidence_source="docling_document.tables.data",
                    limitations="No tables present in converted DoclingDocument.",
                    reason_codes=[EvaluationReasonCode.NO_TABLES_IN_DOCUMENT.value],
                )
            )
        return results

    tables_with_headers = sum(1 for tbl in pred_tables if any(row.header for row in tbl.rows))
    header_ratio = round(tables_with_headers / table_count, 4)

    total_cells = sum(len(row.cells) for tbl in pred_tables for row in tbl.rows)
    empty_cells = sum(
        1 for tbl in pred_tables for row in tbl.rows for cell in row.cells if not cell.strip()
    )
    empty_cell_ratio = round(empty_cells / total_cells, 4) if total_cells > 0 else 1.0
    irregular_count = sum(1 for tbl in pred_tables if tbl.irregular_grid)

    results.append(
        MetricResult(
            metric_name="table_integrity.header_marked_ratio",
            dimension="table_integrity",
            value=header_ratio,
            unit="ratio",
            availability=EvaluationAvailability.ASSESSED,
            evaluation_method=EvaluationMethod.HEURISTIC_DIAGNOSTIC,
            evidence_source="docling_document.tables.data.table_cells",
            limitations=(
                "Fraction of tables with at least one native column_header=True cell; some "
                "data-only schedules legitimately omit headers."
            ),
            reason_codes=(
                [EvaluationReasonCode.TABLE_MISSING_HEADERS.value] if header_ratio < 1.0 else []
            ),
        )
    )
    results.append(
        MetricResult(
            metric_name="table_integrity.empty_cell_ratio",
            dimension="table_integrity",
            value=empty_cell_ratio,
            unit="ratio",
            availability=EvaluationAvailability.ASSESSED,
            evaluation_method=EvaluationMethod.HEURISTIC_DIAGNOSTIC,
            evidence_source="docling_document.tables.data.grid",
            limitations="High empty-cell ratios may reflect sparse forms or grid alignment drift.",
            reason_codes=(
                [EvaluationReasonCode.TABLE_HIGH_EMPTY_CELL_RATIO.value]
                if empty_cell_ratio > 0.5
                else []
            ),
        )
    )
    results.append(
        MetricResult(
            metric_name="table_integrity.irregular_grid_count",
            dimension="table_integrity",
            value=irregular_count,
            unit="count",
            availability=EvaluationAvailability.ASSESSED,
            evaluation_method=EvaluationMethod.HEURISTIC_DIAGNOSTIC,
            evidence_source="docling_document.tables.data",
            limitations=(
                "Counts tables whose row widths or cell coordinates violate declared dimensions."
            ),
            reason_codes=(
                [EvaluationReasonCode.TABLE_GRID_IRREGULAR.value] if irregular_count > 0 else []
            ),
        )
    )

    return results
