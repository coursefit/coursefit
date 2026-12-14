"""Steps 8-9: ``roster inspect-fields`` and ``roster snapshot`` (US-7.4; FD E13 to E16)."""

import copy
from collections.abc import Mapping
from typing import Any

import httpx
import respx
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from u7_support import FakeClock, run_cli, search_response

from coursefit_admin.deps import Deps
from coursefit_admin.drift import RECORDED_KEYS
from coursefit_cornell.roster import BASE_URL, USER_AGENT, RateLimiter, RosterClient
from coursefit_cornell.testing.roster_strategies import raw_classes

INSPECT = ["roster", "inspect-fields", "--term", "SP27"]


class ScriptedSearch:
    """A ``RosterSearch`` returning fixed objects per subject."""

    def __init__(self, classes: Mapping[str, list[dict[str, Any]]]) -> None:
        self._classes = classes
        self.requests_made = 0
        self.closed = False

    async def subjects(self, roster: str) -> list[str]:
        self.requests_made += 1
        return sorted(self._classes)

    async def search_classes(self, roster: str, subject: str) -> list[Mapping[str, Any]]:
        self.requests_made += 1
        return list(self._classes.get(subject, []))

    async def aclose(self) -> None:
        self.closed = True


def _classes(subject: str) -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = search_response(subject)["data"]["classes"]
    return data


# ------------------------------------------------------------------ E13: real client, respx
@respx.mock(base_url=BASE_URL)
def test_e13_inspect_fixture_subjects(respx_mock: respx.MockRouter) -> None:
    for subject in ("INFO", "CS", "STSCI"):
        respx_mock.get(
            "search/classes.json", params={"roster": "SP27", "subject": subject}
        ).respond(json=search_response(subject))
    clock = FakeClock()
    made: list[RosterClient] = []

    def client() -> RosterClient:
        made.append(
            RosterClient(
                http=httpx.AsyncClient(base_url=BASE_URL, headers={"User-Agent": USER_AGENT}),
                limiter=RateLimiter(clock=clock, sleep=clock.sleep),
                clock=clock,
            )
        )
        return made[0]

    result = run_cli(INSPECT, deps=Deps(roster_client=client))
    assert result.code == 0, result.stdout + result.stderr
    lines = result.stdout_lines
    assert lines[0] == "term SP27, 3 subjects, 3 requests"
    n_info = len(_classes("INFO"))
    assert lines[1] == f"INFO     {n_info} classes, {n_info} mapped, 0 skipped"
    assert lines[-3:] == ["missing keys: none", "new keys (information): none", "ok"]
    starts = made[0].limiter.starts
    assert all(b - a >= 1.0 for a, b in zip(starts, starts[1:], strict=False))  # FR-7.4
    # no course text is printed: no titles or descriptions from the fixtures
    for obj in _classes("INFO"):
        assert obj["titleLong"] not in result.stdout


def test_e14_missing_read_key_fails() -> None:
    classes = copy.deepcopy(_classes("INFO"))
    del classes[0]["enrollGroups"][0]["classSections"][0]["instrModeDescr"]
    result = run_cli(
        INSPECT + ["--subject", "INFO"],
        deps=Deps(roster_client=lambda: ScriptedSearch({"INFO": classes})),
    )
    assert result.code == 1
    assert "missing keys: section.instrModeDescr (1)" in result.stdout_lines
    assert result.stdout_lines[-1] == "drift found"


def test_new_keys_are_information_only() -> None:
    classes = copy.deepcopy(_classes("INFO"))
    classes[0]["enrollGroups"][0]["classSections"][0]["waitlistCount"] = 3
    result = run_cli(
        INSPECT + ["--subject", "INFO"],
        deps=Deps(roster_client=lambda: ScriptedSearch({"INFO": classes})),
    )
    assert result.code == 0
    assert "new keys (information): section.waitlistCount (1)" in result.stdout_lines


