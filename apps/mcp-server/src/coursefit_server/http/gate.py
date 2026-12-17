"""``HttpGate``: ASGI middleware in front of the SDK app (NFR Design P2, P3, P5).

For every HTTP request, in order:
1. A request ID (the Function URL's, or a random UUID locally).
2. The 256 KB body limit, before any parsing or database work: 413.
3. ``Authorization: Bearer <key>`` only (never the URL or body) through U1's
   ``authenticate``: 401 when unauthenticated, 429 when the address is blocked.
4. The client ID and request ID into context variables for the dispatcher.
5. One ``http_request`` access-log line in ``finally``: method, path, status, MCP method,
   tool, latency and error code. Never the key, address, headers or body.
"""

import asyncio
import json
import time
import uuid
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any, Final

from coursefit_contracts import ErrorCode
from coursefit_platform.access.service import Access
from coursefit_platform.errors import RateLimited, Unauthenticated
from coursefit_platform.observability.logs import get_logger
from coursefit_platform.observability.metrics import emit_metric
from coursefit_platform.tools import TOOL_NAMES
from coursefit_server.context import CLIENT_ID, REQUEST_ID

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

MAX_BODY_BYTES: Final = 256 * 1024
"""NFR-U6-S3."""

REQUEST_ID_EXTENSION: Final = "coursefit.request_id"
SOURCE_IP_EXTENSION: Final = "coursefit.source_ip"

_MCP_METHODS: Final = frozenset(
    {"initialize", "notifications/initialized", "tools/list", "tools/call", "ping"}
)
_HTTP_METHODS: Final = frozenset({"GET", "POST", "DELETE", "OPTIONS"})

_log = get_logger("coursefit.server")


def _jsonrpc_error(code: int, message: str) -> bytes:
    return json.dumps(
        {"jsonrpc": "2.0", "id": None, "error": {"code": code, "message": message}}
    ).encode()


def _parse_rpc(body: bytes) -> tuple[str, str | None]:
    """``(mcp_method, tool)`` from a JSON-RPC body, reduced to fixed sets."""
    try:
        data = json.loads(body) if body else None
    except ValueError:
        return "other", None
    if not isinstance(data, dict):
        return "other", None
    method = data.get("method")
    mcp_method = method if isinstance(method, str) and method in _MCP_METHODS else "other"
    tool = None
    if mcp_method == "tools/call":
        params = data.get("params")
        name = params.get("name") if isinstance(params, dict) else None
        tool = name if isinstance(name, str) and name in TOOL_NAMES else None
    return mcp_method, tool


def _bearer(scope: Scope) -> str | None:
    for name, value in scope.get("headers", []):
        if name.lower() == b"authorization":
            text = value.decode("latin-1").strip()
            if text[:7].lower() == "bearer ":
                return text[7:].strip() or None
            return None
    return None


def _content_length(scope: Scope) -> int | None:
    for name, value in scope.get("headers", []):
        if name.lower() == b"content-length":
            try:
                return int(value)
            except ValueError:
                return None
    return None


class _BodyTooLarge(Exception):
    pass


