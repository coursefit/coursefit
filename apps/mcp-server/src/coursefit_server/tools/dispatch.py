"""``on_list_tools`` and ``on_call_tool`` for the SDK's low-level ``Server`` (NFR Design P1).

Fixed order for ``tools/call``, inside U1's ``request_context`` and ``error_boundary``:
look up → rate limit → validate the U0 input → plan ownership → deadline (model tools) →
one U5 call. Success and ``ToolError`` share one result shape: JSON in ``structuredContent``
and the same JSON as the one text item; ``isError`` marks a ``ToolError``. The dispatcher
never raises to the SDK.
"""

import json
import time
from collections.abc import Awaitable, Callable
from typing import Any, Final

import mcp_types as types
from pydantic import ValidationError
from pydantic_core import to_jsonable_python

from coursefit_contracts import ToolError
from coursefit_platform.access.service import Access
from coursefit_platform.errors import Unauthenticated
from coursefit_platform.observability.errors import error_boundary
from coursefit_platform.observability.logs import request_context
from coursefit_server.context import CLIENT_ID, REQUEST_ID
from coursefit_server.errors import InvalidArguments
from coursefit_server.tools.registry import TOOLS, TOOLS_BY_NAME, ToolServices, ToolSpec

TOOL_DEADLINE_S: Final = 55.0
"""NFR-U6-P1: taken when the tool call starts; U5 keeps 3 s of it for the save."""

MAX_FIELD_PATHS: Final = 5
MAX_MESSAGE: Final = 300

ServicesProvider = Callable[[], Awaitable[ToolServices]]


def _field_path(loc: tuple[int | str, ...]) -> str:
    out = ""
    for part in loc:
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out or "arguments"


def invalid_arguments_message(error: ValidationError) -> str:
    """``Invalid arguments: a, b[0].c`` — field paths only, never values (P1 step 3)."""
    paths: list[str] = []
    for item in error.errors(include_url=False, include_input=False, include_context=False):
        path = _field_path(tuple(item.get("loc", ())))
        if path not in paths:
            paths.append(path)
        if len(paths) == MAX_FIELD_PATHS:
            break
    return f"Invalid arguments: {', '.join(paths)}"[:MAX_MESSAGE]


def encode(value: object, *, is_error: bool) -> types.CallToolResult:
    """U0 result (or ``ToolError``) as JSON; a list becomes ``{"items": [...]}`` (MCP needs an object)."""
    data: Any = to_jsonable_python(value)
    if not isinstance(data, dict):
        data = {"items": data}
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=text)],
        structured_content=data,
        is_error=is_error,
    )


def tool_definitions() -> list[types.Tool]:
    return [
        types.Tool(
            name=spec.name,
            description=spec.description,
            input_schema=spec.input_model.model_json_schema(),
        )
        for spec in TOOLS
    ]


class ToolDispatcher:
    def __init__(
        self,
        access: Access,
        services: ServicesProvider,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._access = access
        self._services = services
        self._clock = clock
        self._definitions = tool_definitions()

    async def on_list_tools(
        self, _ctx: object, _params: types.PaginatedRequestParams | None
    ) -> types.ListToolsResult:
        return types.ListToolsResult(tools=self._definitions)

    async def on_call_tool(
        self, _ctx: object, params: types.CallToolRequestParams
    ) -> types.CallToolResult:
        spec = TOOLS_BY_NAME.get(params.name)
        arguments: dict[str, Any] = dict(params.arguments or {})
        with request_context(REQUEST_ID.get(), spec.name if spec else None):
            result = await self._run(spec, arguments)
        return encode(result, is_error=isinstance(result, ToolError))

    @error_boundary
    async def _run(self, spec: ToolSpec | None, arguments: dict[str, Any]) -> object:
        started = self._clock()  # the deadline counts from the start of the call
        if spec is None:
            raise InvalidArguments("Unknown tool.")
        client_id = CLIENT_ID.get()
        if client_id is None:  # HttpGate always sets it; fail closed if not
            raise Unauthenticated
        await self._access.check_rate_limit(client_id, spec.name)
        try:
            request = spec.input_model.model_validate(arguments)
        except ValidationError as error:
            raise InvalidArguments(invalid_arguments_message(error)) from None
        if spec.needs_plan:
            plan_id = request.plan_id  # type: ignore[attr-defined]  # needs_plan tools all have it
            await self._access.require_plan_owner(client_id, plan_id)
        deadline = started + TOOL_DEADLINE_S
        services = await self._services()
        return await spec.call(services, client_id, request, deadline)
