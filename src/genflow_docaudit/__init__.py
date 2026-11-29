"""Genflow DocAudit — powered by Docling."""

from genflow_docaudit.config import (
    AuditConfig,
    DiscoveryConfig,
    EngineConfig,
    PolicyConfig,
)
from genflow_docaudit.discovery import DiscoveredInput, DiscoveryResult, discover_inputs
from genflow_docaudit.engine import (
    AuditEngine,
    build_config_snapshot,
    get_docling_version_info,
)
from genflow_docaudit.models import (
    AUDIT_SCHEMA_VERSION,
    PRODUCT_ATTRIBUTION,
    PRODUCT_NAME,
    SUPPORTED_SCHEMA_VERSIONS,
    BatchAuditReport,
    BatchAuditSummary,
    ConfidenceSummary,
    ConfigSnapshot,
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
from genflow_docaudit.reports import (
    AuditReportLoadError,
    load_audit_report,
    render_html_report,
    render_review_queue_csv,
    write_html_report,
    write_review_queue_csv,
)

__version__ = "0.1.0"

__all__ = [
    "AUDIT_SCHEMA_VERSION",
    "AuditConfig",
    "AuditEngine",
    "AuditReportLoadError",
    "BatchAuditReport",
    "BatchAuditSummary",
    "ConfidenceSummary",
    "ConfigSnapshot",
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
    "SUPPORTED_SCHEMA_VERSIONS",
    "__version__",
    "build_config_snapshot",
    "discover_inputs",
    "evaluate_policy",
    "get_docling_version_info",
    "load_audit_report",
    "render_html_report",
    "render_review_queue_csv",
    "write_html_report",
    "write_review_queue_csv",
]
