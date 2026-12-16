"""Step 13: AWS mode in the CLI (NFR A1, A6, A8, R1 to R3; FD E6 revised, E18 to E20, E22).

The ``keys`` commands run end to end through ``InProcessTransport``: the CLI builds the
event, the handler runs the same core against ``FakeAccess``, and the JSON response comes
back (NFR M3). E20 uses the real ``Boto3Transport`` with botocore's ``Stubber``.
"""

import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

import boto3
import pytest
from botocore.stub import Stubber
from u7_support import CliResult, run_cli

from coursefit_admin.commands.keys import LIST_HEADER, MAY_HAVE_BEEN_CREATED, SHOWN_ONCE
from coursefit_admin.config import LocalMode
from coursefit_admin.deps import Deps
from coursefit_admin.errors import AdminError, Exit
from coursefit_admin.events import AdminResponse, IssueEvent, ListEvent, RevokeEvent
from coursefit_admin.lambda_handler import AdminRuntime
from coursefit_admin.transport import Boto3Transport, InProcessTransport, StartedRefresh
from coursefit_platform.access.keys import is_well_formed
from coursefit_platform.access.service import Access
from coursefit_platform.platform import Platform
from coursefit_platform.testing import FakeAccess, InMemoryPlanRepository

AWS = {"COURSEFIT_ADMIN_FUNCTION": "coursefit-admin"}
AWS_REFRESH = {"COURSEFIT_REFRESH_FUNCTION": "coursefit-roster-refresh"}
LOCAL = {
    "COURSEFIT_DB_HOST": "localhost",
    "COURSEFIT_DB_USER": "coursefit_app",
    "COURSEFIT_DB_PASSWORD": "placeholder-not-a-secret",
}
SNAPSHOT = ["roster", "snapshot", "--term", "SP27"]
UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
TIME = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ"


@asynccontextmanager
async def no_database(mode: LocalMode) -> AsyncIterator[Access]:
    raise AssertionError("AWS mode must never open a database connection (NFR A1)")
    yield  # pragma: no cover


class Recorder:
    """A transport that records events and answers with a script or an exception."""

    def __init__(self, *answers: AdminResponse | BaseException) -> None:
        self.answers = list(answers)
        self.events: list[IssueEvent | RevokeEvent | ListEvent] = []
        self.functions: list[str] = []

    def __call__(self, function: str) -> "Recorder":
        self.functions.append(function)
        return self

    async def invoke(self, event: IssueEvent | RevokeEvent | ListEvent) -> AdminResponse:
        self.events.append(event)
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer


class AwsWorld:
    """The CLI in AWS mode, with the admin Lambda running in process on ``FakeAccess``."""

    def __init__(self) -> None:
        self.access = FakeAccess()
        platform = Platform.for_tests(plans=InMemoryPlanRepository(), access=self.access)
        self.runtime = AdminRuntime(platform)
        self.functions: list[str] = []
        self.deps = Deps(open_access=no_database, admin_transport=self._transport)

    def _transport(self, function: str) -> InProcessTransport:
        self.functions.append(function)
        return InProcessTransport(self.runtime)

    def run(self, *argv: str) -> CliResult:
        return run_cli(list(argv), env=AWS, deps=self.deps)


def shape(text: str) -> str:
    """Output with IDs and times replaced, to compare the two modes line by line."""
    return re.sub(TIME, "<time>", re.sub(UUID, "<id>", text))


# ------------------------------------------------------------------ E18: same output as local
def test_e18_issue_in_aws_mode_prints_exactly_what_local_mode_prints() -> None:
    world = AwsWorld()
    aws = world.run("keys", "issue", "--label", "  alice  ")
    local_access = FakeAccess()

    @asynccontextmanager
    async def local_open(mode: LocalMode) -> AsyncIterator[Access]:
        yield local_access

    local = run_cli(["keys", "issue", "--label", "  alice  "], env=LOCAL, deps=Deps(local_open))

    assert aws.code == local.code == 0
    assert len(aws.stdout_lines) == 1 and is_well_formed(aws.stdout_lines[0])
    assert shape(aws.stderr) == shape(local.stderr)
    assert SHOWN_ONCE in aws.stderr and "label: alice" in aws.stderr
    (client,) = world.access._clients.values()
    assert f"client_id: {client.client_id}" in aws.stderr
    assert world.functions == ["coursefit-admin"]


