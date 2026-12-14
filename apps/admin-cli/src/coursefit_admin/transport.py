"""How AWS-mode commands reach the Lambdas (NFR A1, A6, S2, R1, R2, M3).

- ``AdminTransport.invoke(event) -> AdminResponse``: the ``keys`` commands. Two
  implementations: ``InProcessTransport`` calls the handler directly (tests, NFR M3) and
  ``Boto3Transport`` invokes the ``coursefit-admin`` function (``RequestResponse``).
- ``RefreshStarter.start(term) -> StartedRefresh``: ``roster snapshot`` in AWS mode, an
  ``Event`` (asynchronous) invoke of the roster-refresh function.

The boto3 calls use the operator's own credential chain (``AWS_PROFILE``, SSO). They never
read ``COURSEFIT_DB_SECRET_ARN`` and never connect to the database.

**No retry where a retry could do something twice** (NFR S2, corrected in Step 12): the
``keys.issue`` invoke and the refresh start use ``total_max_attempts=1``. ``keys revoke`` and
``keys list`` are idempotent and keep the SDK's default retries.

Every AWS failure becomes an ``AdminError`` whose message holds only the AWS error code
(FD §7): never the exception text, which can hold the caller's ARN and account ID.
"""

import asyncio
import json
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final, Protocol, TypeVar

from pydantic import ValidationError

from coursefit_admin.errors import AdminError
from coursefit_admin.events import AdminResponse, Event, IssueEvent

if TYPE_CHECKING:
    from mypy_boto3_lambda.client import LambdaClient

    from coursefit_admin.lambda_handler import AdminRuntime

T = TypeVar("T")

# The admin function's timeout is 1 minute (NFR A1 to A5): wait past it, so the CLI never
# gives up while the function may still be running.
READ_TIMEOUT_SECONDS: Final = 75
CONNECT_TIMEOUT_SECONDS: Final = 10

ACCESS_DENIED: Final = frozenset({"AccessDenied", "AccessDeniedException"})
_SAFE_CODE = re.compile(r"^[A-Za-z][A-Za-z0-9.]{0,63}$")


# ------------------------------------------------------------------ error mapping (NFR R1)
def _code(code: object) -> str:
    """An AWS error code, or ``Unknown`` if it isn't shaped like one."""
    return code if isinstance(code, str) and _SAFE_CODE.fullmatch(code) else "Unknown"


def aws_error(exc: Exception) -> AdminError:
    """Map a boto3/botocore failure to FD §7. ``admin_unavailable`` means "may have run".

    - Rejected before running (credentials, access, function not found, throttling, could not
      connect): ``aws_unavailable`` or ``aws_access_denied``, naming the AWS code.
    - Sent but no usable answer (a read timeout, a dropped connection, a 5xx from Lambda):
      ``admin_unavailable``. For ``keys issue`` the caller adds the NFR R2 hint.
    """
    from botocore.exceptions import (
        BotoCoreError,
        ClientError,
        ConnectionError,
        HTTPClientError,
        NoCredentialsError,
        NoRegionError,
        ProfileNotFound,
    )

    if isinstance(exc, ClientError):
        error = exc.response.get("Error", {})
        code = _code(error.get("Code"))
        status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0)
        if code in ACCESS_DENIED:
            return AdminError("aws_access_denied", code)
        if status >= 500 or code == "ServiceException":
            return AdminError("admin_unavailable")
        return AdminError("aws_unavailable", code)
    if isinstance(exc, NoRegionError):
        return AdminError(
            "not_configured", "set AWS_DEFAULT_REGION, or use a profile with a region"
        )
    if isinstance(exc, ProfileNotFound):
        return AdminError("not_configured", "AWS_PROFILE names a profile that doesn't exist")
    if isinstance(exc, NoCredentialsError):
        return AdminError("aws_unavailable", "NoCredentials")
    if isinstance(exc, ConnectionError):  # could not connect: nothing was sent
        return AdminError("aws_unavailable", type(exc).__name__)
    if isinstance(exc, HTTPClientError):  # read timeout, connection closed: may have run
        return AdminError("admin_unavailable")
    if isinstance(exc, BotoCoreError):  # expired SSO token, credential process, ...
        return AdminError("aws_unavailable", _code(type(exc).__name__))
    raise exc


async def in_daemon_thread(call: Callable[[], T]) -> T:
    """Run a blocking SDK call off the event loop, in a daemon thread.

    On Ctrl-C the command stops waiting at once and the process exits. A request already
    sent still runs to completion in Lambda (NFR R3). ``asyncio.to_thread`` would make the
    exit wait for the SDK's read timeout.
    """
    loop = asyncio.get_running_loop()
    future: asyncio.Future[T] = loop.create_future()

    def settle(result: T | None, error: BaseException | None) -> None:
        if future.done():
            return
        if error is not None:
            future.set_exception(error)
        else:
            future.set_result(result)  # type: ignore[arg-type]

    def work() -> None:
        try:
            result: T | None = call()
            error: BaseException | None = None
        except BaseException as exc:  # handed to the awaiting coroutine
            result, error = None, exc
        try:
            loop.call_soon_threadsafe(settle, result, error)
        except RuntimeError:
            pass  # the loop is closed: the command already stopped waiting

    threading.Thread(target=work, name="coursefit-admin-aws", daemon=True).start()
    return await future


