"""C5 property tests (business-logic-model.md, section 3): PBT-02, 03, 04.
Strategies: ``coursefit_cornell.testing.roster_strategies`` (PBT-07)."""

import asyncio
from datetime import timedelta
from typing import Any

from c5_support import FakeClock, FakeSource
from hypothesis import given
from hypothesis import strategies as st

from coursefit_cornell.roster import (
    InMemoryRosterRepository,
    MappingError,
    RateLimiter,
    RosterRefresher,
    format_pattern,
    format_time,
    map_class,
    parse_pattern,
    parse_raw_class,
    parse_time,
)
from coursefit_cornell.testing import roster_strategies as rs


@given(rs.patterns())
def test_pattern_round_trip(pattern: str) -> None:  # PBT-02
    assert format_pattern(parse_pattern(pattern)) == pattern


@given(rs.roster_times())
def test_time_round_trip(text: str) -> None:  # PBT-02
    assert format_time(parse_time(text)) == text


@given(rs.raw_classes())
def test_valid_raw_classes_always_map(obj: dict[str, Any]) -> None:  # PBT-03
    course = map_class(parse_raw_class(obj))
    assert course.id == f"{obj['crseId']}-{obj['crseOfferNbr']}"
    assert course.key not in course.cross_listings
    assert map_class(parse_raw_class(obj)) == course  # PBT-04 idempotent


@given(
    rs.raw_classes(),
    st.sampled_from(["catalogNbr", "crseOfferNbr", "enrollGroups", "subject"]),
    st.one_of(st.text(max_size=5), st.integers(-5, 0), st.none()),
)
def test_corrupted_classes_raise_only_mapping_error(
    obj: dict[str, Any], key: str, value: Any
) -> None:  # PBT-03
    obj = obj | {key: value}
    try:
        map_class(parse_raw_class(obj))
    except MappingError:
        pass


@given(st.lists(st.floats(0, 3, allow_nan=False), min_size=1, max_size=20))
def test_request_starts_are_at_least_one_second_apart(gaps: list[float]) -> None:  # PBT-03
    clock = FakeClock()
    limiter = RateLimiter(clock=clock, sleep=clock.sleep)

    async def run() -> None:
        for gap in gaps:
            clock.now += gap
            await limiter.wait()

    asyncio.run(run())
    starts = limiter.starts
    assert all(b - a >= 1.0 - 1e-9 for a, b in zip(starts, starts[1:], strict=False))


@given(st.lists(rs.raw_classes(), min_size=2, max_size=6), st.data())
def test_failed_subjects_carry_forward_exactly(
    classes: list[dict[str, Any]], data: st.DataObject
) -> None:  # PBT-03
    by_subject: dict[str, list[dict[str, Any]]] = {}
    for obj in classes:
        by_subject.setdefault(obj["subject"], []).append(obj)
    subjects = sorted(by_subject) + [f"ZZ{chr(65 + i)}" for i in range(20)]
    failing = data.draw(st.sets(st.sampled_from(sorted(by_subject)), max_size=1))

    async def run() -> tuple[list[Any], list[Any]]:
        repo = InMemoryRosterRepository()
        await RosterRefresher(FakeSource(subjects, by_subject), repo).refresh(
            deadline=timedelta(minutes=10)
        )
        before = await repo.all_courses("SP27")
        await RosterRefresher(FakeSource(subjects, {}, failing=failing), repo).refresh(
            deadline=timedelta(minutes=10)
        )
        return before, await repo.all_courses("SP27")

    before, after = asyncio.run(run())
    kept = {c.id: c for c in after}
    for course in before:
        if course.subject in failing:
            assert kept.get(course.id) == course
