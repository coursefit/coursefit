"""Step 12: ``AdminTransport`` and the refresh starter (NFR S2, R1, R2, M3; FD E19, E20).

Without AWS: botocore's ``Stubber`` for responses and service errors, small fake clients for
SDK-side errors, and a local HTTP server (the ``lambda`` endpoint pointed at 127.0.0.1) to
count how many requests each client really sends. No credentials: placeholders only.
"""

import asyncio
import io
import json
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from uuid import uuid4

import boto3
import pytest
from botocore.exceptions import (
    ClientError,
    ConnectTimeoutError,
    EndpointConnectionError,
    NoCredentialsError,
    NoRegionError,
    ProfileNotFound,
    ReadTimeoutError,
    TokenRetrievalError,
)
from botocore.response import StreamingBody
from botocore.stub import Stubber

from coursefit_admin.errors import AdminError
from coursefit_admin.events import AdminResponse, IssueEvent, ListEvent, RevokeEvent
from coursefit_admin.lambda_handler import AdminRuntime
from coursefit_admin.transport import (
    Boto3RefreshStarter,
    Boto3Transport,
    InProcessTransport,
    aws_error,
    in_daemon_thread,
    lambda_client,
    log_group,
)
from coursefit_platform.platform import Platform
from coursefit_platform.testing import FakeAccess, InMemoryPlanRepository

FUNCTION = "coursefit-admin"
ACCOUNT = "123456789012"  # an example account ID, never a real one
ISSUE = IssueEvent(command="keys.issue", label="alice")
LIST = ListEvent(command="keys.list")


def stubbed_client() -> Any:
    return boto3.session.Session(
        region_name="us-east-1",
        aws_access_key_id="placeholder",
        aws_secret_access_key="placeholder",  # noqa: S106 - not a secret
    ).client("lambda")


class Factory:
    """A client factory that records the ``retries`` flag of every client it builds."""

    def __init__(self, client: Any) -> None:
        self.client = client
        self.built: list[bool] = []

    def __call__(self, *, retries: bool) -> Any:
        self.built.append(retries)
        return self.client


def body(payload: dict[str, object]) -> StreamingBody:
    raw = json.dumps(payload).encode()
    return StreamingBody(io.BytesIO(raw), len(raw))


def service_error(code: str, status: int) -> ClientError:
    response: Any = {
        "Error": {"Code": code, "Message": f"arn:aws:iam::{ACCOUNT}:user/MARKER is not ok"},
        "ResponseMetadata": {"HTTPStatusCode": status},
    }
    return ClientError(response, "Invoke")


def run(coro: Any) -> Any:
    return asyncio.run(coro)


# ------------------------------------------------------------------ in-process (NFR M3)
def test_in_process_transport_round_trips_through_json() -> None:
    platform = Platform.for_tests(plans=InMemoryPlanRepository(), access=FakeAccess())
    transport = InProcessTransport(AdminRuntime(platform))
    issued = run(transport.invoke(ISSUE))
    assert issued.ok
    listed = run(transport.invoke(LIST))
    assert listed.ok and isinstance(listed.result, list) and len(listed.result) == 1


# ------------------------------------------------------------------ boto3, with Stubber
def test_issue_invokes_once_with_the_no_retry_client() -> None:
    client = stubbed_client()
    factory = Factory(client)
    payload = AdminResponse.failure("not_found", "client x").payload()
    with Stubber(client) as stub:
        stub.add_response(
            "invoke",
            {"StatusCode": 200, "Payload": body(payload)},
            {
                "FunctionName": FUNCTION,
                "InvocationType": "RequestResponse",
                "Payload": ISSUE.model_dump_json().encode(),
            },
        )
        response = run(Boto3Transport(FUNCTION, client_factory=factory).invoke(ISSUE))
        stub.assert_no_pending_responses()
    assert response == AdminResponse.failure("not_found", "client x")
    assert factory.built == [False]  # keys.issue: retries off (NFR S2)


def test_revoke_and_list_use_the_retrying_client() -> None:
    client = stubbed_client()
    factory = Factory(client)
    transport = Boto3Transport(FUNCTION, client_factory=factory)
    revoke = RevokeEvent(command="keys.revoke", client_id=uuid4())
    ok = AdminResponse.success([]).payload()
    with Stubber(client) as stub:
        stub.add_response("invoke", {"StatusCode": 200, "Payload": body(ok)})
        stub.add_response("invoke", {"StatusCode": 200, "Payload": body(ok)})
        run(transport.invoke(LIST))
        run(transport.invoke(revoke))
        stub.assert_no_pending_responses()
    assert factory.built == [True]  # one retrying client, reused


