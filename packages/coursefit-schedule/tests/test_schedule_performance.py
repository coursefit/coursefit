"""Speed targets NFR-U3-P1 to P4 (nfr-requirements.md), on a developer laptop.

Courses are generated deterministically in the shape of the real SP27 roster: up to 3
enroll groups, a lecture plus discussions or labs, up to 20 sections per component,
meetings on 1-3 weekdays. The plan is at the U0 maximum size.
"""

import os
import random
import time as clock
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, TypeVar
from uuid import uuid4

from coursefit_contracts import (
    Course,
    Meeting,
    Plan,
    Section,
    SectionCombination,
    SectionGroup,
    Weekday,
)
from coursefit_contracts.fixtures import EMPTY_PLAN
from coursefit_schedule import (
    SP27_CALENDAR,
    apply_selection,
    blocked_time,
    explain_infeasibility,
    feasible_options,
)

T = TypeVar("T")

FIRST, LAST = date(2027, 1, 25), date(2027, 5, 11)
PATTERNS = [
    (Weekday.MO, Weekday.WE, Weekday.FR),
    (Weekday.TU, Weekday.TH),
    (Weekday.MO, Weekday.WE),
    (Weekday.FR,),
    (Weekday.WE,),
]


def _meeting(rng: random.Random) -> Meeting:
    start = rng.choice(range(8 * 60, 20 * 60, 5))
    length = rng.choice([50, 75, 110, 115, 170])
    end = min(start + length, 23 * 60 + 59)
    return Meeting(
        days=rng.choice(PATTERNS),
        start_time=time(start // 60, start % 60),
        end_time=time(end // 60, end % 60),
        start_date=FIRST,
        end_date=LAST,
    )


def roster_course(rng: random.Random, n: int, sections_per_component: int | None = None) -> Course:
    number = 100_000 + n * 100
    groups = []
    for g in range(rng.choice([1, 1, 1, 2, 3])):
        components = rng.choice([("LEC",), ("LEC", "DIS"), ("LEC", "LAB"), ("LEC", "DIS", "LAB")])
        sections: list[Section] = []
        for component in components:
            count = 1 if component == "LEC" else sections_per_component or rng.randint(1, 20)
            for _ in range(count):
                number += 1
                sections.append(
                    Section(
                        class_number=number,
                        component=component,
                        section_code=f"{len(sections) + 1:03d}",
                        start_date=FIRST,
                        end_date=date(2027, 5, 22),
                        meetings=(_meeting(rng),),
                    )
                )
        low = Decimal(rng.choice([1, 3, 3, 4]))
        groups.append(
            SectionGroup(
                index=g,
                credits_min=low,
                credits_max=low + rng.choice([0, 0, 0, 3]),
                required_components=components,
                sections=tuple(sections),
            )
        )
    return Course(
        id=f"{700000 + n}-1",
        subject="INFO",
        catalog_number=f"{1000 + n % 9000:04d}",
        title=f"Generated course {n}",
        groups=tuple(groups),
    )


def max_plan(rng: random.Random) -> Plan:
    days = list(Weekday)
    # A heavy but realistic calendar: 100 weekly blocks clustered in evenings (work,
    # clubs), 300 dated blocks mostly early morning with some midday events, so some
    # courses fit and others don't.
    weekly = []
    for i in range(100):
        start = 20 * 60 + (i // 7) * 10
        weekly.append(
            {
                "day": days[i % 7],
                "start": f"{start // 60:02d}:{start % 60:02d}",
                "end": f"{(start + 20) // 60:02d}:{(start + 20) % 60:02d}",
            }
        )
    dated = []
    for i in range(300):
        day = FIRST + timedelta(days=i % 100)
        hour = 12 if i % 10 == 0 else 6
        dated.append(
            {
                "start": f"{day}T{hour:02d}:{(i % 3) * 15:02d}",
                "end": f"{day}T{hour:02d}:{(i % 3) * 15 + 10:02d}",
            }
        )
    constraints = []
    for i in range(20):
        kind = ["blocked_time", "no_class_before", "no_class_after", "exclude_course"][i % 4]
        base: dict[str, Any] = {
            "id": str(uuid4()),
            "source_text": "c",
            "interpretation": f"c{i}",
            "kind": kind,
        }
        if kind == "blocked_time":
            base |= {"days": [days[i % 7].value], "start": "05:00", "end": "05:30"}
        elif kind == "no_class_before":
            base |= {"time": "06:00"}
        elif kind == "no_class_after":
            base |= {"time": "23:30"}
        else:
            base |= {"course_id": f"{900000 + i}-1"}
        constraints.append(base)
    selections = []
    for i in range(10):
        lec = Section(
            class_number=50_000 + i,
            component="LEC",
            section_code="001",
            start_date=FIRST,
            end_date=date(2027, 5, 22),
            meetings=(
                Meeting(
                    days=(Weekday.SA,),
                    start_time=time(6 + i),
                    end_time=time(6 + i, 30),
                    start_date=FIRST,
                    end_date=LAST,
                ),
            ),
        )
        combo = SectionCombination.build(f"{600000 + i}-1", 0, [lec])
        selections.append(
            {
                "course_id": combo.course_id,
                "combination": combo.model_dump(mode="json"),
                "credits": 1,
            }
        )
    data = EMPTY_PLAN.model_dump(mode="json")
    data["goal"] = {"target_credits": 30, "per_course_credit_limit": 6}
    data["busy"] = {"weekly": weekly, "dated": dated}
    data["constraints"] = constraints
    data["selections"] = selections
    _ = rng
    return Plan.model_validate(data)


# Targets are for a developer laptop (nfr-requirements.md). Shared CI runners are slower
# and noisier, so CI sets COURSEFIT_PERF_FACTOR=2: still a regression check, without
# flaking at the threshold. Timings are the best of 3 runs to remove one-off noise.
PERF_FACTOR = float(os.environ.get("COURSEFIT_PERF_FACTOR", "1"))
RUNS = 3


def _timed(fn: Callable[[], T]) -> tuple[T, float]:
    """Run ``fn`` RUNS times; return its result and the fastest time in seconds."""
    best = float("inf")
    result: T | None = None
    for _ in range(RUNS):
        start = clock.perf_counter()
        result = fn()
        best = min(best, clock.perf_counter() - start)
    assert result is not None
    return result, best


def _budget(seconds: float) -> float:
    return seconds * PERF_FACTOR


def test_p1_feasibility_for_500_candidates_under_1s() -> None:
    rng = random.Random(2027)
    courses = [roster_course(rng, n) for n in range(500)]
    plan = max_plan(rng)

    def run() -> int:
        blocked = blocked_time(plan, SP27_CALENDAR)
        return sum(1 for c in courses if feasible_options(c, plan, blocked, limit=1).total)

    fits, seconds = _timed(run)
    assert 0 < fits < 500  # the workload is mixed, not trivially all-or-nothing
    assert seconds < _budget(1.0), f"{seconds:.2f}s (factor {PERF_FACTOR})"


def test_p2_explanation_over_500_candidates_under_5s() -> None:
    rng = random.Random(2028)
    courses = [roster_course(rng, n) for n in range(500)]
    plan = max_plan(rng)
    result, seconds = _timed(lambda: explain_infeasibility(courses, plan, SP27_CALENDAR))
    assert result
    assert seconds < _budget(5.0), f"{seconds:.2f}s (factor {PERF_FACTOR})"


def test_p3_one_selection_under_50ms() -> None:
    rng = random.Random(2029)
    plan = max_plan(rng).model_copy(update={"selections": ()})
    plan = Plan.model_validate(plan.model_dump())
    course = roster_course(rng, 1, sections_per_component=3)
    blocked = blocked_time(plan, SP27_CALENDAR)
    options = feasible_options(course, plan, blocked, limit=1)
    if options.total == 0:  # pick an empty plan if this course happens not to fit
        plan = EMPTY_PLAN.model_copy(update={"goal": plan.goal})
        options = feasible_options(course, plan, blocked_time(plan, SP27_CALENDAR), limit=1)
    combo = options.combinations[0]
    credits = course.groups[combo.group_index].credits_min
    _, seconds = _timed(lambda: apply_selection(plan, course, combo.id, credits, SP27_CALENDAR))
    assert seconds < _budget(0.05), f"{seconds * 1000:.1f}ms (factor {PERF_FACTOR})"


def test_p4_large_course_under_50ms() -> None:
    rng = random.Random(2030)
    course = Course(
        id="777777-1",
        subject="BIOG",
        catalog_number="1500",
        title="Large lab course",
        groups=(
            SectionGroup(
                index=0,
                credits_min=Decimal(4),
                credits_max=Decimal(4),
                required_components=("LEC", "DIS", "LAB"),
                sections=tuple(
                    Section(
                        class_number=10_000 + i,
                        component="LEC" if i == 0 else ("DIS" if i <= 20 else "LAB"),
                        section_code=f"{i:03d}",
                        start_date=FIRST,
                        end_date=date(2027, 5, 22),
                        meetings=(_meeting(rng),),
                    )
                    for i in range(41)
                ),
            ),
        ),
    )
    blocked = blocked_time(EMPTY_PLAN, SP27_CALENDAR)
    result, seconds = _timed(lambda: feasible_options(course, EMPTY_PLAN, blocked, limit=50))
    assert result.total > 0
    assert seconds < _budget(0.05), f"{seconds * 1000:.1f}ms (factor {PERF_FACTOR})"
    _ = datetime
