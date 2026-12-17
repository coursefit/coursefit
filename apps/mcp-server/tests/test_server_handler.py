"""Step 12: HttpGate and the Lambda adapter with synthetic Function URL events.

No key, a bad key, a blocked address; 256 KB + 1 and the largest valid set_busy_blocks;
malformed JSON and a base64 body; several invocations on one loop; and log redaction
(no key, address, body or message text in captured logs). U6 NFR Design §3.
"""

import base64
import json
from datetime import datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from u1_support import captured_logs
from u6_support import KEY_A, in_memory_harness

from coursefit_contracts import DatedBlock, SetBusyBlocksInput, WeeklyBlock
from coursefit_contracts.values import Weekday
from coursefit_platform.errors import RateLimited
from coursefit_server.http.gate import MAX_BODY_BYTES
from coursefit_server.lambda_handler import handle_with

SOURCE_IP = "203.0.113.77"
HEADERS = {
    "host": "abc.lambda-url.us-east-1.on.aws",
    "content-type": "application/json",
    "accept": "application/json, text/event-stream",
    "mcp-protocol-version": "2025-06-18",
}


def event(body: str | bytes, *, key: str | None = KEY_A, b64: bool = False) -> dict[str, Any]:
    headers = dict(HEADERS)
    if key is not None:
        headers["authorization"] = f"Bearer {key}"
    raw = body.encode() if isinstance(body, str) else body
    return {
        "version": "2.0",
        "rawPath": "/mcp",
        "rawQueryString": "",
        "headers": headers,
        "requestContext": {
            "requestId": "req-123",
            "http": {"method": "POST", "sourceIp": SOURCE_IP, "path": "/mcp"},
        },
        "body": base64.b64encode(raw).decode() if b64 else raw.decode("utf-8", "replace"),
        "isBase64Encoded": b64,
    }


def rpc(method: str, params: dict[str, Any] | None = None, ident: int = 1) -> str:
    return json.dumps({"jsonrpc": "2.0", "id": ident, "method": method, "params": params or {}})


INITIALIZE = rpc(
    "initialize",
    {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "0"},
    },
)


@pytest.fixture
def harness() -> Any:
    return in_memory_harness(host="lambda")  # as on Lambda: no DNS-rebinding check


def call(h: Any, ev: dict[str, Any]) -> dict[str, Any]:
    return handle_with(h.runtime, ev)


def test_initialize_and_list_on_one_loop(harness: Any) -> None:
    for _ in range(3):  # three invocations, one loop, one session manager start
        first = call(harness, event(INITIALIZE))
        assert first["statusCode"] == 200
        listed = call(harness, event(rpc("tools/list", ident=2)))
        assert listed["statusCode"] == 200
        assert len(json.loads(listed["body"])["result"]["tools"]) == 12


def test_tool_call_through_lambda(harness: Any) -> None:
    body = rpc("tools/call", {"name": "list_plans", "arguments": {}}, ident=3)
    response = call(harness, event(body))
    assert response["statusCode"] == 200
    result = json.loads(response["body"])["result"]
    assert result["isError"] is False and result["structuredContent"] == {"items": []}


@pytest.mark.parametrize("key", [None, "cf_wrong_key"])
def test_missing_or_bad_key_is_401(harness: Any, key: str | None) -> None:
    response = call(harness, event(INITIALIZE, key=key))
    assert response["statusCode"] == 401
    assert response["headers"]["www-authenticate"] == "Bearer"
    assert "jsonrpc" in json.loads(response["body"])


def test_blocked_address_is_429(harness: Any) -> None:
    async def blocked(token: str | None, source_ip: str | None) -> Any:
        assert source_ip == SOURCE_IP
        raise RateLimited("auth_failures")

    harness.access.authenticate = blocked
    assert call(harness, event(INITIALIZE))["statusCode"] == 429


def test_body_over_256_kb_is_413_before_auth(harness: Any) -> None:
    calls: list[str] = []
    original = harness.access.authenticate

    async def counting(token: str | None, source_ip: str | None) -> Any:
        calls.append("auth")
        return await original(token, source_ip)

    harness.access.authenticate = counting
    big = "x" * (MAX_BODY_BYTES + 1)
    assert call(harness, event(big))["statusCode"] == 413
    assert calls == []


def test_largest_valid_set_busy_blocks_fits(harness: Any) -> None:
    weekly = [
        WeeklyBlock(day=Weekday.MO, start=time(8, 0), end=time(8, 30)).model_dump(mode="json")
    ] * 100
    first = datetime(2027, 1, 25, 8, 0, tzinfo=ZoneInfo("America/New_York"))
    dated = [
        DatedBlock(
            start=first + timedelta(days=i % 100), end=first + timedelta(days=i % 100, minutes=30)
        ).model_dump(mode="json")
        for i in range(300)
    ]
    args = {"plan_id": "00000000-0000-4000-8000-000000000001", "weekly": weekly, "dated": dated}
    SetBusyBlocksInput.model_validate(args)  # the largest valid call
    body = rpc("tools/call", {"name": "set_busy_blocks", "arguments": args}, ident=4)
    assert len(body.encode()) <= MAX_BODY_BYTES
    response = call(harness, event(body))
    assert response["statusCode"] == 200  # reaches the tool (not_found: no such plan)
    assert json.loads(response["body"])["result"]["structuredContent"]["code"] == "not_found"


def test_malformed_json_and_base64_body(harness: Any) -> None:
    bad = call(harness, event("{not json"))
    assert 400 <= bad["statusCode"] < 500
    assert "Traceback" not in bad["body"]
    encoded = call(harness, event(INITIALIZE, b64=True))
    assert encoded["statusCode"] == 200


def test_logs_never_hold_key_address_or_text(harness: Any) -> None:
    secret = "Private message about my health"  # noqa: S105 - test text
    with captured_logs() as logs:
        call(harness, event(INITIALIZE))
        call(
            harness,
            event(
                rpc(
                    "tools/call",
                    {"name": "say", "arguments": {"plan_id": "bad", "message": secret}},
                )
            ),
        )
        call(harness, event(INITIALIZE, key="cf_wrong_key"))
    text = json.dumps(logs.lines)
    for forbidden in (KEY_A, "cf_wrong_key", SOURCE_IP, secret):
        assert forbidden not in text
    access = [line for line in logs.lines if line.get("event") == "http_request"]
    assert len(access) == 3
    assert {line["http_status"] for line in access} >= {200, 401}
    assert all(line["http_path"] == "/mcp" and line["request_id"] == "req-123" for line in access)
    assert access[1].get("tool") == "say" and access[1]["mcp_method"] == "tools/call"


def test_local_mode_rejects_a_foreign_host() -> None:
    """Local mode keeps the SDK's DNS-rebinding protection on (NFR Design P7)."""
    local = in_memory_harness()  # host 127.0.0.1
    assert call(local, event(INITIALIZE))["statusCode"] == 421