def test_e19_function_error_is_admin_unavailable() -> None:
    client = stubbed_client()
    with Stubber(client) as stub:
        stub.add_response(
            "invoke",
            {
                "StatusCode": 200,
                "FunctionError": "Unhandled",
                "Payload": body({"errorMessage": "Task timed out after 60.00 seconds"}),
            },
        )
        with pytest.raises(AdminError) as raised:
            run(Boto3Transport(FUNCTION, client_factory=Factory(client)).invoke(ISSUE))
    assert raised.value.code == "admin_unavailable"
    assert raised.value.message == ""


def test_a_response_that_does_not_parse_is_admin_unavailable() -> None:
    client = stubbed_client()
    with Stubber(client) as stub:
        stub.add_response("invoke", {"StatusCode": 200, "Payload": body({"ok": True})})
        with pytest.raises(AdminError) as raised:
            run(Boto3Transport(FUNCTION, client_factory=Factory(client)).invoke(LIST))
    assert raised.value.code == "admin_unavailable"


@pytest.mark.parametrize(
    ("code", "status", "expected"),
    [
        ("ExpiredTokenException", 403, ("aws_unavailable", "ExpiredTokenException")),  # E20
        ("UnrecognizedClientException", 403, ("aws_unavailable", "UnrecognizedClientException")),
        ("AccessDeniedException", 403, ("aws_access_denied", "AccessDeniedException")),
        ("ResourceNotFoundException", 404, ("aws_unavailable", "ResourceNotFoundException")),
        ("TooManyRequestsException", 429, ("aws_unavailable", "TooManyRequestsException")),
        ("ServiceException", 500, ("admin_unavailable", "")),
        ("EC2ThrottledException", 502, ("admin_unavailable", "")),
    ],
)
def test_service_errors_name_the_aws_code_only(
    code: str, status: int, expected: tuple[str, str]
) -> None:
    client = stubbed_client()
    with Stubber(client) as stub:
        stub.add_client_error(
            "invoke",
            service_error_code=code,
            service_message=f"arn:aws:iam::{ACCOUNT}:user/MARKER",
            http_status_code=status,
        )
        with pytest.raises(AdminError) as raised:
            run(Boto3Transport(FUNCTION, client_factory=Factory(client)).invoke(LIST))
    assert (raised.value.code, raised.value.message) == expected
    assert ACCOUNT not in raised.value.line()
    assert "MARKER" not in raised.value.line()


# ------------------------------------------------------------------ SDK-side errors
class RaisingClient:
    def __init__(self, error: Exception) -> None:
        self.error = error

    def invoke(self, **_: Any) -> Any:
        raise self.error


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (NoCredentialsError(), ("aws_unavailable", "NoCredentials")),
        (
            TokenRetrievalError(provider="sso", error_msg="MARKER"),
            ("aws_unavailable", "TokenRetrievalError"),
        ),
        (
            EndpointConnectionError(endpoint_url="https://MARKER"),
            ("aws_unavailable", "EndpointConnectionError"),
        ),
        (
            ConnectTimeoutError(endpoint_url="https://MARKER"),
            ("aws_unavailable", "ConnectTimeoutError"),
        ),
        (ReadTimeoutError(endpoint_url="https://MARKER"), ("admin_unavailable", "")),
        (
            NoRegionError(),
            ("not_configured", "set AWS_DEFAULT_REGION, or use a profile with a region"),
        ),
        (
            ProfileNotFound(profile="MARKER"),
            ("not_configured", "AWS_PROFILE names a profile that doesn't exist"),
        ),
    ],
)
def test_sdk_errors(error: Exception, expected: tuple[str, str]) -> None:
    transport = Boto3Transport(FUNCTION, client_factory=Factory(RaisingClient(error)))
    with pytest.raises(AdminError) as raised:
        run(transport.invoke(ISSUE))
    assert (raised.value.code, raised.value.message) == expected
    assert "MARKER" not in raised.value.line()


def test_a_bad_aws_code_is_reported_as_unknown() -> None:
    error = aws_error(service_error("Bad code\x1b[31m", 400))
    assert (error.code, error.message) == ("aws_unavailable", "Unknown")


def test_non_aws_exceptions_are_not_swallowed() -> None:
    with pytest.raises(ZeroDivisionError):
        aws_error(ZeroDivisionError())


# ------------------------------------------------------------------ NFR S2: retries, for real
class AlwaysFails(BaseHTTPRequestHandler):
    hits = 0

    def do_POST(self) -> None:  # noqa: N802 - http.server's name
        type(self).hits += 1
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        raw = json.dumps({"Type": "Service", "message": "busy"}).encode()
        self.send_response(500)
        self.send_header("x-amzn-ErrorType", "ServiceException")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_: Any) -> None:
        pass


