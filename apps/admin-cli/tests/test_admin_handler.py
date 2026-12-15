"""Step 11: the admin Lambda handler (NFR A1, S1, S3, S4; FD E21).

The handler runs with ``FakeAccess`` here, and once against the disposable Postgres with
U1's real ``PostgresAccess`` to prove that no log line carries the key.
"""

import asyncio
import io
import json
import logging
from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from u7_db import app_db

from coursefit_admin.events import AdminResponse, IssuedResult, RevokedResult
from coursefit_admin.lambda_handler import INVALID_EVENT, AdminRuntime
from coursefit_platform.access.keys import is_well_formed
from coursefit_platform.observability import configure_logging
from coursefit_platform.platform import Platform
from coursefit_platform.testing import FakeAccess, InMemoryPlanRepository


class CountingPlatform(Platform):
    """A test platform that counts ``begin_invocation`` (the first database step)."""

    def __init__(self, access: Any, *, fail_with: BaseException | None = None) -> None:
        super().__init__(access=access, plans=InMemoryPlanRepository(), db=None)
        self.begun = 0
        self._fail_with = fail_with

    async def begin_invocation(self) -> None:
        self.begun += 1
        if self._fail_with is not None:
            raise self._fail_with


@pytest.fixture
def logs() -> Iterator[io.StringIO]:
    """U1's JSON logs at INFO, captured; the root logger restored afterwards."""
    root = logging.getLogger()
    saved_handlers, saved_level = list(root.handlers), root.level
    stream = io.StringIO()
    configure_logging(logging.INFO, stream)
    yield stream
    for handler in list(root.handlers):
        root.removeHandler(handler)
    for handler in saved_handlers:
        root.addHandler(handler)
    root.setLevel(saved_level)


def runtime(access: Any = None, **kwargs: Any) -> tuple[AdminRuntime, CountingPlatform]:
    platform = CountingPlatform(access or FakeAccess(), **kwargs)
    return AdminRuntime(platform), platform


def through_json(payload: dict[str, object]) -> AdminResponse:
    """What the CLI sees: the payload serialized by Lambda, then parsed."""
    return AdminResponse.model_validate_json(json.dumps(payload))


# ------------------------------------------------------------------ E21 and NFR S3
def test_e21_unknown_field_is_invalid_input_before_any_database_work() -> None:
    admin, platform = runtime()
    payload = admin.handle({"command": "keys.issue", "label": "x", "extra": 1})
    assert payload == {"ok": False, "error": {"code": "invalid_input", "message": INVALID_EVENT}}
    assert platform.begun == 0


@pytest.mark.parametrize(
    "event",
    [
        None,
        "keys.list",
        [],
        {},
        {"command": "keys.drop"},
        {"command": "keys.issue"},
        {"command": "keys.issue", "label": ""},
        {"command": "keys.issue", "label": "x" * 65},
        {"command": "keys.issue", "label": "bad\x07label"},
        {"command": "keys.revoke", "client_id": "MARKER-not-a-uuid"},
        {"command": "keys.list", "client_id": str(uuid4())},
    ],
)
def test_invalid_events_never_reach_the_database_or_echo_input(event: object) -> None:
    admin, platform = runtime()
    payload = admin.handle(event)
    assert payload["ok"] is False
    assert payload["error"] == {"code": "invalid_input", "message": INVALID_EVENT}
    assert "MARKER" not in json.dumps(payload)
    assert platform.begun == 0


# ------------------------------------------------------------------ the three commands
def test_issue_list_revoke_round_trip_with_fake_access() -> None:
    access = FakeAccess()
    admin, platform = runtime(access)

    issued = through_json(admin.handle({"command": "keys.issue", "label": "  alice  "}))
    assert isinstance(issued.result, IssuedResult)
    assert issued.result.label == "alice"
    assert is_well_formed(issued.result.api_key.get_secret_value())
    assert "cfk_" not in repr(issued)  # masked everywhere but the JSON payload

    listed = through_json(admin.handle({"command": "keys.list"}))
    assert isinstance(listed.result, list)
    assert [(row.client_id, row.revoked_at) for row in listed.result] == [
        (issued.result.client_id, None)
    ]

    client = str(issued.result.client_id)
    revoked = through_json(admin.handle({"command": "keys.revoke", "client_id": client}))
    assert revoked.result == RevokedResult(client_id=issued.result.client_id)
    again = through_json(admin.handle({"command": "keys.revoke", "client_id": client}))
    assert again.ok  # BR-U7-KEY-4: idempotent

    listed = through_json(admin.handle({"command": "keys.list"}))
    assert isinstance(listed.result, list)
    assert listed.result[0].revoked_at is not None
    assert platform.begun == 5  # once per valid invocation (U1 T-3)


def test_revoke_unknown_client_is_not_found() -> None:
    admin, _ = runtime()
    client = uuid4()
    payload = admin.handle({"command": "keys.revoke", "client_id": str(client)})
    assert payload == {"ok": False, "error": {"code": "not_found", "message": f"client {client}"}}


# ------------------------------------------------------------------ NFR S4: safe errors
class ExplodingAccess(FakeAccess):
    async def list_clients(self) -> Any:
        raise RuntimeError("MARKER internal detail postgres://user:pw@host")


def test_unexpected_exception_is_internal_and_logs_only_the_type(logs: io.StringIO) -> None:
    admin, _ = runtime(ExplodingAccess())
    payload = admin.handle({"command": "keys.list"})
    assert payload == {"ok": False, "error": {"code": "internal", "message": ""}}
    text = logs.getvalue()
    assert "admin_internal_error" in text
    assert "RuntimeError" in text
    assert "MARKER" not in text


def test_database_down_is_db_unavailable(logs: io.StringIO) -> None:
    admin, _ = runtime(fail_with=psycopg.OperationalError("MARKER host db.internal port 5432"))
    payload = admin.handle({"command": "keys.list"})
    assert payload == {"ok": False, "error": {"code": "db_unavailable", "message": ""}}
    assert "MARKER" not in json.dumps(payload) + logs.getvalue()


# ------------------------------------------------------------------ NFR S1: the key path
def test_no_log_line_carries_the_key_or_the_event(
    logs: io.StringIO, admin_db_env: dict[str, Any]
) -> None:
    """Real ``PostgresAccess`` (U1 logs ``key_issued``), app role, on the runtime's own loop."""
    loop = asyncio.new_event_loop()
    db = app_db(admin_db_env)
    try:
        admin = AdminRuntime(Platform.for_database(db), loop=loop)
        label = "MARKER-label-handler"
        issued = through_json(admin.handle({"command": "keys.issue", "label": label}))
        assert isinstance(issued.result, IssuedResult)
        key = issued.result.api_key.get_secret_value()
        assert is_well_formed(key)
        listed = through_json(admin.handle({"command": "keys.list"}))
        assert isinstance(listed.result, list)
        assert issued.result.client_id in {row.client_id for row in listed.result}
    finally:
        loop.run_until_complete(db.close())
        loop.close()
    text = logs.getvalue()
    assert str(issued.result.client_id) in text  # key_issued: the client ID only
    assert key not in text
    assert key[:12] not in text
    assert label not in text  # the event is never logged
