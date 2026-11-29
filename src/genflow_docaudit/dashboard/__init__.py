"""Local loopback web dashboard for Genflow DocAudit."""

from genflow_docaudit.dashboard.server import (
    DashboardConfigError,
    DashboardServer,
    resolve_brand_mark_path,
    validate_loopback_host,
)

__all__ = [
    "DashboardConfigError",
    "DashboardServer",
    "resolve_brand_mark_path",
    "validate_loopback_host",
]