class HttpGate:
    def __init__(
        self,
        app: ASGIApp,
        access: Access,
        *,
        before_request: Callable[[], Awaitable[None]] | None = None,
        max_body_bytes: int = MAX_BODY_BYTES,
    ) -> None:
        self._app = app
        self._access = access
        self._before = before_request
        self._max = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":  # lifespan (local mode) passes straight through
            await self._app(scope, receive, send)
            return
        started = time.perf_counter()
        extensions = scope.get("extensions") or {}
        request_id = str(extensions.get(REQUEST_ID_EXTENSION) or uuid.uuid4())
        method = str(scope.get("method", "")).upper()
        path = "/mcp" if scope.get("path") == "/mcp" else "other"
        status = 500
        error_code: str | None = None
        mcp_method, tool = "other", None

        async def tracked_send(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = int(message["status"])
            await send(message)

        try:
            try:
                body = await self._read_body(scope, receive)
            except _BodyTooLarge:
                error_code = ErrorCode.INVALID_INPUT.value
                await self._reject(tracked_send, 413, -32600, "Request body too large.")
                return
            mcp_method, tool = _parse_rpc(body)
            if self._before is not None:
                await self._before()
            source_ip = extensions.get(SOURCE_IP_EXTENSION) or (scope.get("client") or (None,))[0]
            try:
                client_id = await self._access.authenticate(_bearer(scope), source_ip)
            except Unauthenticated:
                error_code = ErrorCode.UNAUTHENTICATED.value
                await self._reject(
                    tracked_send, 401, -32001, "Missing or invalid API key.", bearer=True
                )
                return
            except RateLimited:
                error_code = ErrorCode.RATE_LIMITED.value
                await self._reject(tracked_send, 429, -32002, "Too many requests.")
                return
            client_token = CLIENT_ID.set(client_id)
            request_token = REQUEST_ID.set(request_id)
            try:
                await self._app(scope, _replay(body), _generic_errors(tracked_send))
            finally:
                CLIENT_ID.reset(client_token)
                REQUEST_ID.reset(request_token)
        except Exception as exc:
            error_code = ErrorCode.INTERNAL.value
            _log.error("http_internal_error", exc=exc, request_id=request_id)
            if status == 500:
                try:
                    await self._reject(tracked_send, 500, -32603, "Internal error.")
                except Exception:  # noqa: S110 - the response may already have started
                    pass
        finally:
            if error_code is not None:
                emit_metric("tool_error", 1, {"error_code": error_code})
            try:
                fields: dict[str, Any] = {
                    "request_id": request_id,
                    "http_method": method if method in _HTTP_METHODS else "other",
                    "http_path": path,
                    "http_status": status,
                    "mcp_method": mcp_method,
                    "latency_ms": round((time.perf_counter() - started) * 1000, 3),
                }
                if tool is not None:
                    fields["tool"] = tool
                if error_code is not None:
                    fields["error_code"] = error_code
                _log.info("http_request", **fields)
            except Exception:  # noqa: S110 - a logging failure never fails the request (U1-NFR-A4)
                pass

    async def _read_body(self, scope: Scope, receive: Receive) -> bytes:
        declared = _content_length(scope)
        if declared is not None and declared > self._max:
            raise _BodyTooLarge
        chunks: list[bytes] = []
        size = 0
        while True:
            message = await receive()
            if message["type"] != "http.request":
                break
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > self._max:
                raise _BodyTooLarge
            chunks.append(chunk)
            if not message.get("more_body", False):
                break
        return b"".join(chunks)

    @staticmethod
    async def _reject(
        send: Send, status: int, rpc_code: int, message: str, *, bearer: bool = False
    ) -> None:
        body = _jsonrpc_error(rpc_code, message)
        headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
        ]
        if bearer:
            headers.append((b"www-authenticate", b"Bearer"))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})


GENERIC_SDK_ERROR: Final = _jsonrpc_error(-32600, "Invalid request.")


def _generic_errors(send: Send) -> Send:
    """Replace the body of any SDK error response (status >= 400) with a generic JSON-RPC
    error. The SDK's own 400 bodies quote Pydantic text and the rejected input value, which
    must never be echoed (NFR-U6-S6, P6; found by P-U6-1 in Code Generation)."""
    rewriting = False

    async def wrapped(message: Message) -> None:
        nonlocal rewriting
        if message["type"] == "http.response.start" and int(message["status"]) >= 400:
            rewriting = True
            headers = [
                (k, v)
                for k, v in message.get("headers", [])
                if k.lower() not in (b"content-length", b"content-type")
            ]
            headers += [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(GENERIC_SDK_ERROR)).encode()),
            ]
            await send({**message, "headers": headers})
            return
        if rewriting and message["type"] == "http.response.body":
            if not message.get("more_body", False):
                await send({"type": "http.response.body", "body": GENERIC_SDK_ERROR})
            return
        await send(message)

    return wrapped


def _replay(body: bytes) -> Receive:
    """Hand the buffered body to the SDK once; later reads wait, as an open connection does."""
    sent = False
    never = asyncio.Event()

    async def receive() -> Message:
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        await never.wait()
        return {"type": "http.disconnect"}  # pragma: no cover

    return receive
