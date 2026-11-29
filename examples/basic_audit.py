"""Minimal local-first example using Genflow DocAudit's shared AuditEngine."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from genflow_docaudit import AuditConfig, AuditEngine, EngineConfig


def main() -> None:
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        sample_md = root / "sample.md"
        sample_md.write_text("# Sample Document\n\nAudit test content.\n", encoding="utf-8")

        sample_csv = root / "metrics.csv"
        sample_csv.write_text("col_a,col_b\n1,2\n", encoding="utf-8")

        config = AuditConfig(
            engine=EngineConfig(pdf_pipeline="native", pdf_backend="pypdfium2")
        )
        engine = AuditEngine(config=config)
        report = engine.audit_paths([root])
        print(report.to_strict_json(indent=2))


if __name__ == "__main__":
    main()
