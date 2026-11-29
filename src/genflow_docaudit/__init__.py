"""Genflow DocAudit — powered by Docling."""

from genflow_docaudit.config import (
    AuditConfig,
    DiscoveryConfig,
    EngineConfig,
    PolicyConfig,
)
from genflow_docaudit.discovery import DiscoveredInput, DiscoveryResult, discover_inputs
from genflow_docaudit.engine import AuditEngine, get_docling_version_info
from genflow_docaudit.models import (
    AUDIT_SCHEMA_VERSION,
    PRODUCT_ATTRIBUTION,
    PRODUCT_NAME,
    BatchAuditReport,
    BatchAuditSummary,
    ConfidenceSummary,
    DocumentAuditResult,
    DocumentDiagnostics,
    DocumentMetrics,
    EnvironmentMetadata,
    PolicyReason,
    PolicyResult,
    QualityState,
    ReasonCode,
)
from genflow_docaudit.policy import evaluate_policy

__version__ = "0.1.0"

__all__ = [
    "AUDIT_SCHEMA_VERSION",
    "AuditConfig",
    "AuditEngine",
    "BatchAuditReport",
    "BatchAuditSummary",
    "ConfidenceSummary",
    "DiscoveredInput",
    "DiscoveryConfig",
    "DiscoveryResult",
    "DocumentAuditResult",
    "DocumentDiagnostics",
    "DocumentMetrics",
    "EngineConfig",
    "EnvironmentMetadata",
    "PolicyConfig",
    "PolicyReason",
    "PolicyResult",
    "PRODUCT_ATTRIBUTION",
    "PRODUCT_NAME",
    "QualityState",
    "ReasonCode",
    "__version__",
    "discover_inputs",
    "evaluate_policy",
    "get_docling_version_info",
]
