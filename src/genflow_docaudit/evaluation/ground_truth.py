"""Safe, local-only vendor-neutral ground-truth manifest loader and validator."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator

from genflow_docaudit.discovery import is_remote_uri

GROUND_TRUTH_MANIFEST_VERSION = "1.0.0"
SUPPORTED_MANIFEST_VERSIONS: frozenset[str] = frozenset({"1.0.0"})
DEFAULT_MAX_MANIFEST_BYTES = 50 * 1024 * 1024  # 50 MiB
DEFAULT_MAX_REFERENCE_FILE_BYTES = 50 * 1024 * 1024  # 50 MiB

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class GroundTruthLoadError(ValueError):
    """Raised when a ground-truth manifest or reference file fails validation."""


class GroundTruthMismatchError(GroundTruthLoadError):
    """Raised when a manifest entry conflicts with the audited file SHA-256."""


class GroundTruthHeadingNode(BaseModel):
    """Nested expected heading node matching clean-room hierarchy specification."""

    text: str
    page: int | None = None
    children: list[GroundTruthHeadingNode] = Field(default_factory=list)

    @field_validator("text")
    @classmethod
    def _nonempty_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Heading text must not be empty.")
        return cleaned


class GroundTruthTableRow(BaseModel):
    """Single row of an expected reference table."""

    header: bool = False
    cells: list[str] = Field(default_factory=list)


class GroundTruthTable(BaseModel):
    """Normalized expected reference table definition."""

    table_id: str
    page: int | None = None
    rows: list[GroundTruthTableRow] = Field(default_factory=list)


class GroundTruthDocument(BaseModel):
    """Per-document reference binding inside a Genflow ground-truth manifest."""

    doc_id: str
    source_sha256: str
    source_name: str | None = None
    safe_relative_path: str | None = None
    reference_text_path: str | None = None
    reference_text: str | None = None
    headings_path: str | None = None
    headings: list[GroundTruthHeadingNode] | None = None
    tables_path: str | None = None
    tables: list[GroundTruthTable] | None = None

    @field_validator("doc_id")
    @classmethod
    def _validate_doc_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("doc_id must not be empty.")
        return cleaned

    @field_validator("source_sha256")
    @classmethod
    def _validate_sha256(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not _SHA256_RE.match(normalized):
            raise ValueError(
                f"source_sha256 must be a 64-character lowercase hex digest, got {value!r}."
            )
        return normalized


class GroundTruthManifest(BaseModel):
    """Vendor-neutral versioned ground-truth manifest schema (v1.0.0)."""

    manifest_version: str = GROUND_TRUTH_MANIFEST_VERSION
    description: str | None = None
    documents: list[GroundTruthDocument] = Field(default_factory=list)

    @field_validator("manifest_version")
    @classmethod
    def _validate_version(cls, value: str) -> str:
        if value not in SUPPORTED_MANIFEST_VERSIONS:
            supported = ", ".join(sorted(SUPPORTED_MANIFEST_VERSIONS))
            raise ValueError(f"Unsupported manifest_version {value!r}. Supported: {supported}.")
        return value


@dataclass(frozen=True)
class ResolvedGroundTruth:
    """Resolved reference payload held purely in memory for one document."""

    doc_id: str
    source_sha256: str
    source_name: str | None
    safe_relative_path: str | None
    reference_text: str | None
    headings: list[GroundTruthHeadingNode] | None
    tables: list[GroundTruthTable] | None

    @property
    def modalities(self) -> list[str]:
        out: list[str] = []
        if self.reference_text is not None:
            out.append("reference_text")
        if self.headings is not None:
            out.append("headings")
        if self.tables is not None:
            out.append("tables")
        return out


@dataclass(frozen=True)
class LoadedGroundTruthBundle:
    """Validated manifest index keyed by SHA-256 and strict conflict lookups."""

    manifest_version: str
    by_sha256: dict[str, ResolvedGroundTruth]
    by_source_name: dict[str, ResolvedGroundTruth]
    by_relative_path: dict[str, ResolvedGroundTruth]

    def resolve_for_document(
        self,
        *,
        source_sha256: str,
        source_name: str,
        safe_relative_path: str,
    ) -> ResolvedGroundTruth | None:
        """Resolve reference data strictly by SHA-256, rejecting mismatched names/paths.

        Raises ``GroundTruthMismatchError`` if a manifest entry explicitly names
        the audited file or relative path with a different SHA-256 digest.
        """
        by_sha = self.by_sha256.get(source_sha256)
        if by_sha is not None:
            if by_sha.source_name is not None and by_sha.source_name != source_name:
                raise GroundTruthMismatchError(
                    f"Manifest entry {by_sha.doc_id!r} matches SHA-256 {source_sha256[:12]}... "
                    f"but expects source_name {by_sha.source_name!r}, got {source_name!r}."
                )
            return by_sha

        conflict_entry = self.by_relative_path.get(safe_relative_path) or self.by_source_name.get(
            source_name
        )
        if conflict_entry is not None:
            raise GroundTruthMismatchError(
                f"Ground-truth manifest entry {conflict_entry.doc_id!r} for "
                f"{conflict_entry.source_name or conflict_entry.safe_relative_path!r} expects "
                f"SHA-256 {conflict_entry.source_sha256[:12]}..., but audited file has "
                f"{source_sha256[:12]}.... Refusing to apply mismatched ground truth."
            )
        return None


def _ensure_safe_local_file(
    path: Path,
    *,
    root_dir: Path,
    max_bytes: int,
    label: str,
) -> Path:
    if is_remote_uri(str(path)):
        raise GroundTruthLoadError(f"Remote {label} paths are not supported: {path}")
    if path.is_symlink():
        try:
            resolved_sym = path.resolve(strict=True)
            resolved_sym.relative_to(root_dir)
        except (OSError, ValueError) as exc:
            raise GroundTruthLoadError(
                f"{label} symlink {path.name!r} resolves outside manifest directory."
            ) from exc
    if not path.exists() or not path.is_file():
        raise GroundTruthLoadError(f"{label} does not exist or is not a file: {path.name}")
    resolved = path.resolve(strict=True)
    try:
        resolved.relative_to(root_dir)
    except ValueError as exc:
        raise GroundTruthLoadError(
            f"{label} path {path.name!r} escapes manifest root directory."
        ) from exc
    size = resolved.stat().st_size
    if size > max_bytes:
        raise GroundTruthLoadError(
            f"{label} ({size} bytes) exceeds maximum allowed size ({max_bytes} bytes)."
        )
    return resolved


def _resolve_reference_subpath(raw_rel: str, *, root_dir: Path, max_bytes: int, label: str) -> Path:
    if is_remote_uri(raw_rel):
        raise GroundTruthLoadError(f"Remote {label} URIs are prohibited: {raw_rel!r}")
    candidate = Path(raw_rel)
    if candidate.is_absolute():
        raise GroundTruthLoadError(
            f"Absolute {label} paths are prohibited in manifest: {raw_rel!r}"
        )
    joined = root_dir / candidate
    return _ensure_safe_local_file(joined, root_dir=root_dir, max_bytes=max_bytes, label=label)


def load_ground_truth_manifest(
    manifest_path: str | Path,
    *,
    max_manifest_bytes: int = DEFAULT_MAX_MANIFEST_BYTES,
    max_reference_file_bytes: int = DEFAULT_MAX_REFERENCE_FILE_BYTES,
) -> LoadedGroundTruthBundle:
    """Load and cryptographically/structurally validate a local ground-truth manifest."""
    raw_str = str(manifest_path)
    if is_remote_uri(raw_str):
        raise GroundTruthLoadError(f"Remote manifest URIs are prohibited: {raw_str!r}")

    path = Path(manifest_path)
    if path.is_symlink():
        raise GroundTruthLoadError(f"Symlink manifest path is not permitted: {path.name}")
    if not path.exists() or not path.is_file():
        raise GroundTruthLoadError(f"Ground-truth manifest does not exist: {path.name}")

    root_dir = path.resolve(strict=True).parent
    resolved_manifest = _ensure_safe_local_file(
        path,
        root_dir=root_dir,
        max_bytes=max_manifest_bytes,
        label="Ground-truth manifest",
    )

    try:
        raw_text = resolved_manifest.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GroundTruthLoadError(f"Invalid ground-truth manifest JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise GroundTruthLoadError("Ground-truth manifest root must be a JSON object.")

    try:
        manifest = GroundTruthManifest.model_validate(data)
    except ValidationError as exc:
        raise GroundTruthLoadError(f"Ground-truth manifest schema error: {exc}") from exc

    by_sha256: dict[str, ResolvedGroundTruth] = {}
    by_source_name: dict[str, ResolvedGroundTruth] = {}
    by_relative_path: dict[str, ResolvedGroundTruth] = {}
    seen_doc_ids: set[str] = set()

    for doc in manifest.documents:
        if doc.doc_id in seen_doc_ids:
            raise GroundTruthLoadError(f"Duplicate doc_id in manifest: {doc.doc_id!r}")
        seen_doc_ids.add(doc.doc_id)

        if doc.source_sha256 in by_sha256:
            raise GroundTruthLoadError(
                f"Duplicate source_sha256 in manifest for doc_id {doc.doc_id!r}."
            )

        if doc.reference_text is not None and doc.reference_text_path is not None:
            raise GroundTruthLoadError(
                f"Document {doc.doc_id!r} cannot specify both inline reference_text "
                "and reference_text_path."
            )
        if doc.headings is not None and doc.headings_path is not None:
            raise GroundTruthLoadError(
                f"Document {doc.doc_id!r} cannot specify both headings and headings_path."
            )
        if doc.tables is not None and doc.tables_path is not None:
            raise GroundTruthLoadError(
                f"Document {doc.doc_id!r} cannot specify both tables and tables_path."
            )

        ref_text = doc.reference_text
        if doc.reference_text_path is not None:
            ref_text_file = _resolve_reference_subpath(
                doc.reference_text_path,
                root_dir=root_dir,
                max_bytes=max_reference_file_bytes,
                label="reference_text_path",
            )
            try:
                ref_text = ref_text_file.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                raise GroundTruthLoadError(
                    f"Unable to read reference_text_path for {doc.doc_id!r}: {exc}"
                ) from exc

        headings = doc.headings
        if doc.headings_path is not None:
            headings_file = _resolve_reference_subpath(
                doc.headings_path,
                root_dir=root_dir,
                max_bytes=max_reference_file_bytes,
                label="headings_path",
            )
            headings = _load_headings_file(headings_file, doc_id=doc.doc_id)

        tables = doc.tables
        if doc.tables_path is not None:
            tables_file = _resolve_reference_subpath(
                doc.tables_path,
                root_dir=root_dir,
                max_bytes=max_reference_file_bytes,
                label="tables_path",
            )
            tables = _load_tables_file(tables_file, doc_id=doc.doc_id)

        resolved = ResolvedGroundTruth(
            doc_id=doc.doc_id,
            source_sha256=doc.source_sha256,
            source_name=doc.source_name,
            safe_relative_path=doc.safe_relative_path,
            reference_text=ref_text,
            headings=headings,
            tables=tables,
        )
        by_sha256[doc.source_sha256] = resolved
        if doc.source_name is not None:
            by_source_name[doc.source_name] = resolved
        if doc.safe_relative_path is not None:
            by_relative_path[doc.safe_relative_path] = resolved

    return LoadedGroundTruthBundle(
        manifest_version=manifest.manifest_version,
        by_sha256=by_sha256,
        by_source_name=by_source_name,
        by_relative_path=by_relative_path,
    )


def _load_headings_file(path: Path, *, doc_id: str) -> list[GroundTruthHeadingNode]:
    try:
        raw: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GroundTruthLoadError(
            f"Unable to parse headings_path JSON for {doc_id!r}: {exc}"
        ) from exc
    if not isinstance(raw, list):
        raise GroundTruthLoadError(
            f"headings_path for {doc_id!r} must contain a JSON array of heading nodes."
        )
    try:
        return [GroundTruthHeadingNode.model_validate(item) for item in raw]
    except ValidationError as exc:
        raise GroundTruthLoadError(f"Invalid headings annotation for {doc_id!r}: {exc}") from exc


def _load_tables_file(path: Path, *, doc_id: str) -> list[GroundTruthTable]:
    try:
        raw: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GroundTruthLoadError(
            f"Unable to parse tables_path JSON for {doc_id!r}: {exc}"
        ) from exc
    if not isinstance(raw, list):
        raise GroundTruthLoadError(
            f"tables_path for {doc_id!r} must contain a JSON array of table objects."
        )
    try:
        return [GroundTruthTable.model_validate(item) for item in raw]
    except ValidationError as exc:
        raise GroundTruthLoadError(f"Invalid tables annotation for {doc_id!r}: {exc}") from exc
