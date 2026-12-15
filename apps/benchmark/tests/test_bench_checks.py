"""Checks (BR-CHK-1 to 5, BR-SCN-3). The property P-U8-2 is in test_bench_properties."""

from datetime import time
from pathlib import Path

import pytest
from bench_support import (
    recommend,
    scenario_data,
    shipped_courses,
    timed_courses,
    write_scenario,
)

from coursefit_bench.checks import (
    check_expected_courses,
    check_fallback,
    check_hard_constraints,
    expected_hits,
    interpretation_ok,
    listing_codes,
)
from coursefit_bench.errors import ScenarioError
from coursefit_bench.scenarios import ExpectedConstraint, load_scenario
from coursefit_contracts import Weekday
from coursefit_schedule.combinations import enumerate_combinations
from coursefit_schedule.testing.builders import plan_with, weekly


def _hhmm(value: time) -> str:
    return value.strftime("%H:%M")


def test_fitting_item_passes_and_overlapping_item_fails() -> None:
    course, combo, meeting = timed_courses(1)[0]
    by_id = {c.id: c for c in shipped_courses()}
    rec = recommend(course, combo)
    assert check_hard_constraints([rec], plan_with(), by_id) == []

    assert meeting.start_time and meeting.end_time
    busy = [weekly(meeting.days[0], _hhmm(meeting.start_time), _hhmm(meeting.end_time))]
    violations = check_hard_constraints([rec], plan_with(weekly=busy), by_id)
    assert [v.kind for v in violations] == ["hard_constraint"]
    assert violations[0].course_id == course.id
    assert "overlaps" in violations[0].detail


def test_blocked_time_constraint_counts_as_busy() -> None:
    course, combo, meeting = timed_courses(1)[0]
    assert meeting.start_time and meeting.end_time
    plan = plan_with(
        constraints=[
            {
                "kind": "blocked_time",
                "days": [meeting.days[0]],
                "start": _hhmm(meeting.start_time),
                "end": _hhmm(meeting.end_time),
            }
        ]
    )
    by_id = {c.id: c for c in shipped_courses()}
    assert check_hard_constraints([recommend(course, combo)], plan, by_id)[0].kind == (
        "hard_constraint"
    )


def test_course_missing_from_roster() -> None:
    course, combo, _ = timed_courses(1)[0]
    violations = check_hard_constraints([recommend(course, combo)], plan_with(), {})
    assert [v.kind for v in violations] == ["not_in_roster"]


def test_fallback_check() -> None:
    assert check_fallback("m/a", ["m/a", "m/a"]) == []
    assert [v.detail for v in check_fallback("m/a", ["m/a", "m/b"])] == ["answered by m/b"]


def test_expected_hits_include_cross_listings() -> None:
    crossed = next(c for c in shipped_courses() if c.cross_listings)
    hit = timed_courses(1)[0]
    other_code = sorted(listing_codes(crossed) - {f"{crossed.subject} {crossed.catalog_number}"})[0]
    by_id = {c.id: c for c in shipped_courses()}
    rec = recommend(crossed, next(enumerate_combinations(crossed)))
    assert expected_hits([other_code, "ZZZZ 9999"], [rec], by_id) == (other_code,)
    assert expected_hits([], [recommend(hit[0], hit[1])], by_id) == ()


FRIDAY_NOON = ExpectedConstraint(kind="blocked_time", days=(Weekday.FR,), start=time(12, 0))


def test_interpretation_ok() -> None:
    stored = {"kind": "blocked_time", "days": ["FR"], "start": "12:00", "end": "23:00"}
    assert interpretation_ok([], plan_with()) is None
    assert interpretation_ok([FRIDAY_NOON], plan_with(constraints=[stored])) is True
    assert interpretation_ok([FRIDAY_NOON], plan_with()) is False
    wrong_day = stored | {"days": ["TH"]}
    assert interpretation_ok([FRIDAY_NOON], plan_with(constraints=[wrong_day])) is False
    extra = {"kind": "no_class_before", "time": "09:00"}
    assert interpretation_ok([FRIDAY_NOON], plan_with(constraints=[stored, extra])) is False


def test_interpretation_needs_exactly_one_match_each() -> None:
    a = {"kind": "blocked_time", "days": ["FR"], "start": "12:00", "end": "14:00"}
    b = {"kind": "blocked_time", "days": ["FR"], "start": "12:00", "end": "17:00"}
    exact = ExpectedConstraint(
        kind="blocked_time", days=(Weekday.FR,), start=time(12), end=time(14)
    )
    assert interpretation_ok([exact], plan_with(constraints=[a])) is True
    assert interpretation_ok([exact], plan_with(constraints=[b])) is False
    assert interpretation_ok([exact, exact], plan_with(constraints=[a, a])) is False


def test_expected_course_must_exist_and_fit(tmp_path: Path) -> None:
    course, _, meeting = timed_courses(1)[0]
    code = f"{course.subject} {course.catalog_number}"
    ok = load_scenario(write_scenario(tmp_path, scenario_data(expected_courses=[code], busy=None)))
    check_expected_courses(ok, shipped_courses())

    missing = load_scenario(
        write_scenario(tmp_path, scenario_data(expected_courses=["ZZZZ 9999"], busy=None))
    )
    with pytest.raises(ScenarioError, match="not in the roster"):
        check_expected_courses(missing, shipped_courses())

    all_week = [weekly(day, "00:00", "23:59") for day in ("MO", "TU", "WE", "TH", "FR", "SA", "SU")]
    never = load_scenario(
        write_scenario(
            tmp_path,
            scenario_data(expected_courses=[code], busy={"weekly": all_week}),
        )
    )
    with pytest.raises(ScenarioError, match="never fits"):
        check_expected_courses(never, shipped_courses())
