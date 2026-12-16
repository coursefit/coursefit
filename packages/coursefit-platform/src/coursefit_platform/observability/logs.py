"""Structured JSON logging with an allow-list filter (BR-LOG-1 to BR-LOG-6).

Every log line, from CourseFit or from any library, passes through ``AllowListFilter`` on
the root handler (NFR Design Q8). Only allow-listed fields with valid values survive; the
names of anything removed go into ``dropped_fields``. Messages are never written: a
CourseFit event is an identifier, and a library's free-text message is replaced by
``library_log``. Exceptions are written as their type and code locations only (BR-LOG-4).
"""

import contextlib
import json
import logging
import math
import re
import sys
import traceback
from collections.abc import Callable, Iterator, Mapping
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Any, Final, TextIO
from uuid import UUID

from coursefit_contracts import ErrorCode
from coursefit_platform.tools import TOOL_NAMES

_EVENT = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_COMPONENT = re.compile(r"^[a-z][a-z0-9_.]{0,63}$")
_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")
_MODEL_ID = re.compile(r"^[A-Za-z0-9._:/-]{1,100}$")
_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]{0,99}$")

RATE_LIMIT_BUCKETS: Final[frozenset[str]] = frozenset(
    {"all_minute", "model_minute", "model_day", "auth_failures"}
)

THIRD_PARTY_LOGGERS: Final[tuple[str, ...]] = (
    "psycopg",
    "boto3",
    "botocore",
    "urllib3",
    "s3transfer",
    "httpx",
    "httpcore",
    "testcontainers",
)

_MAX_FRAMES = 10

_request_id: ContextVar[str | None] = ContextVar("coursefit_request_id", default=None)
_tool: ContextVar[str | None] = ContextVar("coursefit_tool", default=None)


# ------------------------------------------------------------------ field validators
def _uuid(value: object) -> str | None:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, str):
        try:
            return str(UUID(value))
        except ValueError:
            return None
    return None


def _matching(pattern: re.Pattern[str]) -> Callable[[object], str | None]:
    def check(value: object) -> str | None:
        return value if isinstance(value, str) and pattern.fullmatch(value) else None

    return check


def _member(allowed: frozenset[str]) -> Callable[[object], str | None]:
    def check(value: object) -> str | None:
        return value if isinstance(value, str) and value in allowed else None

    return check