# ------------------------------------------------------------------ admin transport
class AdminTransport(Protocol):
    async def invoke(self, event: Event) -> AdminResponse: ...


class InProcessTransport:
    """Calls the handler directly, through the same JSON round trip as Lambda (NFR M3)."""

    def __init__(self, runtime: "AdminRuntime") -> None:
        self._runtime = runtime

    async def invoke(self, event: Event) -> AdminResponse:
        wire = json.loads(event.model_dump_json())
        payload = await asyncio.to_thread(self._runtime.handle, wire)
        return _parse(json.dumps(payload).encode())


def _parse(body: bytes) -> AdminResponse:
    try:
        return AdminResponse.model_validate_json(body)
    except ValidationError:
        raise AdminError("admin_unavailable") from None


def lambda_client(*, retries: bool) -> "LambdaClient":
    """A ``lambda`` client from the operator's credential chain (NFR S2, S5).

    An explicit ``Config`` takes precedence over ``AWS_MAX_ATTEMPTS`` in the environment, so
    nothing outside this function can turn retries back on for ``keys.issue``.
    """
    import boto3
    from botocore.config import Config

    if retries:
        config = Config(read_timeout=READ_TIMEOUT_SECONDS, connect_timeout=CONNECT_TIMEOUT_SECONDS)
    else:
        config = Config(
            read_timeout=READ_TIMEOUT_SECONDS,
            connect_timeout=CONNECT_TIMEOUT_SECONDS,
            retries={"total_max_attempts": 1},  # no retry at all (NFR S2)
        )
    return boto3.session.Session().client("lambda", config=config)


ClientFactory = Callable[..., "LambdaClient"]


class Boto3Transport:
    """Invokes the admin function. ``keys.issue`` uses a client that never retries."""

    def __init__(self, function: str, *, client_factory: ClientFactory = lambda_client) -> None:
        self._function = function
        self._factory = client_factory
        self._clients: dict[bool, LambdaClient] = {}

    def _client(self, *, retries: bool) -> "LambdaClient":
        if retries not in self._clients:
            self._clients[retries] = self._factory(retries=retries)
        return self._clients[retries]

    async def invoke(self, event: Event) -> AdminResponse:
        retries = not isinstance(event, IssueEvent)
        body = event.model_dump_json().encode()

        def call() -> dict[str, Any]:
            response = self._client(retries=retries).invoke(
                FunctionName=self._function,
                InvocationType="RequestResponse",
                Payload=body,
            )
            if response.get("FunctionError"):
                # An unhandled error or a timeout inside Lambda: it may have run (NFR R1, R2).
                raise AdminError("admin_unavailable")
            return {"payload": response["Payload"].read()}

        try:
            result = await in_daemon_thread(call)
        except AdminError:
            raise
        except Exception as exc:
            raise aws_error(exc) from None
        return _parse(result["payload"])


# ------------------------------------------------------------------ refresh starter
@dataclass(frozen=True)
class StartedRefresh:
    request_id: str
    log_group: str


class RefreshStarter(Protocol):
    async def start(self, term: str) -> StartedRefresh: ...


_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")
_FUNCTION_NAME = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def log_group(function: str) -> str:
    """``/aws/lambda/<name>`` from a function name, partial ARN or ARN, without the account.

    FD §7 never prints an ARN or account ID; the log group needs only the name.
    """
    parts = function.split(":")
    name = parts[parts.index("function") + 1] if "function" in parts else parts[0]
    if not _FUNCTION_NAME.fullmatch(name):
        raise AdminError("not_configured", "COURSEFIT_REFRESH_FUNCTION is not a function name")
    return f"/aws/lambda/{name}"


class Boto3RefreshStarter:
    """An ``Event`` invoke of the roster-refresh function (NFR A6), never retried: a retry
    after an accepted invoke would queue a second full refresh against Cornell's API."""

    def __init__(self, function: str, *, client_factory: ClientFactory = lambda_client) -> None:
        self._function = function
        self._factory = client_factory

    async def start(self, term: str) -> StartedRefresh:
        group = log_group(self._function)
        body = json.dumps({"term": term}).encode()

        def call() -> dict[str, Any]:
            response = self._factory(retries=False).invoke(
                FunctionName=self._function, InvocationType="Event", Payload=body
            )
            return dict(response)

        try:
            response = await in_daemon_thread(call)
        except Exception as exc:
            raise aws_error(exc) from None
        if response.get("StatusCode") != 202:
            raise AdminError("admin_unavailable")
        request_id = response.get("ResponseMetadata", {}).get("RequestId", "")
        if not _REQUEST_ID.fullmatch(request_id):
            request_id = "unknown"
        return StartedRefresh(request_id=request_id, log_group=group)
