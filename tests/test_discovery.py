"""Tests for safe local input discovery."""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

from docling.datamodel.base_models import InputFormat

from genflow_docaudit.config import DiscoveryConfig
from genflow_docaudit.discovery import discover_inputs


def test_discover_individual_and_multiple_files_deterministic_order(tmp_path: Path) -> None:
    file_b = tmp_path / "b.md"
    file_a = tmp_path / "a.csv"
    file_b.write_text("# B\n\nContent B", encoding="utf-8")
    file_a.write_text("col1,col2\n1,2\n", encoding="utf-8")

    result = discover_inputs([file_b, file_a, file_b])
    assert len(result.rejected) == 0
    assert [item.source_name for item in result.accepted] == ["a.csv", "b.md"]
    assert result.accepted[0].detected_format == InputFormat.CSV
    assert result.accepted[1].detected_format == InputFormat.MD

    expected_sha = hashlib.sha256(file_a.read_bytes()).hexdigest()
    assert result.accepted[0].sha256 == expected_sha
    assert result.accepted[0].size_bytes == file_a.stat().st_size


def test_discover_recursive_and_non_recursive_directory(tmp_path: Path) -> None:
    sub = tmp_path / "nested"
    sub.mkdir()
    top = tmp_path / "top.md"
    nested = sub / "inner.csv"
    top.write_text("# Top", encoding="utf-8")
    nested.write_text("a,b\n1,2\n", encoding="utf-8")

    rec = discover_inputs([tmp_path], DiscoveryConfig(recursive=True))
    assert [item.safe_path for item in rec.accepted] == ["nested/inner.csv", "top.md"]

    non_rec = discover_inputs([tmp_path], DiscoveryConfig(recursive=False))
    assert [item.safe_path for item in non_rec.accepted] == ["top.md"]


def test_discover_rejects_missing_unsupported_and_oversized(tmp_path: Path) -> None:
    missing = tmp_path / "missing.pdf"
    unsupported = tmp_path / "payload.exe"
    unsupported.write_bytes(b"MZ\x90\x00")
    oversized = tmp_path / "large.md"
    oversized.write_text("x" * 200, encoding="utf-8")

    cfg = DiscoveryConfig(max_file_size_bytes=100)
    result = discover_inputs([missing, unsupported, oversized], config=cfg)

    assert len(result.accepted) == 0
    codes = {r.source_name: r.reason_code for r in result.rejected}
    assert codes["missing.pdf"] == "FILE_NOT_FOUND"
    assert codes["payload.exe"] == "UNSUPPORTED_FORMAT"
    assert codes["large.md"] == "FILE_SIZE_LIMIT_EXCEEDED"


def test_discover_rejects_generic_zip_and_disguised_zip(tmp_path: Path) -> None:
    plain_zip = tmp_path / "bundle.zip"
    with zipfile.ZipFile(plain_zip, "w") as zf:
        zf.writestr("hello.txt", "hi")

    disguised_zip = tmp_path / "fake.pdf"
    with zipfile.ZipFile(disguised_zip, "w") as zf:
        zf.writestr("hello.txt", "hi")

    valid_docx = tmp_path / "valid.docx"
    with zipfile.ZipFile(valid_docx, "w") as zf:
        zf.writestr("word/document.xml", "<w:document/>")

    result = discover_inputs([plain_zip, disguised_zip, valid_docx])
    assert [item.source_name for item in result.accepted] == ["valid.docx"]
    rejected_codes = {r.source_name: r.reason_code for r in result.rejected}
    assert rejected_codes["bundle.zip"] == "ARCHIVE_REJECTED"
    assert rejected_codes["fake.pdf"] == "ZIP_ARCHIVE_REJECTED"


def test_discover_rejects_remote_urls(tmp_path: Path) -> None:
    local_md = tmp_path / "local.md"
    local_md.write_text("# Local", encoding="utf-8")

    result = discover_inputs(
        [
            "https://example.com/report.pdf",
            "http://127.0.0.1/secret.pdf",
            "s3://bucket/doc.pdf",
            local_md,
        ]
    )
    assert [item.source_name for item in result.accepted] == ["local.md"]
    assert len(result.rejected) == 3
    assert all(r.reason_code == "REMOTE_SOURCE_REJECTED" for r in result.rejected)


def test_discover_rejects_symlink_escape(tmp_path: Path) -> None:
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    secret = outside_dir / "secret.md"
    secret.write_text("# Secret", encoding="utf-8")

    input_root = tmp_path / "input_root"
    input_root.mkdir()
    good = input_root / "good.md"
    good.write_text("# Good", encoding="utf-8")

    escaping_link = input_root / "escape.md"
    escaping_link.symlink_to(secret)

    # Also test symlink escaping an explicit allowed_root passed directly
    result_dir = discover_inputs([input_root])
    assert [item.source_name for item in result_dir.accepted] == ["good.md"]
    assert len(result_dir.rejected) == 1
    assert result_dir.rejected[0].reason_code == "SYMLINK_ESCAPE_REJECTED"

    result_file = discover_inputs([escaping_link], allowed_roots=[input_root])
    assert len(result_file.accepted) == 0
    assert result_file.rejected[0].reason_code == "SYMLINK_ESCAPE_REJECTED"
