"""RosterRefresher: thresholds, early stop, cutoff, carry forward, lock (BR-C5-RF-1 to RF-7;
NFR Design 1.2, 1.3, 4)."""

from datetime import timedelta
from typing import Any

from c5_support import FakeClock, FakeSource, raw

from coursefit_cornell.roster import InMemoryRosterRepository, RefreshOutcome, RosterRefresher

DEADLINE = timedelta(minutes=10)
GOOD = [
    "biog_1500_lec_lab",
    "cs_2043_half_credit",
    "info_1260_crosslisted",
    "stsci_6970_multi_group",
]


def classes_by_subject(names: list[str]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for name in names:
        obj = raw(name)
        out.setdefault(obj["subject"], []).append(obj)
    return out


def subjects(n: int) -> list[str]:
    base = ["BIOG", "CS", "INFO", "STSCI"]
    return base + [f"Z{chr(65 + i // 26)}{chr(65 + i % 26)}" for i in range(n - len(base))]


class BusyLock:
    async def try_acquire(self) -> bool:
        return False

    async def release(self) -> None:
        raise AssertionError("must not release a lock it never took")


async def test_successful_refresh_swaps() -> None:
    repo = InMemoryRosterRepository()
    source = FakeSource(subjects(4), classes_by_subject(GOOD))
    report = await RosterRefresher(source, repo).refresh("SP27", deadline=DEADLINE)
    assert report.outcome is RefreshOutcome.SWAPPED and report.snapshot is not None
    assert report.snapshot.course_count == 4 and report.requests_made == 5
    assert report.classes_skipped == 0 and report.subjects_failed == ()


async def test_failed_subjects_are_carried_forward() -> None:
    repo = InMemoryRosterRepository()
    names = subjects(40)
    await RosterRefresher(FakeSource(names, classes_by_subject(GOOD)), repo).refresh(
        deadline=DEADLINE
    )
    report = await RosterRefresher(
        FakeSource(names, classes_by_subject(GOOD), failing={"CS"}), repo
    ).refresh(deadline=DEADLINE)
    assert report.outcome is RefreshOutcome.SWAPPED and report.subjects_failed == ("CS",)
    assert report.snapshot is not None and report.snapshot.carried_forward_subjects == ("CS",)
    assert any(c.subject == "CS" for c in await repo.all_courses("SP27"))


async def test_more_than_ten_percent_failed_keeps_previous() -> None:
    repo = InMemoryRosterRepository()
    names = subjects(20)
    await RosterRefresher(FakeSource(names, classes_by_subject(GOOD)), repo).refresh(
        deadline=DEADLINE
    )
    before = await repo.snapshot_info("SP27")
    failing = {"BIOG", "STSCI", "ZAA"}  # 3 of 20 = 15%, not in a row
    report = await RosterRefresher(
        FakeSource(names, classes_by_subject(GOOD), failing=failing), repo
    ).refresh(deadline=DEADLINE)
    assert (
        report.outcome is RefreshOutcome.FAILED_KEPT_PREVIOUS
        and report.failure == "too_many_failed_subjects"
    )
    assert await repo.snapshot_info("SP27") == before


async def test_five_in_a_row_stops_early() -> None:
    names = subjects(50)
    failing = set(names[10:15])
    source = FakeSource(names, classes_by_subject(GOOD), failing=failing)
    report = await RosterRefresher(source, InMemoryRosterRepository()).refresh(deadline=DEADLINE)
    assert report.failure == "cornell_unavailable"
    assert source.requests_made == 1 + 15  # stopped right after the fifth failure


async def test_too_many_skipped_classes_keeps_previous() -> None:
    bad = [raw("cs_2043_half_credit") | {"crseId": i, "catalogNbr": "BAD"} for i in range(1, 3)]
    classes = classes_by_subject(GOOD)
    classes["CS"] = classes["CS"] + bad  # 2 of 6 classes skipped = 33%
    report = await RosterRefresher(
        FakeSource(subjects(4), classes), InMemoryRosterRepository()
    ).refresh(deadline=DEADLINE)
    assert report.failure == "too_many_skipped"
    assert report.skipped_by_reason and report.classes_skipped == 2


async def test_no_subjects_or_no_courses() -> None:
    empty = await RosterRefresher(FakeSource([], {}), InMemoryRosterRepository()).refresh(
        deadline=DEADLINE
    )
    assert empty.failure == "subjects_unavailable"
    none = await RosterRefresher(FakeSource(["ZZ"], {}), InMemoryRosterRepository()).refresh(
        deadline=DEADLINE
    )
    assert none.failure == "no_courses"


async def test_fetch_cutoff_after_seven_minutes() -> None:
    clock = FakeClock()
    names = subjects(500)
    source = FakeSource(names, classes_by_subject(GOOD), clock=clock)
    report = await RosterRefresher(source, InMemoryRosterRepository(), clock=clock).refresh(
        deadline=DEADLINE
    )
    assert report.failure == "fetch_cutoff"
    assert source.requests_made <= 7 * 60 + 2


async def test_short_deadline_fails_cleanly() -> None:
    report = await RosterRefresher(
        FakeSource(subjects(4), classes_by_subject(GOOD)), InMemoryRosterRepository()
    ).refresh(deadline=timedelta(seconds=30))
    assert report.outcome is RefreshOutcome.FAILED_KEPT_PREVIOUS


async def test_second_refresh_is_already_running() -> None:
    source = FakeSource(subjects(4), classes_by_subject(GOOD))
    report = await RosterRefresher(source, InMemoryRosterRepository(), lock=BusyLock()).refresh(
        deadline=DEADLINE
    )
    assert report.outcome is RefreshOutcome.ALREADY_RUNNING and source.requests_made == 0


async def test_duplicate_course_ids_keep_the_first() -> None:
    classes = classes_by_subject(GOOD)
    classes["STSCI"].append(raw("info_1260_crosslisted"))  # same course returned twice
    report = await RosterRefresher(
        FakeSource(subjects(4), classes), InMemoryRosterRepository()
    ).refresh(deadline=DEADLINE)
    assert report.snapshot is not None and report.snapshot.course_count == 4