@pytest.fixture
def failing_endpoint(monkeypatch: pytest.MonkeyPatch) -> Iterator[type[AlwaysFails]]:
    """Point the operator's ``lambda`` endpoint at a local server that always answers 500.

    The environment also asks for 2 attempts (``AWS_MAX_ATTEMPTS``), to prove the
    ``keys.issue`` client's own setting wins.
    """
    server = ThreadingHTTPServer(("127.0.0.1", 0), AlwaysFails)
    AlwaysFails.hits = 0
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    for name in ("AWS_PROFILE", "AWS_DEFAULT_PROFILE", "AWS_SESSION_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AWS_CONFIG_FILE", "/dev/null")
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", "/dev/null")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "placeholder")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "placeholder")
    monkeypatch.setenv("AWS_ENDPOINT_URL_LAMBDA", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("AWS_RETRY_MODE", "standard")
    monkeypatch.setenv("AWS_MAX_ATTEMPTS", "2")
    yield AlwaysFails
    server.shutdown()


def test_issue_sends_exactly_one_request_and_list_retries(
    failing_endpoint: type[AlwaysFails],
) -> None:
    with pytest.raises(AdminError) as raised:
        run(Boto3Transport(FUNCTION).invoke(ISSUE))
    assert raised.value.code == "admin_unavailable"
    assert failing_endpoint.hits == 1  # NFR S2: no retry, even with AWS_MAX_ATTEMPTS=2

    failing_endpoint.hits = 0
    with pytest.raises(AdminError):
        run(Boto3Transport(FUNCTION).invoke(LIST))
    assert failing_endpoint.hits == 2  # idempotent: the SDK's retries stay on


def test_client_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    config: Any = lambda_client(retries=False).meta.config  # the stubs omit these attributes
    assert config.retries["total_max_attempts"] == 1
    assert config.read_timeout == 75
    assert config.connect_timeout == 10


# ------------------------------------------------------------------ Ctrl-C does not wait
def test_cancelling_stops_waiting_for_the_sdk_at_once() -> None:
    release = threading.Event()

    async def scenario() -> float:
        task = asyncio.create_task(in_daemon_thread(lambda: release.wait(30)))
        await asyncio.sleep(0.05)
        started = time.monotonic()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        return time.monotonic() - started

    try:
        assert run(scenario()) < 1.0
    finally:
        release.set()


# ------------------------------------------------------------------ refresh starter (A6)
def test_refresh_is_one_event_invoke_without_retry() -> None:
    client = stubbed_client()
    factory = Factory(client)
    function = f"arn:aws:lambda:us-east-1:{ACCOUNT}:function:coursefit-roster-refresh"
    with Stubber(client) as stub:
        stub.add_response(
            "invoke",
            {
                "StatusCode": 202,
                "ResponseMetadata": {"RequestId": "abc-123", "HTTPStatusCode": 202},
            },
            {"FunctionName": function, "InvocationType": "Event", "Payload": b'{"term": "SP27"}'},
        )
        started = run(Boto3RefreshStarter(function, client_factory=factory).start("SP27"))
        stub.assert_no_pending_responses()
    assert started.log_group == "/aws/lambda/coursefit-roster-refresh"
    assert started.request_id == "abc-123"
    assert factory.built == [False]


def test_refresh_not_accepted_is_admin_unavailable() -> None:
    client = stubbed_client()
    with Stubber(client) as stub:
        stub.add_response("invoke", {"StatusCode": 200})
        with pytest.raises(AdminError) as raised:
            run(Boto3RefreshStarter("refresh", client_factory=Factory(client)).start("SP27"))
    assert raised.value.code == "admin_unavailable"


@pytest.mark.parametrize(
    ("function", "group"),
    [
        ("coursefit-roster-refresh", "/aws/lambda/coursefit-roster-refresh"),
        ("coursefit-roster-refresh:live", "/aws/lambda/coursefit-roster-refresh"),
        (f"{ACCOUNT}:function:refresh", "/aws/lambda/refresh"),
        (f"arn:aws:lambda:eu-west-1:{ACCOUNT}:function:refresh:7", "/aws/lambda/refresh"),
    ],
)
def test_log_group_never_includes_the_account(function: str, group: str) -> None:
    assert log_group(function) == group


def test_log_group_refuses_a_value_that_is_not_a_name() -> None:
    with pytest.raises(AdminError) as raised:
        log_group("../../MARKER")
    assert raised.value.code == "not_configured"
    assert "MARKER" not in raised.value.line()