def test_list_and_revoke_in_aws_mode() -> None:
    world = AwsWorld()
    world.run("keys", "issue", "--label", "alice")
    (client,) = world.access._clients.values()

    listed = world.run("keys", "list")
    assert listed.code == 0
    assert listed.stdout_lines[0] == LIST_HEADER
    assert shape(listed.stdout_lines[1]) == "<id>\talice\t<time>\t-"

    revoked = world.run("keys", "revoke", "--client", str(client.client_id))
    assert (revoked.code, revoked.stdout) == (0, f"revoked {client.client_id}\n")
    assert world.run("keys", "revoke", "--client", str(client.client_id)).code == 0
    assert shape(world.run("keys", "list").stdout_lines[1]) == "<id>\talice\t<time>\t<time>"


def test_handler_errors_keep_their_code_and_exit() -> None:
    world = AwsWorld()
    unknown = uuid4()
    result = world.run("keys", "revoke", "--client", str(unknown))
    assert result.code == Exit.FAILED
    assert result.stderr == f"error: not_found: client {unknown}\n"


def test_bad_label_is_refused_before_any_invoke() -> None:
    recorder = Recorder()
    result = run_cli(
        ["keys", "issue", "--label", "x" * 65], env=AWS, deps=Deps(admin_transport=recorder)
    )
    assert result.code == Exit.USAGE
    assert recorder.events == []


def test_an_error_code_this_cli_does_not_know_is_internal() -> None:
    recorder = Recorder(AdminResponse.failure("brand_new_code", "MARKER"))
    result = run_cli(["keys", "list"], env=AWS, deps=Deps(admin_transport=recorder))
    assert (result.code, result.stderr) == (Exit.FAILED, "error: internal\n")


def test_a_result_of_the_wrong_kind_is_admin_unavailable() -> None:
    recorder = Recorder(AdminResponse.success([]))
    client = str(uuid4())
    result = run_cli(
        ["keys", "revoke", "--client", client], env=AWS, deps=Deps(admin_transport=recorder)
    )
    assert (result.code, result.stderr) == (Exit.CONFIG, "error: admin_unavailable\n")


# ------------------------------------------------------------------ E19: uncertain issue (R2)
def test_e19_issue_timeout_prints_the_hint_and_never_retries() -> None:
    recorder = Recorder(AdminError("admin_unavailable"))
    result = run_cli(
        ["keys", "issue", "--label", "alice"], env=AWS, deps=Deps(admin_transport=recorder)
    )
    assert result.code == Exit.CONFIG
    assert result.stdout == ""
    assert result.stderr == f"error: admin_unavailable: {MAY_HAVE_BEEN_CREATED}\n"
    assert len(recorder.events) == 1


def test_list_timeout_has_no_hint() -> None:
    recorder = Recorder(AdminError("admin_unavailable"))
    result = run_cli(["keys", "list"], env=AWS, deps=Deps(admin_transport=recorder))
    assert result.stderr == "error: admin_unavailable\n"


def test_interrupted_issue_warns_that_the_key_may_exist() -> None:
    """NFR R3: Ctrl-C after the invoke was sent."""
    recorder = Recorder(KeyboardInterrupt())
    result = run_cli(
        ["keys", "issue", "--label", "alice"], env=AWS, deps=Deps(admin_transport=recorder)
    )
    assert result.code == Exit.INTERRUPTED
    assert result.stderr_lines == [f"warning: {MAY_HAVE_BEEN_CREATED}", "error: interrupted"]


# ------------------------------------------------------------------ E20: credentials (R1)
def test_e20_expired_credentials_name_the_aws_code_only() -> None:
    client = boto3.session.Session(
        region_name="us-east-1",
        aws_access_key_id="placeholder",
        aws_secret_access_key="placeholder",  # noqa: S106 - not a secret
    ).client("lambda")

    def transport(function: str) -> Boto3Transport:
        return Boto3Transport(function, client_factory=lambda **_: client)

    with Stubber(client) as stub:
        stub.add_client_error(
            "invoke",
            service_error_code="ExpiredTokenException",
            service_message="arn:aws:sts::123456789012:assumed-role/MARKER/session",
            http_status_code=403,
        )
        result = run_cli(["keys", "list"], env=AWS, deps=Deps(admin_transport=transport))
    assert result.code == Exit.CONFIG
    assert result.stderr == "error: aws_unavailable: ExpiredTokenException\n"


