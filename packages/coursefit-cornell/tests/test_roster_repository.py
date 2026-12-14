"""InMemoryRosterRepository and the shared index (BR-C5-RD-1 to RD-5)."""

from c5_support import all_fixture_courses, mapped

from coursefit_contracts import CourseKey
from coursefit_contracts.fixtures import COURSES
from coursefit_cornell.roster import InMemoryRosterRepository, listing_keys


async def test_empty_repository() -> None:
    repo = InMemoryRosterRepository()
    assert await repo.all_courses("SP27") == []
    assert await repo.get_course("SP27", "1-1") is None
    assert await repo.snapshot_info("SP27") is None
    assert (
        await repo.resolve_cross_listing("SP27", CourseKey(subject="CS", catalog_number="1340"))
        is None
    )


async def test_reads_from_u0_fixtures() -> None:
    repo = InMemoryRosterRepository(COURSES)
    assert len(await repo.all_courses("SP27")) == len(COURSES)
    first = COURSES[0]
    assert await repo.get_course("SP27", first.id) == first
    info = await repo.snapshot_info("SP27")
    assert info is not None and info.course_count == len(COURSES)


async def test_replace_snapshot_carries_failed_subjects_forward() -> None:
    courses = all_fixture_courses()
    repo = InMemoryRosterRepository(courses)
    without_cs = [c for c in courses if c.subject != "CS"]
    info = await repo.replace_snapshot("SP27", without_cs, ["CS"])
    assert info.carried_forward_subjects == ("CS",)
    assert {c.id for c in await repo.all_courses("SP27")} == {c.id for c in courses}
    dropped = await repo.replace_snapshot("SP27", without_cs, [])
    assert dropped.course_count == len(without_cs)


async def test_resolution_prefers_own_listing() -> None:
    info, cs = mapped("info_1260_crosslisted"), mapped("cs_1340_crosslisted")
    repo = InMemoryRosterRepository([info, cs])
    assert await repo.resolve_cross_listing("SP27", info.key) == info.id
    assert await repo.resolve_cross_listing("SP27", cs.key) == cs.id
    assert await repo.linked_listings("SP27", "999-1") == []


async def test_resolution_through_a_link_when_own_listing_absent() -> None:
    info = mapped("info_1260_crosslisted")
    repo = InMemoryRosterRepository([info])
    assert (
        await repo.resolve_cross_listing("SP27", CourseKey(subject="CS", catalog_number="1340"))
        == info.id
    )


def test_listing_keys_own_first() -> None:
    info = mapped("info_1260_crosslisted")
    assert listing_keys(info)[0] == "INFO 1260" and "CS 1340" in listing_keys(info)
