"""CLI interface for Genflow DocAudit."""

from genflow_docaudit.cli.app import (
    EXIT_INTERNAL_ERROR,
    EXIT_OK,
    EXIT_QUALITY_GATE,
    EXIT_USAGE_ERROR,
    main,
)
from genflow_docaudit.cli.parser import build_parser

__all__ = [
    "EXIT_INTERNAL_ERROR",
    "EXIT_OK",
    "EXIT_QUALITY_GATE",
    "EXIT_USAGE_ERROR",
    "build_parser",
    "main",
]
