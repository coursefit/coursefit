"""C11 Observability: allow-listed JSON logs, EMF metrics, and the error boundary."""

from coursefit_platform.observability.errors import (
    error_boundary,
    register_error,
    to_tool_error,
    validation_message,
)
from coursefit_platform.observability.logs import (
    StructuredLogger,
    configure_logging,
    get_logger,
    request_context,
)
from coursefit_platform.observability.metrics import configure_metrics, emit_metric

__all__ = [
    "StructuredLogger",
    "configure_logging",
    "configure_metrics",
    "emit_metric",
    "error_boundary",
    "get_logger",
    "register_error",
    "request_context",
    "to_tool_error",
    "validation_message",
]
