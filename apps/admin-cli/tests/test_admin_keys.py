"""Step 4: ``keys`` in local mode (US-7.1; FD E1 to E7; BR-U7-KEY-1 to KEY-6, CF-2, CF-3)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import uuid4

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from u7_support import run_cli

from coursefit_admin.commands.keys import LIST_HEADER, SHOWN_ONCE
from coursefit_admin.config import LocalMode, local_mode
from coursefit_admin.deps import Deps
from coursefit_admin.errors import Exit
from coursefit_platform.access.keys import is_well_formed
from coursefit_platform.access.service import Access
from coursefit_platform.db.database import Database
from coursefit_platform.testing import FakeAccess

LOCAL = {
    "COURSEFIT_DB_HOST": "localhost",
    "COURSEFIT_DB_USER": "coursefit_app",
    "COURSEFIT_DB_PASSWORD": "placeholder-not-a-secret",
}


class FakeDeps:
    """``Deps`` with one shared ``FakeAccess``; records whether a connection was opened."""

    def __init__(self) -> None:
        self.access = FakeAccess()
        self.opened = 0
        self.deps = Deps(open_access=self._open)

    @asynccontextmanager
    async def _open(self, mode: LocalMode) -> AsyncIterator[Access]:
        self.opened += 1
        yield self.access


# ------------------------------------------------------------------ E1, E2: issue
def test_e1_issue_prints_the_key_alone_on_stdout() -> None:
    fake = FakeDeps()
    result = run_cli(["keys", "issue", "--label", "alice"], env=LOCAL, deps=fake.deps)
    assert result.code == 0
    assert len(result.stdout_lines) == 1
    key = result.stdout_lines[0]
    assert is_well_formed(key)
    assert key not in result.stderr
    assert SHOWN_ONCE in result.stderr
    assert "label: alice" in result.stderr
    (client,) = fake.access._clients.values()
    assert f"client_id: {client.client_id}" in result.stderr


def test_e2_bad_label_exits_2_before_connecting() -> None:
    fake = FakeDeps()
    for label in ("", "   ", "x" * 65, "bad\x07label"):
        result = run_cli(["keys", "issue", "--label", label], env=LOCAL, deps=fake.deps)
        assert result.code == Exit.USAGE
        assert result.stderr.startswith("error: invalid_label")
        assert result.stdout == ""
    assert fake.opened == 0


_labels = st.text(
    alphabet=st.characters(codec="utf-8", exclude_categories=["Cc", "Cs"]), min_size=1, max_size=64
).filter(lambda s: s.strip() == s and s != "")


@settings(max_examples=50, suppress_health_check=[HealthCheck.too_slow])
@given(label=_labels)
def test_property_stdout_is_exactly_the_key(label: str) -> None:
    """FD §8 (PBT-03): for any accepted label, stdout is one line equal to the issued key,
    and stderr never contains it."""
    fake = FakeDeps()
    # the --label=VALUE form: argparse reads a separate value starting with "-" as an option
    result = run_cli(["keys", "issue", f"--label={label}"], env=LOCAL, deps=fake.deps)
    assert result.code == 0
    issued_keys = list(fake.access._tokens)
    assert result.stdout == issued_keys[0] + "\n"
    assert issued_keys[0] not in result.stderr


# ------------------------------------------------------------------ E3, E4: revoke
def test_e3_revoke_unknown_client() -> None:
    client = uuid4()
    result = run_cli(["keys", "revoke", "--client", str(client)], env=LOCAL, deps=FakeDeps().deps)
    assert result.code == Exit.FAILED
    assert result.stderr == f"error: not_found: client {client}\n"


def test_e4_revoke_twice_succeeds() -> None:
    fake = FakeDeps()
    issued = run_cli(["keys", "issue", "--label", "bob"], env=LOCAL, deps=fake.deps)
    (client,) = fake.access._clients.values()
    assert issued.code == 0
    for _ in range(2):
        result = run_cli(
            ["keys", "revoke", "--client", str(client.client_id)], env=LOCAL, deps=fake.deps
        )
        assert result.code == 0
        assert result.stdout == f"revoked {client.client_id}\n"


# ------------------------------------------------------------------ list (fake)
def test_list_with_no_clients_prints_the_header_only() -> None:
    result = run_cli(["keys", "list"], env=LOCAL, deps=FakeDeps().deps)
    assert result.code == 0
    assert result.stdout == LIST_HEADER + "\n"


# ------------------------------------------------------------------ E6, E7: configuration
def test_e6_missing_configuration_names_variables_only() -> None:
    """E6 (revised in Step 13): with neither mode set, both are named."""
    result = run_cli(["keys", "list"], env={}, deps=FakeDeps().deps)
    assert result.code == Exit.CONFIG
    assert result.stderr == (
        "error: not_configured: set COURSEFIT_ADMIN_FUNCTION (AWS) or "
        "COURSEFIT_DB_HOST, COURSEFIT_DB_USER, COURSEFIT_DB_PASSWORD (local)\n"
    )
    partial = {"COURSEFIT_DB_HOST": "localhost", "COURSEFIT_DB_PASSWORD": "MARKER-pw"}
    result = run_cli(["keys", "list"], env=partial, deps=FakeDeps().deps)
    assert result.stderr == "error: not_configured: set COURSEFIT_DB_USER\n"
    assert "MARKER" not in result.stderr
    bad_port = {**LOCAL, "COURSEFIT_DB_PORT": "54x"}
    result = run_cli(["keys", "list"], env=bad_port, deps=FakeDeps().deps)
    assert result.code == Exit.CONFIG
    assert "54x" not in result.stderr


def test_e7_sslmode_disable_only_on_loopback() -> None:
    for host in ("localhost", "127.0.0.1", "::1"):
        assert local_mode({**LOCAL, "COURSEFIT_DB_HOST": host}).sslmode == "disable"
    for host in ("db.example.internal", "10.0.0.5", "coursefit.abc.us-east-1.rds.amazonaws.com"):
        assert local_mode({**LOCAL, "COURSEFIT_DB_HOST": host}).sslmode == "verify-full"


def test_password_never_in_repr() -> None:
    mode = local_mode({**LOCAL, "COURSEFIT_DB_PASSWORD": "MARKER-pw"})
    assert "MARKER" not in repr(mode)


def test_unreachable_database_is_db_unavailable() -> None:
    env = {**LOCAL, "COURSEFIT_DB_HOST": "127.0.0.1", "COURSEFIT_DB_PORT": "1"}
    result = run_cli(["keys", "list"], env=env)
    assert result.code == Exit.CONFIG
    assert result.stderr.splitlines()[-1] == "error: db_unavailable"
    assert "127.0.0.1" not in result.stderr


# ------------------------------------------------------------------ E5: Postgres, real path
async def test_e5_list_on_postgres(local_env: dict[str, str], admin_db: Database) -> None:
    import asyncio

    def cli(*argv: str) -> Any:
        return run_cli(list(argv), env=local_env)

    loop = asyncio.get_running_loop()
    first = await loop.run_in_executor(None, cli, "keys", "issue", "--label", "active")
    second = await loop.run_in_executor(None, cli, "keys", "issue", "--label", "revoked")
    assert first.code == 0 and second.code == 0
    revoked_id = second.stderr.split("client_id: ")[1].split("\n")[0]
    revoked = await loop.run_in_executor(None, cli, "keys", "revoke", "--client", revoked_id)
    assert revoked.code == 0
    listing = await loop.run_in_executor(None, cli, "keys", "list")
    assert listing.code == 0
    lines = listing.stdout_lines
    assert lines[0] == LIST_HEADER
    assert len(lines) == 3
    assert lines[1].split("\t")[1:2] == ["active"] and lines[1].endswith("\t-")
    assert lines[2].split("\t")[0] == revoked_id and not lines[2].endswith("\t-")
    for key in (first.stdout.strip(), second.stdout.strip()):
        assert key not in listing.stdout
    row = await admin_db.fetch_one("SELECT count(*) AS n FROM clients")
    assert row is not None and row["n"] == 2


def test_label_starting_with_a_dash_needs_the_equals_form() -> None:
    fake = FakeDeps()
    spaced = run_cli(["keys", "issue", "--label", "-team"], env=LOCAL, deps=fake.deps)
    assert spaced.code == 2 and spaced.stderr.startswith("error: usage:")
    joined = run_cli(["keys", "issue", "--label=-team"], env=LOCAL, deps=fake.deps)
    assert joined.code == 0 and "label: -team" in joined.stderr
