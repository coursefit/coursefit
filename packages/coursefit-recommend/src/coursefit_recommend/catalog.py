"""Resolve U2 eligibility against the same roster snapshot used for retrieval."""

from dataclasses import dataclass

from coursefit_contracts import Assumption, Course, Plan, RequirementSummary
from coursefit_cornell.catalog import RuleCatalog
from coursefit_cornell.roster import listing_key, listing_keys
from coursefit_recommend.errors import UnsupportedRequirement


@dataclass(frozen=True)
class EligibleCourse:
    course: Course
    requirement: RequirementSummary | None = None
    assumptions: tuple[Assumption, ...] = ()


def eligible_courses(
    courses: list[Course], plan: Plan, catalog: RuleCatalog
) -> dict[str, EligibleCourse]:
    requirement_id = plan.goal.requirement_id
    if requirement_id is None:
        return {course.id: EligibleCourse(course) for course in courses}
    rule = catalog.get(requirement_id)
    summary = next(
        (item for item in catalog.list_supported(plan.catalog_year) if item.id == requirement_id),
        None,
    )
    if rule is None or summary is None:
        raise UnsupportedRequirement()
    keys = {listing_key(key) for key in catalog.eligible_course_ids(rule)}
    overrides = {override.key: override.holds for override in plan.assumption_overrides}
    eligible: dict[str, EligibleCourse] = {}
    for course in courses:
        if not keys.intersection(listing_keys(course)):
            continue
        match = catalog.match(rule, course, overrides)
        if match.matched:
            eligible[course.id] = EligibleCourse(course, summary, match.assumptions)
    return eligible
