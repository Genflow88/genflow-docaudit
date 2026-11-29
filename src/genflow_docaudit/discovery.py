"""Safe, deterministic local input discovery for Genflow DocAudit."""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Iterable, Sequence
from pathlib import Path

from docling.datamodel.base_models import FormatToExtensions, InputFormat
from pydantic import BaseModel, Field

from genflow_docaudit.config import DiscoveryConfig

_CHUNK_SIZE_BYTES = 65_536
_URI_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://")


def is_remote_uri(raw: str) -> bool:
    """Return True when a path string begins with a URL/URI scheme."""
    return bool(_URI_SCHEME_RE.match(raw.strip()))


_ZIP_MAGIC_PREFIXES = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")

# Formats whose files are valid ZIP-based document containers rather than generic archives.
_ZIP_CONTAINER_FORMATS = frozenset(
    {
        InputFormat.DOCX,
        InputFormat.XLSX,
        InputFormat.PPTX,
        InputFormat.ODT,
        InputFormat.ODS,
        InputFormat.ODP,
        InputFormat.EPUB,
        InputFormat.IWORK_PAGES,
        InputFormat.IWORK_KEYNOTE,
        InputFormat.IWORK_NUMBERS,
        InputFormat.DCLX,
    }
)
_ZIP_CONTAINER_EXTENSIONS: frozenset[str] = frozenset(
    ext.lower() for fmt in _ZIP_CONTAINER_FORMATS for ext in FormatToExtensions.get(fmt, [])
)

# Archive formats explicitly rejected in the local-first MVP.
_GENERIC_ARCHIVE_EXTENSIONS = frozenset({"zip", "tar", "gz", "tgz", "bz2", "xz", "7z", "rar"})

_EXTENSION_TO_FORMATS: dict[str, list[InputFormat]] = {}
for _fmt, _exts in FormatToExtensions.items():
    for _ext in _exts:
        _EXTENSION_TO_FORMATS.setdefault(_ext.lower(), []).append(_fmt)


class DiscoveryError(ValueError):
    """Raised when input discovery encounters a rejected source in strict mode."""

    def __init__(self, reason_code: str, safe_message: str, source_name: str) -> None:
        super().__init__(safe_message)
        self.reason_code = reason_code
        self.safe_message = safe_message
        self.source_name = source_name


class DiscoveredInput(BaseModel):
    """Validated local input file ready for Docling conversion."""

    resolved_path: Path
    safe_path: str
    source_name: str
    size_bytes: int
    sha256: str
    detected_format: InputFormat


class RejectedInput(BaseModel):
    """Sanitized record of an input rejected during discovery."""

    safe_path: str
    source_name: str
    reason_code: str
    reason: str


class DiscoveryResult(BaseModel):
    """Ordered output of safe input discovery."""

    accepted: list[DiscoveredInput] = Field(default_factory=list)
    rejected: list[RejectedInput] = Field(default_factory=list)


def _safe_label_for_raw(raw: str | Path) -> tuple[str, str]:
    """Return (safe_path, source_name) without leaking host directory prefixes."""
    if isinstance(raw, Path):
        name = raw.name or str(raw)
        return name, name
    if _URI_SCHEME_RE.match(raw):
        return "<remote-source>", "<remote-source>"
    name = Path(raw).name or "<unknown>"
    return name, name


def _is_remote_source(raw: str | Path) -> bool:
    return isinstance(raw, str) and bool(_URI_SCHEME_RE.match(raw.strip()))


def _normalize_extension(path: Path) -> str:
    lower_name = path.name.lower()
    if lower_name.endswith(".tar.gz"):
        return "tar.gz"
    if lower_name.endswith(".dclg.xml"):
        return "dclg.xml"
    return path.suffix[1:].lower() if path.suffix else ""


def _read_magic_prefix(path: Path) -> bytes:
    with path.open("rb") as handle:
        return handle.read(8)


def _compute_sha256_bounded(path: Path, max_bytes: int) -> tuple[str, int]:
    """Compute SHA-256 incrementally while enforcing the configured byte limit."""
    hasher = hashlib.sha256()
    total = 0
    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK_SIZE_BYTES):
            total += len(chunk)
            if total > max_bytes:
                raise DiscoveryError(
                    "FILE_SIZE_LIMIT_EXCEEDED",
                    f"File exceeds maximum allowed size of {max_bytes} bytes.",
                    path.name,
                )
            hasher.update(chunk)
    return hasher.hexdigest(), total


def _is_within_root(resolved: Path, root: Path) -> bool:
    try:
        resolved.relative_to(root)
        return True
    except ValueError:
        return False


