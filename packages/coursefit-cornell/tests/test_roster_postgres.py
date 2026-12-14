"""PostgresRosterRepository against a disposable Postgres 17 (BR-C5-SW-1 to SW-3,
BR-C5-RD-1 to RD-4; NFR Design 2.1, 2.2, 4). Marked ``db``; needs Docker."""

from datetime import timedelta
from typing import Any

import pytest
from c5_support import all_fixture_courses, mapped, new_app_db

from coursefit_contracts import CourseKey
from coursefit_cornell.roster import (
    AdvisoryLock,
    InMemoryRosterRepository,
    PostgresRosterRepository,
)
from coursefit_platform.db import Database


async def test_empty_until_first_swap(roster_db: Database) -> None:
    repo = PostgresRosterRepository(roster_db)
    assert await repo.all_courses("SP27") == []
    assert await repo.snapshot_info("SP27") is None


async def test_swap_round_trip_and_reads(roster_db: Database) -> None:
    courses = all_fixture_courses()
    repo = PostgresRosterRepository(roster_db)
    info = await repo.replace_snapshot("SP27", courses, subject_count=5)
    assert info.course_count == len(courses) and info.subject_count == 5
    stored = await repo.all_courses("SP27")
    assert sorted(stored, key=lambda c: c.id) == sorted(
        courses, key=lambda c: c.id
    )  # PBT-02 round trip
    cs = mapped("cs_1340_crosslisted")
    assert await repo.get_course("SP27", cs.id) == cs
    assert (
        await repo.resolve_cross_listing("SP27", CourseKey(subject="CS", catalog_number="1340"))
        == cs.id
    )
    assert len(await repo.linked_listings("SP27", cs.id)) == 2
    assert (await repo.snapshot_info("SP27")) == info


async def test_postgres_matches_in_memory(roster_db: Database) -> None:  # PBT-05 oracle
    courses = all_fixture_courses()
    pg = PostgresRosterRepository(roster_db)
    mem = InMemoryRosterRepository()
    await pg.replace_snapshot("SP27", courses)
    await mem.replace_snapshot("SP27", courses)
    for course in courses:
        assert await pg.get_course("SP27", course.id) == await mem.get_course("SP27", course.id)
        assert await pg.resolve_cross_listing(
            "SP27", course.key
        ) == await mem.resolve_cross_listing("SP27", course.key)
        assert [c.id for c in await pg.linked_listings("SP27", course.id)] == [
            c.id for c in await mem.linked_listings("SP27", course.id)
        ]


async def test_carry_forward_and_retention(roster_db: Database) -> None:
    courses = all_fixture_courses()
    repo = PostgresRosterRepository(roster_db)
    first = await repo.replace_snapshot("SP27", courses)
    without_cs = [c for c in courses if c.subject != "CS"]
    second = await repo.replace_snapshot("SP27", without_cs, ["CS"])
    assert second.carried_forward_subjects == ("CS",)
    assert {c.id for c in await repo.all_courses("SP27")} == {c.id for c in courses}
    third = await repo.replace_snapshot("SP27", without_cs)
    rows = await roster_db.fetch_all(
        "SELECT id FROM roster_snapshot WHERE term = 'SP27' ORDER BY id"
    )
    assert [r["id"] for r in rows] == [second.snapshot_id, third.snapshot_id]  # older ones deleted
    assert first.snapshot_id not in [r["id"] for r in rows]


async def test_failed_swap_keeps_previous_snapshot(roster_db: Database) -> None:
    courses = all_fixture_courses()
    repo = PostgresRosterRepository(roster_db)
    before = await repo.replace_snapshot("SP27", courses)

    class Boom(Exception):
        pass

    original = roster_db.copy_rows

    async def broken(*args: Any, **kwargs: Any) -> int:
        await original(*args, **kwargs)
        raise Boom

    roster_db.copy_rows = broken  # type: ignore[method-assign]
    try:
        with pytest.raises(Boom):
            await repo.replace_snapshot("SP27", courses[:2])
    finally:
        roster_db.copy_rows = original  # type: ignore[method-assign]
    assert await repo.snapshot_info("SP27") == before  # BR-C5-SW-3
    count = await roster_db.fetch_one("SELECT count(*) AS n FROM roster_snapshot")
    assert count is not None and count["n"] == 1


async def test_readers_see_old_or_new_never_a_mix(
    roster_db_env: dict[str, Any], roster_db: Database
) -> None:
    courses = all_fixture_courses()
    writer = PostgresRosterRepository(roster_db)
    await writer.replace_snapshot("SP27", courses)
    reader_db = new_app_db(roster_db_env)
    await reader_db.ensure_ready()
    try:
        reader = PostgresRosterRepository(reader_db)
        assert len(await reader.all_courses("SP27")) == len(courses)
        await writer.replace_snapshot("SP27", courses[:3])
        assert len(await reader.all_courses("SP27")) == 3  # pointer moved: cache reloaded
        await writer.replace_snapshot("SP27", courses)
        assert len(await reader.all_courses("SP27")) == len(courses)
    finally:
        await reader_db.close()


async def test_cache_serves_without_reloading(roster_db: Database) -> None:
    repo = PostgresRosterRepository(roster_db)
    await repo.replace_snapshot("SP27", all_fixture_courses())
    first = await repo.all_courses("SP27")
    cached = repo._cache["SP27"]  # noqa: SLF001
    again = await repo.all_courses("SP27")
    assert repo._cache["SP27"] is cached and first == again  # noqa: SLF001


async def test_advisory_lock_is_exclusive(
    roster_db_env: dict[str, Any], roster_db: Database
) -> None:
    other = new_app_db(roster_db_env)
    await other.ensure_ready()
    try:
        first, second = AdvisoryLock(roster_db), AdvisoryLock(other)
        assert await first.try_acquire()
        assert not await second.try_acquire()
        await first.release()
        assert await second.try_acquire()
        await second.release()
    finally:
        await other.close()


async def test_lock_is_freed_when_the_connection_closes(
    roster_db_env: dict[str, Any], roster_db: Database
) -> None:
    dying = new_app_db(roster_db_env)
    await dying.ensure_ready()
    assert await AdvisoryLock(dying).try_acquire()
    await dying.close()  # the Lambda died
    assert await AdvisoryLock(roster_db).try_acquire()
    await AdvisoryLock(roster_db).release()


async def test_swap_deadline_is_respected(roster_db: Database) -> None:
    repo = PostgresRosterRepository(roster_db)
    with pytest.raises(ValueError):
        await repo.replace_snapshot("SP27", all_fixture_courses(), deadline=timedelta(seconds=5))