def test_skipped_class_fails_with_its_reason() -> None:
    classes = copy.deepcopy(_classes("INFO"))
    del classes[0]["crseId"]
    result = run_cli(
        INSPECT + ["--subject", "INFO"],
        deps=Deps(roster_client=lambda: ScriptedSearch({"INFO": classes})),
    )
    assert result.code == 1
    assert "(bad_raw (1))" in result.stdout_lines[1]


def test_roster_unavailable_exits_3() -> None:
    from coursefit_cornell.roster import RosterRequestError

    class Failing(ScriptedSearch):
        async def search_classes(self, roster: str, subject: str) -> list[Mapping[str, Any]]:
            raise RosterRequestError("http_503")

    failing = Failing({})
    result = run_cli(INSPECT, deps=Deps(roster_client=lambda: failing))
    assert result.code == 3
    assert result.stderr == "error: roster_unavailable: INFO: http_503\n"
    assert failing.closed


def test_subjects_deduplicated_and_capped() -> None:
    search = ScriptedSearch({})
    result = run_cli(
        INSPECT + ["--subject", "CS", "--subject", "CS"], deps=Deps(roster_client=lambda: search)
    )
    assert result.code == 0 and search.requests_made == 1
    many = [
        arg
        for s in ("AA", "BB", "CC", "DD", "EE", "FF", "GG", "HH", "II", "JJ", "KK")
        for arg in ("--subject", s)
    ]
    assert run_cli(INSPECT + many, deps=Deps(roster_client=lambda: ScriptedSearch({}))).code == 2


# ------------------------------------------------------------------ property (FD §8, PBT-07)
_READ_OPTIONAL_CLASS_KEYS = sorted(
    k
    for k in RECORDED_KEYS["class"].read
    if k not in {"crseId", "crseOfferNbr", "subject", "catalogNbr", "enrollGroups"}
)


@settings(max_examples=40, suppress_health_check=[HealthCheck.too_slow])
@given(
    obj=raw_classes(),
    extra=st.lists(st.from_regex(r"\Azz[A-Za-z]{1,10}\Z"), max_size=3, unique=True),
    drop=st.one_of(st.none(), st.sampled_from(_READ_OPTIONAL_CLASS_KEYS)),
)
def test_property_new_keys_never_fail_and_missing_keys_always_do(
    obj: dict[str, Any], extra: list[str], drop: str | None
) -> None:
    baseline = run_cli(
        INSPECT + ["--subject", "INFO"],
        deps=Deps(roster_client=lambda: ScriptedSearch({"INFO": [obj]})),
    )
    changed = copy.deepcopy(obj)
    for key in extra:
        changed[key] = 1
    if drop is not None:
        changed.pop(drop, None)
    result = run_cli(
        INSPECT + ["--subject", "INFO"],
        deps=Deps(roster_client=lambda: ScriptedSearch({"INFO": [changed]})),
    )
    if drop is None:
        assert result.code == baseline.code  # new keys alone never change the exit code
    else:
        assert result.code == 1
        assert f"class.{drop} (1)" in next(
            line for line in result.stdout_lines if line.startswith("missing keys:")
        )


# ------------------------------------------------------------------ snapshot (Step 9)
SNAPSHOT = ["roster", "snapshot", "--term", "SP27"]
LOCAL = {
    "COURSEFIT_DB_HOST": "localhost",
    "COURSEFIT_DB_USER": "coursefit_app",
    "COURSEFIT_DB_PASSWORD": "placeholder-not-a-secret",
}
FIXTURE_SUBJECTS = ("BIOG", "CS", "INFO", "PE", "STSCI")


class HeldLock:
    """A lock someone else holds: the refresh reports ``already_running``."""

    async def try_acquire(self) -> bool:
        return False

    async def release(self) -> None:
        raise AssertionError("never acquired")


def _store(repository: Any, lock: Any) -> Any:
    from contextlib import asynccontextmanager

    from coursefit_admin.deps import SnapshotStore

    @asynccontextmanager
    async def open_store(mode: Any) -> Any:
        yield SnapshotStore(repository, lock)

    return open_store


def _all_fixture_classes() -> dict[str, list[dict[str, Any]]]:
    return {s: _classes(s) for s in FIXTURE_SUBJECTS}


