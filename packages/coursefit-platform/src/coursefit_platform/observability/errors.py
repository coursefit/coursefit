"""The error boundary: every exception becomes a U0 ``ToolError`` (BR-ERR-1 to BR-ERR-6).

U1 can't import U3 or U4, so other units' exceptions are mapped through a registry that
U6 fills at startup with ``register_error`` (BR-ERR-4). Anything unmapped becomes
``internal`` with a fixed message. Nothing an exception says ever reaches the caller,
except a registered ``public_message`` and validation field paths without input values.
"""

import functools
import time
from collections.abc import Awaitable, Callable
from typing import Final, ParamSpec, TypeVar

from pydantic import ValidationError

from coursefit_contracts import ErrorCode, ToolError
from coursefit_platform.errors import (
    NotFound,
    PlanLimitReached,
    RateLimited,
    Unauthenticated,
    VersionConflict,
)
from coursefit_platform.observability.logs import current_tool, get_logger
from coursefit_platform.observability.metrics import emit_metric

P = ParamSpec("P")
T = TypeVar("T")

MessageSource = str | Callable[[BaseException], str]

INTERNAL_MESSAGE: Final = "Something went wrong. Please try again."

DEFAULT_MESSAGES: Final[dict[ErrorCode, str]] = {
    ErrorCode.UNAUTHENTICATED: "Missing or invalid API key.",
    ErrorCode.RATE_LIMITED: "Too many requests. Please wait a moment and try again.",
    ErrorCode.NOT_FOUND: "Not found.",
    ErrorCode.INVALID_INPUT: "The request was not valid.",
    ErrorCode.INFEASIBLE_SELECTION: "That selection doesn't fit the plan.",
    ErrorCode.MODEL_UNAVAILABLE: "The recommendation model is unavailable. Please try again later.",
    ErrorCode.INTERNAL: INTERNAL_MESSAGE,
}
"""Used when a registered message can't be built or isn't valid ``ToolError`` text."""

MAX_MESSAGE_LENGTH: Final = 300
"""U0's ``ToolError.message`` is ``LineText`` (at most 300 characters)."""

MAX_VALIDATION_ERRORS: Final = 5

_registry: dict[type[BaseException], tuple[ErrorCode, MessageSource]] = {}
_log = get_logger("coursefit.errors")


def register_error(exc_type: type[BaseException], code: ErrorCode, message: MessageSource) -> None:
    """Map ``exc_type`` (and its subclasses) to ``code`` and a fixed or derived message.

    A callable message receives the exception, for example ``lambda e: e.public_message``.
    """
    _registry[exc_type] = (code, message)


def _register_defaults() -> None:
    register_error(
        Unauthenticated, ErrorCode.UNAUTHENTICATED, DEFAULT_MESSAGES[ErrorCode.UNAUTHENTICATED]
    )
    register_error(RateLimited, ErrorCode.RATE_LIMITED, DEFAULT_MESSAGES[ErrorCode.RATE_LIMITED])
    register_error(NotFound, ErrorCode.NOT_FOUND, DEFAULT_MESSAGES[ErrorCode.NOT_FOUND])
    register_error(
        PlanLimitReached,
        ErrorCode.INVALID_INPUT,
        "You already have 20 plans. End one with end_plan before starting another.",
    )
    register_error(
        VersionConflict,
        ErrorCode.INVALID_INPUT,
        "This plan was changed by another request. Please try again.",
    )


_register_defaults()


def _lookup(exc: BaseException) -> tuple[ErrorCode, MessageSource] | None:
    for cls in type(exc).__mro__:
        entry = _registry.get(cls)
        if entry is not None:
            return entry
    return None


def _path(loc: tuple[int | str, ...]) -> str:
    out = ""
    for part in loc:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            out += f".{part}" if out else str(part)
    return out or "input"


def validation_message(error: ValidationError) -> str:
    """``path: reason`` for up to five errors, never the rejected value (BR-ERR-3)."""
    parts: list[str] = []
    for item in error.errors(include_url=False, include_input=False, include_context=False)[
        :MAX_VALIDATION_ERRORS
    ]:
        reason = " ".join(str(item.get("msg", "invalid")).split())
        parts.append(f"{_path(tuple(item.get('loc', ())))}: {reason}"[:200])
    message = "; ".join(parts) or DEFAULT_MESSAGES[ErrorCode.INVALID_INPUT]
    return message[:MAX_MESSAGE_LENGTH]


def _safe_tool_error(code: ErrorCode, message: str) -> ToolError:
    try:
        return ToolError(code=code, message=message[:MAX_MESSAGE_LENGTH])
    except ValidationError:
        return ToolError(code=code, message=DEFAULT_MESSAGES[code])


def to_tool_error(exc: BaseException) -> ToolError:
    """Map one exception to a ``ToolError``. Never raises."""
    if isinstance(exc, ValidationError):
        return _safe_tool_error(ErrorCode.INVALID_INPUT, validation_message(exc))
    entry = _lookup(exc)
    if entry is None:
        return ToolError(code=ErrorCode.INTERNAL, message=INTERNAL_MESSAGE)
    code, source = entry
    if isinstance(source, str):
        return _safe_tool_error(code, source)
    try:
        return _safe_tool_error(code, source(exc))
    except Exception:
        return ToolError(code=code, message=DEFAULT_MESSAGES[code])


def error_boundary(fn: Callable[P, Awaitable[T]]) -> Callable[P, Awaitable[T | ToolError]]:
    """Wrap an async tool function so it returns its result, or a ``ToolError`` on any error.

    Fail closed (BR-ERR-6): nothing is retried and no partial result is returned. Logs
    ``tool_error`` (``internal`` at error level, with exception type and frames only) and
    emits ``tool_error`` and ``tool_latency_ms``.
    """

    @functools.wraps(fn)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T | ToolError:
        started = time.perf_counter()
        try:
            return await fn(*args, **kwargs)
        except Exception as exc:
            tool_error = to_tool_error(exc)
            if tool_error.code is ErrorCode.INTERNAL:
                _log.error("tool_error", exc=exc, error_code=tool_error.code.value)
            else:
                _log.info("tool_error", error_code=tool_error.code.value)
            dims = {"error_code": tool_error.code.value}
            emit_metric("tool_error", 1, dims)
            return tool_error
        finally:
            latency = (time.perf_counter() - started) * 1000
            if current_tool() is not None:
                emit_metric("tool_latency_ms", round(latency, 3))

    return wrapper
