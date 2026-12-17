"""Error registration for the tool boundary (U6 NFR Design P6).

U1's ``error_boundary`` maps registered exceptions to U0 ``ToolError``s; anything not
registered becomes ``internal``. U6 registers the other units' exceptions once, at import,
with the mappings their READMEs name. Only messages each unit marks as safe are shown.
"""

from typing import Final

from coursefit_contracts import ErrorCode
from coursefit_planning import PlanningInputError
from coursefit_platform.observability.errors import DEFAULT_MESSAGES, register_error
from coursefit_recommend.errors import ModelUnavailable, UnsupportedRequirement
from coursefit_schedule import InfeasibleSelection, InvalidSelection, SelectionNotFound


class InvalidArguments(Exception):
    """Tool arguments failed U0 validation. ``public_message`` names field paths only."""

    def __init__(self, public_message: str) -> None:
        super().__init__("invalid arguments")
        self.public_message = public_message


UNSUPPORTED_REQUIREMENT_MESSAGE: Final = (
    "That requirement isn't supported. Use list_requirements to see the supported ones."
)


def _reason(exc: BaseException) -> str:
    reason = getattr(exc, "reason", "")
    return (
        reason
        if isinstance(reason, str) and reason
        else str(DEFAULT_MESSAGES[ErrorCode.INVALID_INPUT])
    )


def register_tool_errors() -> None:
    """Idempotent: registering a type again replaces its entry."""
    register_error(
        InvalidArguments, ErrorCode.INVALID_INPUT, lambda e: getattr(e, "public_message", "")
    )
    register_error(
        PlanningInputError, ErrorCode.INVALID_INPUT, lambda e: getattr(e, "public_message", "")
    )
    register_error(InfeasibleSelection, ErrorCode.INFEASIBLE_SELECTION, _reason)
    register_error(InvalidSelection, ErrorCode.INVALID_INPUT, _reason)
    register_error(SelectionNotFound, ErrorCode.NOT_FOUND, _reason)
    register_error(
        ModelUnavailable,
        ErrorCode.MODEL_UNAVAILABLE,
        DEFAULT_MESSAGES[ErrorCode.MODEL_UNAVAILABLE],
    )
    register_error(UnsupportedRequirement, ErrorCode.INVALID_INPUT, UNSUPPORTED_REQUIREMENT_MESSAGE)


register_tool_errors()