def test_e15_snapshot_swapped() -> None:
    from coursefit_cornell.roster import InMemoryRosterRepository, NullLock

    repo = InMemoryRosterRepository()
    source = ScriptedSearch(_all_fixture_classes())
    deps = Deps(roster_client=lambda: source, snapshot_store=_store(repo, NullLock()))
    result = run_cli(SNAPSHOT, env=LOCAL, deps=deps)
    assert result.code == 0, result.stdout + result.stderr
    lines = result.stdout_lines
    assert lines[0] == "outcome: swapped"
    total = sum(len(v) for v in _all_fixture_classes().values())
    assert f"classes: {total} fetched, 0 skipped" in lines
    assert f"requests: {1 + len(FIXTURE_SUBJECTS)}" in lines
    assert any(line.startswith("snapshot: ") and "field map SP27-" in line for line in lines)
    assert source.closed
    for obj in _classes("INFO"):
        assert obj["titleLong"] not in result.stdout  # counts and codes only


def test_e15_snapshot_failed_keeps_previous() -> None:
    from coursefit_cornell.roster import InMemoryRosterRepository, NullLock

    class AllFailing(ScriptedSearch):
        async def search_classes(self, roster: str, subject: str) -> list[Mapping[str, Any]]:
            from coursefit_cornell.roster import RosterRequestError

            self.requests_made += 1
            raise RosterRequestError("http_503")

    repo = InMemoryRosterRepository()
    deps = Deps(
        roster_client=lambda: AllFailing(_all_fixture_classes()),
        snapshot_store=_store(repo, NullLock()),
    )
    result = run_cli(SNAPSHOT, env=LOCAL, deps=deps)
    assert result.code == 1
    assert result.stdout_lines[0] == "outcome: failed_kept_previous"
    assert any(line.startswith("failure: ") for line in result.stdout_lines)
    assert "subjects failed: BIOG CS INFO PE STSCI" in result.stdout_lines


def test_e15_snapshot_already_running_exits_4() -> None:
    from coursefit_cornell.roster import InMemoryRosterRepository

    source = ScriptedSearch(_all_fixture_classes())
    deps = Deps(
        roster_client=lambda: source, snapshot_store=_store(InMemoryRosterRepository(), HeldLock())
    )
    result = run_cli(SNAPSHOT, env=LOCAL, deps=deps)
    assert result.code == 4
    assert result.stdout_lines[0] == "outcome: already_running"
    assert source.requests_made == 0  # nothing fetched while another refresh runs


def test_e16_deadline_out_of_range_is_usage() -> None:
    for minutes in ("1", "16", "ten"):
        result = run_cli(SNAPSHOT + ["--deadline-minutes", minutes], env=LOCAL)
        assert result.code == 2


def test_snapshot_needs_local_configuration() -> None:
    result = run_cli(SNAPSHOT, env={}, deps=Deps(roster_client=lambda: ScriptedSearch({})))
    assert result.code == 3
    assert result.stderr.startswith("error: not_configured")


async def test_snapshot_on_postgres_with_the_advisory_lock(
    local_env: dict[str, str], admin_db: Any
) -> None:
    """The production store (PostgresRosterRepository + AdvisoryLock) with a scripted source."""
    import asyncio

    from coursefit_cornell.roster import AdvisoryLock

    source = ScriptedSearch(_all_fixture_classes())
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(
        None, lambda: run_cli(SNAPSHOT, env=local_env, deps=Deps(roster_client=lambda: source))
    )
    assert result.code == 0, result.stdout + result.stderr
    row = await admin_db.fetch_one("SELECT count(*) AS n FROM roster_snapshot")
    assert row is not None and row["n"] == 1
    # while another session holds the lock, the CLI reports already_running (exit 4)
    holder = AdvisoryLock(admin_db)
    assert await holder.try_acquire()
    try:
        blocked = await loop.run_in_executor(
            None,
            lambda: run_cli(
                SNAPSHOT, env=local_env, deps=Deps(roster_client=lambda: ScriptedSearch({}))
            ),
        )
    finally:
        await holder.release()
    assert blocked.code == 4