def _detect_format(path: Path, ext: str) -> InputFormat | None:
    if not ext:
        return None
    candidates = _EXTENSION_TO_FORMATS.get(ext, [])
    if not candidates:
        return None
    # Deterministic precedence when an extension maps to multiple formats (e.g., xml, txt)
    if len(candidates) == 1:
        return candidates[0]
    if ext == "txt" and InputFormat.MD in candidates:
        return InputFormat.MD
    if ext in {"htm", "html", "xhtml"} and InputFormat.HTML in candidates:
        return InputFormat.HTML
    if ext == "xml" and InputFormat.XML_JATS in candidates:
        return InputFormat.XML_JATS
    return candidates[0]


def _validate_candidate(
    raw_path: Path,
    *,
    safe_path: str,
    permitted_roots: Sequence[Path],
    config: DiscoveryConfig,
) -> DiscoveredInput:
    source_name = raw_path.name or safe_path

    # Check symlink containment before following/reading
    if config.reject_symlinks_outside_root and raw_path.is_symlink():
        try:
            resolved_target = raw_path.resolve(strict=True)
        except OSError as exc:
            raise DiscoveryError(
                "BROKEN_SYMLINK",
                f"Symlink '{source_name}' cannot be resolved.",
                source_name,
            ) from exc
        if not any(_is_within_root(resolved_target, root) for root in permitted_roots):
            raise DiscoveryError(
                "SYMLINK_ESCAPE_REJECTED",
                f"Symlink '{source_name}' points outside the permitted input root.",
                source_name,
            )

    try:
        resolved = raw_path.resolve(strict=True)
    except FileNotFoundError as exc:
        raise DiscoveryError(
            "FILE_NOT_FOUND",
            f"Input file '{source_name}' does not exist.",
            source_name,
        ) from exc
    except OSError as exc:
        raise DiscoveryError(
            "FILE_UNREADABLE",
            f"Input file '{source_name}' cannot be accessed.",
            source_name,
        ) from exc

    if config.reject_symlinks_outside_root and not any(
        _is_within_root(resolved, root) for root in permitted_roots
    ):
        raise DiscoveryError(
            "PATH_OUTSIDE_ROOT",
            f"Path '{source_name}' resolves outside the permitted input root.",
            source_name,
        )

    if not resolved.is_file():
        raise DiscoveryError(
            "NOT_A_REGULAR_FILE",
            f"Input '{source_name}' is not a regular file.",
            source_name,
        )

    try:
        stat_info = resolved.stat()
    except OSError as exc:
        raise DiscoveryError(
            "FILE_UNREADABLE",
            f"Cannot stat input file '{source_name}'.",
            source_name,
        ) from exc

    if stat_info.st_size > config.max_file_size_bytes:
        raise DiscoveryError(
            "FILE_SIZE_LIMIT_EXCEEDED",
            (
                f"File '{source_name}' ({stat_info.st_size} bytes) exceeds "
                f"max_file_size_bytes ({config.max_file_size_bytes} bytes)."
            ),
            source_name,
        )

    ext = _normalize_extension(resolved)

    if ext in _GENERIC_ARCHIVE_EXTENSIONS or ext == "tar.gz":
        raise DiscoveryError(
            "ARCHIVE_REJECTED",
            f"Archive input '{source_name}' is rejected in local-first MVP.",
            source_name,
        )

    try:
        magic = _read_magic_prefix(resolved)
    except OSError as exc:
        raise DiscoveryError(
            "FILE_UNREADABLE",
            f"Input file '{source_name}' is not readable.",
            source_name,
        ) from exc

    if magic.startswith(_ZIP_MAGIC_PREFIXES) and ext not in _ZIP_CONTAINER_EXTENSIONS:
        raise DiscoveryError(
            "ZIP_ARCHIVE_REJECTED",
            f"Generic ZIP archive '{source_name}' is rejected in local-first MVP.",
            source_name,
        )

    detected_format = _detect_format(resolved, ext)
    if detected_format is None or detected_format == InputFormat.METS_GBS:
        raise DiscoveryError(
            "UNSUPPORTED_FORMAT",
            f"File '{source_name}' has an unsupported or unrecognized format.",
            source_name,
        )

    if config.allowed_formats is not None and detected_format not in config.allowed_formats:
        raise DiscoveryError(
            "DISALLOWED_FORMAT",
            (
                f"Format '{detected_format.value}' for '{source_name}' "
                "is not allowed by configuration."
            ),
            source_name,
        )

    sha256, actual_size = _compute_sha256_bounded(resolved, config.max_file_size_bytes)

    return DiscoveredInput(
        resolved_path=resolved,
        safe_path=safe_path,
        source_name=source_name,
        size_bytes=actual_size,
        sha256=sha256,
        detected_format=detected_format,
    )