def _count(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _number(value: object) -> float | int | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _http_status(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or not 100 <= value <= 599:
        return None
    return value


def _flag(value: object) -> bool | None:
    return value if isinstance(value, bool) else None


_ERROR_CODES: Final[frozenset[str]] = frozenset(code.value for code in ErrorCode)

FIELD_VALIDATORS: Final[Mapping[str, Callable[[object], object | None]]] = {
    "request_id": _matching(_REQUEST_ID),
    "tool": _member(TOOL_NAMES),
    "client_id": _uuid,
    "plan_id": _uuid,
    "error_code": _member(_ERROR_CODES),
    "latency_ms": _number,
    "deleted_count": _count,
    "result_count": _count,
    "question_count": _count,
    "weekly_count": _count,
    "dated_count": _count,
    "selection_count": _count,
    "applied_count": _count,
    "model_id": _matching(_MODEL_ID),
    "model_task": _member(frozenset({"interpret", "follow_up", "expand_terms", "rank"})),
    "model_outcome": _member(
        frozenset(
            {
                "success",
                "timeout",
                "network",
                "throttled",
                "provider_error",
                "invalid_response",
                "configuration",
                "cancelled",
            }
        )
    ),
    "input_tokens": _count,
    "output_tokens": _count,
    "cost_usd": _number,
    "used_fallback": _flag,
    "bucket": _member(RATE_LIMIT_BUCKETS),
    "sqlstate": _matching(re.compile(r"^[0-9A-Z]{5}$")),
    # U2 C4 catalog startup event (C4-NFR-O1): rule counts and the rule file's SHA-256.
    "verified_count": _count,
    "unverified_count": _count,
    "removed_count": _count,
    "rules_sha256": _matching(re.compile(r"^sha256:[0-9a-f]{64}$")),
    # U2 C5 roster refresh and cache events (NFR-C5-M1 to M4): codes and counts only.
    "term": _member(frozenset({"SP27"})),
    "outcome": _member(frozenset({"swapped", "failed_kept_previous", "already_running"})),
    "reason": _matching(re.compile(r"^[a-z][a-z0-9_]{0,40}$")),
    "subject": _matching(re.compile(r"^[A-Z]{2,8}$")),
    "snapshot_id": _count,
    "course_count": _count,
    "subject_count": _count,
    "failed_count": _count,
    "skipped_count": _count,
    "carried_count": _count,
    "request_count": _count,
    # U6 MCP server access log and SDK log bridge (I-U1-1, U6 NFR Design P5): fixed sets only.
    "http_method": _member(frozenset({"GET", "POST", "DELETE", "OPTIONS", "other"})),
    "http_path": _member(frozenset({"/mcp", "other"})),
    "http_status": _http_status,
    "mcp_method": _member(
        frozenset(
            {"initialize", "notifications/initialized", "tools/list", "tools/call", "ping", "other"}
        )
    ),
    "sdk_logger": _matching(re.compile(r"^mcp(\.[a-z_]+)*$")),
}
"""The allow-listed caller fields and their checks (domain-entities.md, LogEvent).

``timestamp``, ``level``, ``component``, ``event``, ``exception_type``,
``exception_frames``, and ``dropped_fields`` are added by the filter itself. ``sqlstate``
(a five-character Postgres error code) and ``applied_count`` were added in Code Generation.
``verified_count``, ``unverified_count``, ``removed_count``, and ``rules_sha256`` were added
in U2 C4 Code Generation for the ``catalog_rules_loaded`` event (C4-NFR-O1). ``term``,
``outcome``, ``reason`` (a short snake_case code), ``subject`` (a public roster subject code),
and the roster counts were added in U2 C5 Code Generation (NFR-C5-M1 to M4).
``http_method``, ``http_path``, ``http_status``, ``mcp_method``, and ``sdk_logger`` were added in
U6 Code Generation (I-U1-1) for the ``http_request`` and ``sdk_log`` events.
"""

_FIELDS_ATTR = "coursefit_fields"
_EVENT_ATTR = "coursefit_event"
_PAYLOAD_ATTR = "coursefit_payload"


# ------------------------------------------------------------------ request context
@contextlib.contextmanager
def request_context(request_id: str, tool: str | None) -> Iterator[None]:
    """Attach the request ID and tool to every log line and metric in this block (BR-LOG-5)."""
    request_token = _request_id.set(request_id)
    tool_token = _tool.set(tool)
    try:
        yield
    finally:
        _tool.reset(tool_token)
        _request_id.reset(request_token)


def current_tool() -> str | None:
    """The tool of the current request, if any."""
    return _tool.get()


# ------------------------------------------------------------------ filtering
def _frames(tb: TracebackType | None) -> list[str]:
    frames = [
        f"{Path(frame.filename).stem}:{frame.name}:{frame.lineno}"
        for frame in traceback.extract_tb(tb)
    ]
    return [f for f in frames[-_MAX_FRAMES:] if _IDENTIFIER.match(f.split(":", 1)[0])]


def build_payload(record: logging.LogRecord) -> dict[str, Any]:
    """The allow-listed JSON object for one log record. Never includes ``record.msg``."""
    payload: dict[str, Any] = {
        "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
        "level": record.levelname.lower(),
    }
    dropped: list[str] = []
    if _COMPONENT.fullmatch(record.name):
        payload["component"] = record.name
    else:
        dropped.append("component")

    own_event = getattr(record, _EVENT_ATTR, None)
    if own_event is None:
        payload["event"] = "library_log"
    elif isinstance(own_event, str) and _EVENT.fullmatch(own_event):
        payload["event"] = own_event
    else:
        payload["event"] = "invalid_event"
        dropped.append("event")

    fields: dict[str, object] = {}
    request_id = _request_id.get()
    if request_id is not None:
        fields["request_id"] = request_id
    tool = _tool.get()
    if tool is not None:
        fields["tool"] = tool
    raw = getattr(record, _FIELDS_ATTR, None)
    if isinstance(raw, Mapping):
        fields.update(raw)

    for name, value in fields.items():
        check = FIELD_VALIDATORS.get(name) if isinstance(name, str) else None
        cleaned = check(value) if check is not None else None
        if cleaned is None:
            dropped.append(name if isinstance(name, str) and _EVENT.fullmatch(name) else "?")
        else:
            payload[name] = cleaned

    if record.exc_info and record.exc_info[0] is not None:
        payload["exception_type"] = record.exc_info[0].__name__
        payload["exception_frames"] = _frames(record.exc_info[2])
    if dropped:
        payload["dropped_fields"] = sorted(set(dropped))
    return payload


class AllowListFilter(logging.Filter):
    """Replaces every record's content with its allow-listed payload (BR-LOG-1, BR-LOG-2)."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            payload = build_payload(record)
        except Exception:  # never fail a request because of logging (U1-NFR-A4)
            payload = {"level": "error", "event": "log_filter_error"}
        setattr(record, _PAYLOAD_ATTR, payload)
        return True


class JsonFormatter(logging.Formatter):
    """Writes the payload the filter built, as one JSON line."""

    def format(self, record: logging.LogRecord) -> str:
        payload = getattr(record, _PAYLOAD_ATTR, None)
        if not isinstance(payload, dict):
            payload = {"level": "error", "event": "unfiltered_log_record"}
        return json.dumps(payload, separators=(",", ":"), sort_keys=True)


def configure_logging(level: int = logging.INFO, stream: TextIO | None = None) -> None:
    """Install the filtered JSON handler on the root logger, once per instance.

    Removes any handler already on the root logger: the Lambda Python runtime installs its
    own, which would write unfiltered lines (NFR Design section 7). Logs go to standard
    error; standard output carries only EMF metric lines.
    """
    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
    handler = logging.StreamHandler(stream if stream is not None else sys.stderr)
    handler.addFilter(AllowListFilter())
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    root.setLevel(level)
    for name in THIRD_PARTY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)


# ------------------------------------------------------------------ logger
class StructuredLogger:
    """Logs events with allow-listed fields: ``log.info("authz_denied", plan_id=...)``."""

    def __init__(self, component: str) -> None:
        if not _COMPONENT.fullmatch(component):
            raise ValueError("component must be a lowercase dotted identifier")
        self._logger = logging.getLogger(component)

    def _log(
        self, level: int, event: str, exc_info: BaseException | None, fields: dict[str, object]
    ) -> None:
        if not self._logger.isEnabledFor(level):
            return
        self._logger.log(
            level,
            event,
            exc_info=exc_info,
            extra={_EVENT_ATTR: event, _FIELDS_ATTR: fields},
        )

    def debug(self, event: str, **fields: object) -> None:
        self._log(logging.DEBUG, event, None, fields)

    def info(self, event: str, **fields: object) -> None:
        self._log(logging.INFO, event, None, fields)

    def warning(self, event: str, **fields: object) -> None:
        self._log(logging.WARNING, event, None, fields)

    def error(self, event: str, *, exc: BaseException | None = None, **fields: object) -> None:
        self._log(logging.ERROR, event, exc, fields)


def get_logger(component: str) -> StructuredLogger:
    """A logger for ``component`` (for example ``coursefit.access``)."""
    return StructuredLogger(component)
