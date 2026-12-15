"""Step 12: U5 adds no logs or metrics (NFR-U5-S2, NFR Design §5)."""

import logging
from pathlib import Path

import pytest
from u5_support import RULES, new_plan, ranked

from coursefit_contracts import SayInput, SectionCombination, SelectCourseInput
from coursefit_contracts.fixtures import ASYNC_ONLY, CLIENT_ID, LECTURE_WITH_LAB
from coursefit_cornell.roster import InMemoryRosterRepository
from coursefit_planning import PlanningServices
from coursefit_platform.testing import InMemoryPlanRepository
from coursefit_recommend import FakeModelGateway
from coursefit_recommend.model_types import Interpretation

SOURCE = Path(__file__).resolve().parents[1] / "src" / "coursefit_planning"


def test_the_package_never_creates_a_logger_or_emits_a_metric() -> None:
    for path in SOURCE.glob("*.py"):
        text = path.read_text()
        for forbidden in ("import logging", "get_logger", "emit_metric", "print("):
            assert forbidden not in text, f"{path.name} uses {forbidden}"


async def test_a_turn_and_a_selection_leave_no_planning_log_records(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    gateway = FakeModelGateway(
        [
            ("interpret", Interpretation(wants_results=True)),
            ("rank", ranked(LECTURE_WITH_LAB.id, "data analysis in Python")),
            ("rank", ranked(ASYNC_ONLY.id, "online communities")),
        ]
    )
    plans = InMemoryPlanRepository()
    services = PlanningServices.build(
        plans, InMemoryRosterRepository([LECTURE_WITH_LAB, ASYNC_ONLY]), RULES, gateway
    )
    plan = await new_plan(plans)
    await services.conversation.say(
        CLIENT_ID, SayInput(plan_id=plan.id, message="secret student text"), deadline=1e12
    )
    lab = LECTURE_WITH_LAB.groups[0].sections
    await services.selection.select_course(
        CLIENT_ID,
        SelectCourseInput(
            plan_id=plan.id,
            course_id=LECTURE_WITH_LAB.id,
            combination_id=SectionCombination.build(LECTURE_WITH_LAB.id, 0, [lab[0], lab[2]]).id,
        ),
        deadline=1e12,
    )
    assert not [r for r in caplog.records if r.name.startswith("coursefit_planning")]
    assert "secret student text" not in caplog.text