def _walk_directory_sorted(root: Path, recursive: bool) -> list[Path]:
    """Deterministically collect entries in a directory without following symlinked dirs."""
    entries: list[Path] = []
    if not recursive:
        for child in sorted(root.iterdir(), key=lambda p: p.name):
            if child.is_file() or child.is_symlink():
                entries.append(child)
        return entries

    # os.walk with followlinks=False avoids infinite symlink loops and exposes
    # symlinked files cleanly for containment checks.
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        current_dir = Path(dirpath)
        # Check symlinked directories too in case a symlinked subdir escapes root
        for dname in list(dirnames):
            dpath = current_dir / dname
            if dpath.is_symlink():
                entries.append(dpath)
                dirnames.remove(dname)
        for fname in sorted(filenames):
            entries.append(current_dir / fname)
    return entries


def discover_inputs(
    sources: Sequence[str | Path] | Iterable[str | Path],
    config: DiscoveryConfig | None = None,
    *,
    allowed_roots: Sequence[Path] | None = None,
) -> DiscoveryResult:
    """Safely discover, validate, and hash local document inputs.

    Args:
        sources: One or more local file or directory paths. Remote URLs and
            URI schemes are rejected.
        config: Discovery validation configuration.
        allowed_roots: Optional explicit root directories constraining all
            resolved targets (including standalone file arguments).

    Returns:
        DiscoveryResult containing deterministically ordered accepted inputs
        and sanitized rejected-input records.
    """
    cfg = config or DiscoveryConfig()
    explicit_roots: list[Path] = (
        [r.resolve() for r in allowed_roots] if allowed_roots is not None else []
    )

    accepted_by_resolved: dict[Path, DiscoveredInput] = {}
    rejected: list[RejectedInput] = []

    raw_items = list(sources)
    multiple_sources = len(raw_items) > 1

    for raw in raw_items:
        if _is_remote_source(raw):
            safe_path, source_name = _safe_label_for_raw(raw)
            rejected.append(
                RejectedInput(
                    safe_path=safe_path,
                    source_name=source_name,
                    reason_code="REMOTE_SOURCE_REJECTED",
                    reason="Remote URLs and remote sources are disabled in local-first mode.",
                )
            )
            continue

        candidate = Path(raw) if isinstance(raw, str) else raw

        if candidate.is_dir() and not candidate.is_symlink():
            dir_root = candidate.resolve()
            if explicit_roots and not any(_is_within_root(dir_root, r) for r in explicit_roots):
                rejected.append(
                    RejectedInput(
                        safe_path=candidate.name or "<directory>",
                        source_name=candidate.name or "<directory>",
                        reason_code="PATH_OUTSIDE_ROOT",
                        reason="Directory resolves outside the permitted input root.",
                    )
                )
                continue

            permitted = explicit_roots if explicit_roots else [dir_root]
            for entry in _walk_directory_sorted(candidate, cfg.recursive):
                rel = entry.relative_to(candidate).as_posix()
                safe_rel = f"{candidate.name}/{rel}" if multiple_sources else rel
                try:
                    item = _validate_candidate(
                        entry,
                        safe_path=safe_rel,
                        permitted_roots=permitted,
                        config=cfg,
                    )
                except DiscoveryError as err:
                    rejected.append(
                        RejectedInput(
                            safe_path=safe_rel,
                            source_name=err.source_name,
                            reason_code=err.reason_code,
                            reason=err.safe_message,
                        )
                    )
                    continue
                accepted_by_resolved.setdefault(item.resolved_path, item)
        else:
            safe_path, _ = _safe_label_for_raw(candidate)
            permitted = explicit_roots if explicit_roots else [candidate.parent.resolve()]
            try:
                item = _validate_candidate(
                    candidate,
                    safe_path=safe_path,
                    permitted_roots=permitted,
                    config=cfg,
                )
            except DiscoveryError as err:
                rejected.append(
                    RejectedInput(
                        safe_path=safe_path,
                        source_name=err.source_name,
                        reason_code=err.reason_code,
                        reason=err.safe_message,
                    )
                )
                continue
            accepted_by_resolved.setdefault(item.resolved_path, item)

    accepted = sorted(
        accepted_by_resolved.values(),
        key=lambda item: (item.safe_path, str(item.resolved_path)),
    )
    rejected.sort(key=lambda r: (r.safe_path, r.reason_code))
    return DiscoveryResult(accepted=accepted, rejected=rejected)
