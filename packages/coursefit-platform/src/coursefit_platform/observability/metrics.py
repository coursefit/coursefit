"""Metrics as CloudWatch Embedded Metric Format lines on standard output (BR-MET-1, NFR Q12).

This is the one place U1 writes to standard output on purpose. Each line is built only
from the fixed metric names and dimension keys below, with values checked by the same
validators as log fields, so no student data can reach it. An unknown name or dimension
is not emitted; a ``metric_rejected`` warning is logged instead. A metric never breaks a
request (U1-NFR-A4).
"""

import json
import math
import sys
import time
from collections.abc import Mapping
from typing import Final, Literal, TextIO

from coursefit_platform.observability.logs import FIELD_VALIDATORS, current_tool, get_logger

NAMESPACE: Final = "CourseFit"

METRICS: Final[Mapping[str, tuple[str, frozenset[str]]]] = {
    # name: (unit, allowed dimension keys)
    "auth_failure": ("Count", frozenset()),
    "auth_ip_blocked": ("Count", frozenset()),
    "authz_denied": ("Count", frozenset({"tool"})),
    "rate_limited": ("Count", frozenset({"bucket"})),
    "tool_error": ("Count", frozenset({"tool", "error_code"})),
    "tool_latency_ms": ("Milliseconds", frozenset({"tool"})),
    "plan_version_conflict": ("Count", frozenset({"tool"})),
    "plans_deleted_idle": ("Count", frozenset()),
    "model_latency_ms": ("Milliseconds", frozenset({"model_id"})),
    "model_cost_usd": ("None", frozenset({"model_id"})),
    # U2 C5 roster refresh and cache (NFR-C5-M1 to M3; added in C5 Code Generation).
    "roster_refresh_outcome": ("Count", frozenset({"outcome", "term"})),
    "roster_refresh_requests": ("Count", frozenset({"term"})),
    "roster_refresh_failed_subjects": ("Count", frozenset({"term"})),
    "roster_refresh_skipped_classes": ("Count", frozenset({"term"})),
    "roster_refresh_duration_ms": ("Milliseconds", frozenset({"term"})),
    "roster_snapshot_age_hours": ("None", frozenset({"term"})),
    "roster_cache_load_ms": ("Milliseconds", frozenset({"term"})),
}
"""The fixed metric set (domain-entities.md, Metric)."""

_TOOL_DIMENSION_DEFAULT: Final = frozenset(
    {"authz_denied", "tool_error", "tool_latency_ms", "plan_version_conflict"}
)

_log = get_logger("coursefit.metrics")

MetricStream = TextIO | None | Literal["stdout"]
_stream: MetricStream = "stdout"


def configure_metrics(stream: MetricStream = "stdout") -> None:
    """Where metric lines go (added for U7, the admin CLI; U7 FD domain-entities §5).

    ``"stdout"`` (the default, and the Lambda behavior) writes to whatever ``sys.stdout`` is
    at the time of each metric, which CloudWatch reads as EMF. ``None`` discards metric
    lines. A stream (for example ``sys.stderr``) receives them instead. The admin CLI uses
    ``None``, or stderr with ``--verbose``, so its stdout carries only command output.
    """
    global _stream
    _stream = stream


def emit_metric(name: str, value: float, dims: Mapping[str, str] | None = None) -> None:
    """Write one EMF line. Metrics that take a ``tool`` dimension default to the current tool."""
    try:
        spec = METRICS.get(name)
        if (
            spec is None
            or isinstance(value, bool)
            or not isinstance(value, int | float)
            or not math.isfinite(value)
        ):
            _log.warning("metric_rejected")
            return
        unit, allowed = spec
        dimensions = dict(dims or {})
        if name in _TOOL_DIMENSION_DEFAULT and "tool" not in dimensions:
            tool = current_tool()
            if tool is not None:
                dimensions["tool"] = tool
        for key, raw in dimensions.items():
            check = FIELD_VALIDATORS.get(key)
            if key not in allowed or check is None or check(raw) is None:
                _log.warning("metric_rejected")
                return
        keys = sorted(dimensions)
        line = {
            "_aws": {
                "Timestamp": int(time.time() * 1000),
                "CloudWatchMetrics": [
                    {
                        "Namespace": NAMESPACE,
                        "Dimensions": [keys],
                        "Metrics": [{"Name": name, "Unit": unit}],
                    }
                ],
            },
            name: value,
            **{key: dimensions[key] for key in keys},
        }
        target = sys.stdout if _stream == "stdout" else _stream
        if target is not None:
            target.write(json.dumps(line, separators=(",", ":"), sort_keys=True) + "\n")
    except Exception:  # never fail a request because of a metric
        _log.warning("metric_rejected")
