"""``build_app``: the SDK's low-level ``Server`` behind ``HttpGate`` (NFR Design P1–P3).

Stateless Streamable HTTP with JSON responses at ``/mcp``, the SDK's own body limit as a
second guard, and our dispatcher for ``tools/list`` and ``tools/call``.
"""

from collections.abc import Awaitable, Callable
from typing import Final

from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager

from coursefit_platform.access.service import Access
from coursefit_server.http.gate import MAX_BODY_BYTES, HttpGate
from coursefit_server.tools.dispatch import ToolDispatcher

SERVER_NAME: Final = "coursefit"
SERVER_VERSION: Final = "0.1.0"
INSTRUCTIONS: Final = (
    "CourseFit recommends Cornell Spring 2027 courses. Start with start_plan (or list_plans "
    "to resume), send the student's busy times with set_busy_blocks (times only, never event "
    "details), then pass the student's own words to say. Show CourseFit's question or "
    "shortlist to the student as it is, including reasons and assumptions."
)


def build_app(
    dispatcher: ToolDispatcher,
    access: Access,
    *,
    host: str = "127.0.0.1",
    before_request: Callable[[], Awaitable[None]] | None = None,
) -> tuple[HttpGate, StreamableHTTPSessionManager]:
    """``host`` only decides DNS-rebinding protection: on for 127.0.0.1 (local mode)."""
    server: Server[object] = Server(
        SERVER_NAME,
        version=SERVER_VERSION,
        instructions=INSTRUCTIONS,
        on_list_tools=dispatcher.on_list_tools,
        on_call_tool=dispatcher.on_call_tool,
    )
    starlette = server.streamable_http_app(
        streamable_http_path="/mcp",
        json_response=True,
        stateless_http=True,
        max_request_body_size=MAX_BODY_BYTES,
        host=host,
    )
    gate = HttpGate(starlette, access, before_request=before_request)
    return gate, server.session_manager
