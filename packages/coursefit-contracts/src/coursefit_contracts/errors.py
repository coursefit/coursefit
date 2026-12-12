"""The one error shape every MCP tool returns (Functional Design Q14; BR-OUT-3, NFR-2.9)."""

from enum import StrEnum

from coursefit_contracts._base import ContractModel, LineText


class ErrorCode(StrEnum):
    """Tool error codes (component-methods.md, C1)."""

    UNAUTHENTICATED = "unauthenticated"
    RATE_LIMITED = "rate_limited"
    NOT_FOUND = "not_found"
    """Also returned for plans the caller does not own, so existence is never revealed."""
    INVALID_INPUT = "invalid_input"
    INFEASIBLE_SELECTION = "infeasible_selection"
    MODEL_UNAVAILABLE = "model_unavailable"
    INTERNAL = "internal"


class ToolError(ContractModel):
    """A generic error: a code and a short message with no internal details.

    U6 must never copy a Pydantic ValidationError message into ``message``, because it can
    echo the rejected input (NFR-U0-S4).
    """

    code: ErrorCode
    message: LineText