# ------------------------------------------------------------------ E22: async snapshot (A6)
class Starter:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def __call__(self, function: str) -> "Starter":
        self.function = function
        return self

    async def start(self, term: str) -> StartedRefresh:
        self.calls.append((self.function, term))
        return StartedRefresh(
            request_id="abc-123", log_group="/aws/lambda/coursefit-roster-refresh"
        )


def test_e22_snapshot_in_aws_mode_is_one_event_invoke() -> None:
    starter = Starter()
    result = run_cli(SNAPSHOT, env=AWS_REFRESH, deps=Deps(refresh_starter=starter))
    assert result.code == 0
    assert result.stdout_lines == [
        "started",
        "request_id: abc-123",
        "log_group: /aws/lambda/coursefit-roster-refresh",
    ]
    assert starter.calls == [("coursefit-roster-refresh", "SP27")]


def test_e22_deadline_is_refused_in_aws_mode() -> None:
    starter = Starter()
    result = run_cli(
        SNAPSHOT + ["--deadline-minutes", "5"], env=AWS_REFRESH, deps=Deps(refresh_starter=starter)
    )
    assert result.code == Exit.USAGE
    assert result.stderr.startswith("error: usage: --deadline-minutes: local mode only")
    assert starter.calls == []


# ------------------------------------------------------------------ E6 revised, CF-2, A8
@pytest.mark.parametrize(
    ("argv", "env", "line"),
    [
        (
            ["keys", "list"],
            {**AWS, "COURSEFIT_DB_HOST": "MARKER-host"},
            "error: mode_conflict: COURSEFIT_ADMIN_FUNCTION (AWS) and COURSEFIT_DB_HOST (local) "
            "are both set; unset one mode",
        ),
        (
            ["keys", "list"],
            AWS_REFRESH,
            "error: not_configured: set COURSEFIT_ADMIN_FUNCTION",
        ),
        (
            SNAPSHOT,
            AWS,
            "error: not_configured: set COURSEFIT_REFRESH_FUNCTION",
        ),
        (
            SNAPSHOT,
            {},
            "error: not_configured: set COURSEFIT_REFRESH_FUNCTION (AWS) or "
            "COURSEFIT_DB_HOST, COURSEFIT_DB_USER, COURSEFIT_DB_PASSWORD (local)",
        ),
        (
            ["keys", "list"],
            {
                "COURSEFIT_DB_SECRET_ARN": "arn:aws:secretsmanager:us-east-1:123456789012:secret:MARKER"
            },
            "error: not_configured: set COURSEFIT_ADMIN_FUNCTION (AWS) or "
            "COURSEFIT_DB_HOST, COURSEFIT_DB_USER, COURSEFIT_DB_PASSWORD (local)",
        ),
    ],
)
def test_e6_mode_errors_name_variables_never_values(
    argv: list[str], env: dict[str, str], line: str
) -> None:
    result = run_cli(
        argv, env={**env, "AWS_PROFILE": "MARKER-profile"}, deps=Deps(open_access=no_database)
    )
    assert result.code == Exit.CONFIG
    assert result.stderr == line + "\n"
    assert "MARKER" not in result.stderr


def test_catalog_commands_ignore_the_mode_variables() -> None:
    """BR-U7-CF-4: a conflicting environment doesn't matter to commands without a database."""
    result = run_cli(["catalog", "check", "MARKER-missing.yaml"], env={**AWS, **LOCAL})
    assert result.stderr.startswith("error: file_not_found")


def test_unused_answers_are_not_left_over() -> None:
    recorder = Recorder(AdminResponse.success([]))
    run_cli(["keys", "list"], env=AWS, deps=Deps(admin_transport=recorder))
    assert recorder.answers == [] and recorder.functions == ["coursefit-admin"]
    assert recorder.events == [ListEvent(command="keys.list")]
