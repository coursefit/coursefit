"""Per-request values set by ``HttpGate`` and read by the dispatcher (NFR Design P2).

The SDK runs the tool handler in the request's context, so these context variables carry
the authenticated client and the request ID from the gate to the dispatcher.
"""

from contextvars import ContextVar

from coursefit_contracts import ClientId

CLIENT_ID: ContextVar[ClientId | None] = ContextVar("coursefit_client_id", default=None)
REQUEST_ID: ContextVar[str] = ContextVar("coursefit_request_id", default="local")
TOOL_NAME: ContextVar[str | None] = ContextVar("coursefit_tool_name", default=None)
