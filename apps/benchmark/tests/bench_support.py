"""Shared builders for U8 tests. No network, no key, no cost (NFR-U8-M1)."""

from copy import deepcopy
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from coursefit_bench.snapshot import load_snapshot
from coursefit_contracts import Course, Meeting, Recommendation, SectionCombination
from coursefit_schedule.combinations import enumerate_combinations

REPO = Path(__file__).parents[3]
SHIPPED_SCENARIOS = REPO / "benchmark" / "scenarios"
SHIPPED_SNAPSHOT = REPO / "benchmark" / "data" / "roster-SP27.json"
RULE_FILE = REPO / "rules" / "2026-27.yaml"

BASE_SCENARIO: dict[str, Any] = {
    "id": "S1",
    "title": "Busy schedule plus a plain-language constraint",
    "story_refs": ["US-2.4", "US-4.1"],
    "busy": {"weekly": [{"day": "MO", "start": "09:00", "end": "11:00"}]},
    "messages": ["I work Fridays after noon, and I'm interested in data analysis."],
    "profile": {
        "answers": [
            {"keywords": ["time", "morning"], "answer": "I prefer afternoons."},
            {"keywords": ["workload", "hours"], "answer": "A moderate workload."},
        ],
        "default_answer": "No strong preference.",
    },
    "expected_courses": [],
    "expected_constraints": [{"kind": "blocked_time", "days": ["FR"], "start": "12:00"}],
}


def scenario_data(**changes: Any) -> dict[str, Any]:
    data = deepcopy(BASE_SCENARIO)
    data.update(changes)
    return data


def write_scenario(folder: Path, data: dict[str, Any], name: str | None = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name or data['id']}.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    return path


# ---------------------------------------------------------------- courses and shortlists


@cache
def shipped_courses() -> tuple[Course, ...]:
    return load_snapshot(SHIPPED_SNAPSHOT).courses


def recommend(course: Course, combo: SectionCombination) -> Recommendation:
    group = course.groups[combo.group_index]
    return Recommendation(
        course_id=course.id,
        subject=course.subject,
        number=course.catalog_number,
        title=course.title,
        credits_min=group.credits_min,
        credits_max=group.credits_max,
        assumed_credits=max(group.credits_min, min(group.credits_max, Decimal(3))),
        recommended_combination=combo,
        other_feasible_count=0,
        explanation="A test recommendation.",
    )


def timed_combo(course: Course) -> tuple[SectionCombination, Meeting] | None:
    """A combination whose sections all have fixed times, and one of its meetings."""
    for combo in enumerate_combinations(course):
        meetings = [m for s in combo.sections for m in s.meetings]
        if (
            meetings
            and not any(s.is_async for s in combo.sections)
            and all(m.days and m.start_time and m.end_time for m in meetings)
        ):
            return combo, meetings[0]
    return None


def timed_courses(limit: int = 40) -> list[tuple[Course, SectionCombination, Meeting]]:
    found = []
    for course in shipped_courses():
        hit = timed_combo(course)
        if hit:
            found.append((course, *hit))
        if len(found) == limit:
            break
    return found
