"""Checks on a finished run (BR-CHK-1 to 5) and on scenario expectations (BR-SCN-3).

Hard constraints are re-checked with U3 on the plan as stored after the run, the same
check as U5's scenario tests (BR-CHK-1). Relevance and interpretation are signals for
reading the report, not violations (BR-CHK-4, 5).
"""

from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from datetime import time as Clock
from uuid import UUID

from coursefit_bench.errors import ScenarioError
from coursefit_bench.records import Violation
from coursefit_bench.scenarios import ExpectedConstraint, Scenario
from coursefit_contracts import Course, Plan, Recommendation
from coursefit_schedule import SP27_CALENDAR, blocked_time, check_combination, feasible_combinations
from coursefit_schedule.combinations import FitResult

_DETAIL = 300


def course_code(subject: str, number: str) -> str:
    return f"{subject} {number}"


def listing_codes(course: Course) -> set[str]:
    """The course's own code and every cross-listing (BR-CHK-4)."""
    codes = {course_code(course.subject, course.catalog_number)}
    codes.update(course_code(k.subject, k.catalog_number) for k in course.cross_listings)
    return codes


def _fit_detail(fit: FitResult) -> str:
    if fit.excluded_by is not None:
        return f"excluded by {fit.excluded_by.label}"
    if fit.internal_overlap:
        return "its own sections overlap"
    if fit.conflicts:
        first = fit.conflicts[0]
        start = first.when.start.strftime("%a %H:%M")
        return f"class {first.class_number} at {start} overlaps {first.source.label}"
    if fit.tba_sections:
        return f"class {fit.tba_sections[0]} has no fixed time"
    return "does not fit"


def check_hard_constraints(
    shortlist: Sequence[Recommendation], plan: Plan, courses: Mapping[str, Course]
) -> list[Violation]:
    """BR-CHK-1 and 2: every item is in the roster and its combination fits the stored plan."""
    violations: list[Violation] = []
    for rec in shortlist:
        if rec.course_id not in courses:
            violations.append(
                Violation(kind="not_in_roster", course_id=rec.course_id, detail="not in snapshot")
            )
            continue
        blocked = blocked_time(plan, SP27_CALENDAR, ignore_course=rec.course_id)
        fit = check_combination(rec.recommended_combination, blocked)
        if not fit.ok:
            violations.append(
                Violation(
                    kind="hard_constraint",
                    course_id=rec.course_id,
                    detail=_fit_detail(fit)[:_DETAIL],
                )
            )
    return violations


def check_fallback(model_id: str, answering_models: Iterable[str]) -> list[Violation]:
    """BR-CHK-3: every attempt must be answered by the run's own model."""
    return [
        Violation(kind="fallback_used", detail=f"answered by {other}"[:_DETAIL])
        for other in sorted(set(answering_models) - {model_id})
    ]


def expected_hits(
    expected: Sequence[str], shortlist: Sequence[Recommendation], courses: Mapping[str, Course]
) -> tuple[str, ...]:
    """BR-CHK-4: expected codes on the shortlist, by subject and number with cross-listings."""
    listed: set[str] = set()
    for rec in shortlist:
        course = courses.get(rec.course_id)
        listed |= listing_codes(course) if course else {course_code(rec.subject, rec.number)}
    return tuple(code for code in expected if code in listed)


def _matches(expected: ExpectedConstraint, stored: object) -> bool:
    if getattr(stored, "kind", None) != expected.kind:
        return False
    if expected.days is not None and set(getattr(stored, "days", ())) != set(expected.days):
        return False
    return all(
        want is None or getattr(stored, name, None) == want
        for name, want in (
            ("start", expected.start),
            ("end", expected.end),
            ("time", expected.time),
        )
    )


def interpretation_ok(expected: Sequence[ExpectedConstraint], plan: Plan) -> bool | None:
    """BR-CHK-5: each expectation matches exactly one stored constraint, and none is extra.

    None when the scenario expects nothing.
    """
    if not expected:
        return None
    if len(plan.constraints) != len(expected):
        return False
    used: set[int] = set()
    for want in expected:
        hits = [i for i, c in enumerate(plan.constraints) if i not in used and _matches(want, c)]
        if len(hits) != 1:
            return False
        used.add(hits[0])
    return True


def _as_constraint(index: int, want: ExpectedConstraint) -> dict[str, object]:
    """A stand-in constraint for BR-SCN-3. Unset times widen to the whole day."""
    base: dict[str, object] = {
        "id": UUID(int=index + 1),
        "kind": want.kind,
        "source_text": "scenario expectation",
        "interpretation": "scenario expectation",
    }
    if want.kind == "blocked_time":
        base |= {
            "days": want.days or (),
            "start": want.start or Clock(0, 0),
            "end": want.end or Clock(23, 59),
        }
    elif want.kind in ("no_class_before", "no_class_after"):
        base |= {"days": want.days or (), "time": want.time}
    return base


def expectation_plan(scenario: Scenario) -> Plan:
    """The scenario's busy blocks plus its expected constraints, as a stored plan would hold."""
    now = datetime.now(UTC)
    return Plan.model_validate(
        {
            "id": UUID(int=1),
            "client_id": UUID(int=1),
            "goal": scenario.start_input.model_dump(exclude={"term"}),
            "busy": (scenario.busy.model_dump() if scenario.busy else {}),
            "constraints": [
                _as_constraint(i, c)
                for i, c in enumerate(scenario.expected_constraints)
                if c.kind != "exclude_course"
            ],
            "created_at": now,
            "last_activity": now,
        }
    )


def check_expected_courses(scenario: Scenario, courses: Sequence[Course]) -> None:
    """BR-SCN-3: each expected course exists and has at least one fitting combination."""
    by_code: dict[str, list[Course]] = {}
    for course in courses:
        for code in listing_codes(course):
            by_code.setdefault(code, []).append(course)
    blocked = blocked_time(expectation_plan(scenario), SP27_CALENDAR)
    for code in scenario.expected_courses:
        found = by_code.get(code)
        if not found:
            raise ScenarioError(
                f"scenario {scenario.id}: expected course {code} is not in the roster"
            )
        if not any(feasible_combinations(c, blocked, limit=1).total for c in found):
            raise ScenarioError(
                f"scenario {scenario.id}: expected course {code} never fits the scenario's busy "
                "blocks and expected constraints"
            )
