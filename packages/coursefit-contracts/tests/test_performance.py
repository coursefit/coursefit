"""NFR-U0-P1: validating and serializing a maximum-size plan stays well under 50 ms."""

import os
import time
from datetime import timedelta
from uuid import uuid4

from coursefit_contracts import Plan, SectionCombination
from coursefit_contracts.fixtures import BUSY_PLAN, COURSES, LECTURE_WITH_LAB


def _max_plan_json() -> str:
    data = BUSY_PLAN.model_dump(mode="json")
    weekly = data["busy"]["weekly"][0]
    dated = data["busy"]["dated"][0]
    data["busy"] = {"weekly": [weekly] * 100, "dated": [dated] * 300}
    constraint = data["constraints"][0]
    data["constraints"] = [constraint | {"id": str(uuid4())} for _ in range(20)]
    selections = []
    for course in COURSES[:10]:
        group = course.groups[0]
        sections = [
            next(s for s in group.sections if s.component == c) for c in group.required_components
        ]
        combo = SectionCombination.build(course.id, 0, sections)
        selections.append(
            {"course_id": course.id, "combination": combo.model_dump(mode="json"), "credits": 1}
        )
    data["selections"] = selections
    assert LECTURE_WITH_LAB.id in {s["course_id"] for s in selections}
    return Plan.model_validate(data).model_dump_json()


def test_max_plan_validates_and_serializes_quickly() -> None:
    payload = _max_plan_json()
    runs = 20
    start = time.perf_counter()
    for _ in range(runs):
        Plan.model_validate_json(payload).model_dump_json()
    per_run = timedelta(seconds=(time.perf_counter() - start) / runs)
    factor = float(os.environ.get("COURSEFIT_PERF_FACTOR", "1"))  # 2 on shared CI runners
    assert per_run < timedelta(milliseconds=50) * factor, per_run
