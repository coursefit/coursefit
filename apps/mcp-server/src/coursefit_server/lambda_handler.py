"""``LambdaAdapter``: Function URL events (payload v2.0, BUFFERED) to ASGI (NFR Design P4).

``coursefit_server.lambda_handler.handler(event, context) -> dict`` (integration handoff).
Every invocation runs on the instance's one loop and calls ``begin_invocation()`` first.
The runtime is built on the first invocation (no I/O at import), so the image imports
cleanly without environment variables.
"""

import base64
from typing import Any

from coursefit_platform import Platform
from coursefit_platform.observability.logs import configure_logging, get_logger
from coursefit_platform.settings import PlatformSettings
from coursefit_server.http.gate import REQUEST_ID_EXTENSION, SOURCE_IP_EXTENSION
from coursefit_server.runtime import (
    LazyServices,
    ServerRuntime,
    build_services,
    run_on_instance_loop,
)
from coursefit_server.settings import ServerSettings
from coursefit_server.tools.registry import ToolServices

_runtime: ServerRuntime | None = None
_log = get_logger("coursefit.server")

GENERIC_500: dict[str, Any] = {
    "statusCode": 500,
    "headers": {"content-type": "application/json"},
    "body": '{"jsonrpc":"2.0","id":null,"error":{"code":-32603,"message":"Internal error."}}',
    "isBase64Encoded": False,
}


def _build_runtime() -> ServerRuntime:
    configure_logging()
    platform = Platform.create(PlatformSettings.from_env())
    settings = ServerSettings.from_env()

    async def factory() -> ToolServices:
        key = await settings.read_openrouter_key()
        return build_services(platform, key, settings.models)

    # The adapter calls begin_invocation itself, so the gate doesn't repeat it.
    return ServerRuntime(
        platform, LazyServices(factory), host="lambda", gate_begins_invocation=False
    )


def event_to_scope(event: dict[str, Any]) -> tuple[dict[str, Any], bytes]:
    context = event.get("requestContext") or {}
    http = context.get("http") or {}
    headers: list[tuple[bytes, bytes]] = [
        (str(k).lower().encode("latin-1"), str(v).encode("latin-1"))
        for k, v in (event.get("headers") or {}).items()
    ]
    cookies = event.get("cookies") or []
    if cookies:
        headers.append((b"cookie", "; ".join(cookies).encode("latin-1")))
    raw_body = event.get("body") or ""
    body = (
        base64.b64decode(raw_body)
        if event.get("isBase64Encoded")
        else str(raw_body).encode("utf-8")
    )
    host = next((v.decode("latin-1") for k, v in headers if k == b"host"), "lambda")
    scope: dict[str, Any] = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": str(http.get("method", "GET")).upper(),
        "scheme": "https",
        "path": event.get("rawPath") or "/",
        "raw_path": str(event.get("rawPath") or "/").encode(),
        "query_string": str(event.get("rawQueryString") or "").encode(),
        "root_path": "",
        "headers": headers,
        "server": (host, 443),
        "client": (http.get("sourceIp") or "0.0.0.0", 0),  # noqa: S104 - an address label, not a bind
        "extensions": {
            REQUEST_ID_EXTENSION: context.get("requestId"),
            SOURCE_IP_EXTENSION: http.get("sourceIp"),
        },
    }
    return scope, body


async def invoke_asgi(app: Any, event: dict[str, Any]) -> dict[str, Any]:
    scope, body = event_to_scope(event)
    sent = False
    status = 500
    out_headers: dict[str, str] = {}
    chunks: list[bytes] = []

    async def receive() -> dict[str, Any]:
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message: dict[str, Any]) -> None:
        nonlocal status
        if message["type"] == "http.response.start":
            status = int(message["status"])
            for k, v in message.get("headers", []):
                out_headers[k.decode("latin-1")] = v.decode("latin-1")
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))

    await app(scope, receive, send)
    payload = b"".join(chunks)
    try:
        return {
            "statusCode": status,
            "headers": out_headers,
            "body": payload.decode("utf-8"),
            "isBase64Encoded": False,
        }
    except UnicodeDecodeError:
        return {
            "statusCode": status,
            "headers": out_headers,
            "body": base64.b64encode(payload).decode(),
            "isBase64Encoded": True,
        }


async def _handle(event: dict[str, Any], runtime: ServerRuntime) -> dict[str, Any]:
    await runtime.start()
    await runtime.platform.begin_invocation()
    return await invoke_asgi(runtime.app, event)


def handle_with(runtime: ServerRuntime, event: dict[str, Any]) -> dict[str, Any]:
    """The adapter on a given runtime (tests); never raises."""
    try:
        return run_on_instance_loop(_handle(event, runtime))
    except Exception as exc:
        _log.error("lambda_adapter_error", exc=exc)
        return dict(GENERIC_500)


def handler(event: dict[str, Any], context: object) -> dict[str, Any]:
    global _runtime
    try:
        if _runtime is None:
            _runtime = _build_runtime()
    except Exception as exc:  # startup fails closed with a generic response
        _log.error("lambda_startup_error", exc=exc)
        return dict(GENERIC_500)
    return handle_with(_runtime, event)
