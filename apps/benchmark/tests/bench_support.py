"""Shared builders for U8 tests. No network, no key, no cost (NFR-U8-M1)."""

import asyncio
from collections.abc import Callable
from copy import deepcopy
from datetime import time
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from coursefit_bench.scenarios import Scenario, load_scenarios
from coursefit_bench.snapshot import load_snapshot
from coursefit_contracts import Course, Meeting, Recommendation, SectionCombination, Weekday
from coursefit_contracts._base import ContractModel
from coursefit_cornell.catalog import FileRuleCatalog
from coursefit_recommend import AttemptUsage, ModelResult, ModelUnavailable
from coursefit_recommend.budget import TurnBudget
from coursefit_recommend.model_types import (
    ConstraintProposal,
    FollowUp,
    Interpretation,
    PromptPayload,
    RankedItem,
    Ranking,
    SearchTerms,
    TaskName,
)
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


# ---------------------------------------------------------------- scripted model
Reply = Callable[[TaskName, int], ContractModel | BaseException]
OnAttempt = Callable[[TaskName, AttemptUsage], None]


class ScriptGateway:
    """A fake model that answers from ``reply(task, call_number)`` and reports usage.

    Unlike ``FakeModelGateway``, it reports each attempt to ``on_attempt`` with a cost, so
    cost and fallback checks can be tested. ``answered_by`` simulates another model answering.
    """

    def __init__(
        self,
        reply: Reply,
        on_attempt: OnAttempt,
        *,
        model_id: str = "fake/model",
        cost: float | None = 0.001,
        answered_by: str | None = None,
    ) -> None:
        self._reply = reply
        self._on_attempt = on_attempt
        self._model = answered_by or model_id
        self._cost = cost
        self.calls: list[TaskName] = []

    async def complete_structured[T: ContractModel](
        self,
        task: TaskName,
        prompt: PromptPayload,
        schema: type[T],
        *,
        budget: TurnBudget,
        allow_fallback: bool = True,
    ) -> ModelResult[T]:
        self.calls.append(task)
        response = self._reply(task, len(self.calls))
        await asyncio.sleep(0)  # yield like a network call, so a cancellation lands here
        failed = isinstance(response, BaseException)
        self._on_attempt(
            task,
            AttemptUsage(
                self._model,
                "provider_error" if failed else "success",
                1.0,
                False,
                100,
                20,
                self._cost,
            ),
        )
        if isinstance(response, BaseException):
            raise response
        return ModelResult(schema.model_validate(response.model_dump()), self._model, 1.0)


def scripted(*steps: tuple[TaskName, ContractModel | BaseException]) -> Reply:
    """Replies in order; asserts the task matches. Past the end, the model is unavailable."""

    def reply(task: TaskName, n: int) -> ContractModel | BaseException:
        if n > len(steps):
            return ModelUnavailable()
        expected, response = steps[n - 1]
        if expected != task:
            raise AssertionError(f"call {n}: expected {expected}, received {task}")
        return response

    return reply


# ---------------------------------------------------------------- shared scripts


FR = Weekday.FR


@cache
def catalog() -> FileRuleCatalog:
    return FileRuleCatalog.from_file(RULE_FILE)


@cache
def scenarios() -> dict[str, Scenario]:
    return {s.id: s for s in load_scenarios(SHIPPED_SCENARIOS)}


def course(code: str) -> Course:
    subject, number = code.split()
    return next(c for c in shipped_courses() if (c.subject, c.catalog_number) == (subject, number))


def rank(code: str) -> Ranking:
    target = course(code)
    quote = " ".join(target.description.split()[:6])
    return Ranking(
        items=(
            RankedItem(
                course_id=target.id, explanation="Fits your interests.", evidence_quotes=(quote,)
            ),
        )
    )


def friday(end: time) -> ConstraintProposal:
    return ConstraintProposal(
        operation="add",
        kind="blocked_time",
        days=(FR,),
        start=time(12),
        end=end,
        interpretation="Busy every Friday afternoon",
    )


S1_STEPS: tuple[tuple[TaskName, ContractModel | BaseException], ...] = (
    (
        "interpret",
        Interpretation(
            interests=("data",),
            constraint_ops=(friday(time(23, 59)),),
            notes=("Read as: busy every Friday from 12:00",),
        ),
    ),
    ("follow_up", FollowUp(question="Do you prefer morning classes?", why_it_matters="Sections")),
    ("interpret", Interpretation(answered_question=True, wants_results=True)),
    ("expand_terms", SearchTerms(terms=("data science",))),
    ("rank", rank("INFO 2950")),
)
