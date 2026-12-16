"""Scenario files (domain-entities.md §1; BR-SCN-1, 2, 4, 5; NFR-U8-S3).

One YAML file per scenario in ``benchmark/scenarios/``. Files are read with
``yaml.safe_load`` and validated with models that reject unknown fields. ``goal`` and
``busy`` must pass the same U0 input models the services use (BR-SCN-2). Every file is
checked before any model call; one bad file stops the benchmark (BR-SCN-1).
"""

import re
from datetime import time as Clock
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

import yaml
from pydantic import Field, StringConstraints, ValidationError, field_validator

from coursefit_bench.errors import ScenarioError
from coursefit_contracts import BusySet, SetBusyBlocksInput, StartPlanInput
from coursefit_contracts._base import ContractModel
from coursefit_contracts.tools.inputs import Message
from coursefit_contracts.values import Days

DEFAULT_SCENARIOS_DIR = Path("benchmark/scenarios")
MAX_SCENARIO_BYTES = 64 * 1024
DEFAULT_GOAL = StartPlanInput(term="SP27", target_credits=Decimal(15))
"""Used when a scenario sets no goal: SP27, 15 credits, no requirement."""

_PLACEHOLDER_PLAN = UUID(int=0)
_ID = re.compile(r"S[0-9]{1,2}")

Keyword = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=60)
]
Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
CourseCode = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Z]{2,6} [0-9]{4}[A-Z]?$")
]


class ScriptedAnswer(ContractModel):
    keywords: tuple[Keyword, ...] = Field(min_length=1, max_length=10)
    answer: Message


class StudentProfile(ContractModel):
    answers: tuple[ScriptedAnswer, ...] = Field(min_length=1, max_length=20)
    default_answer: Message = "No strong preference."


class ExpectedConstraint(ContractModel):
    """A binding constraint the plan should hold after the last message (BR-CHK-5).

    A field left out (null) is not compared.
    """

    kind: Literal["blocked_time", "no_class_before", "no_class_after", "exclude_course"]
    days: Days | None = None
    start: Clock | None = None
    end: Clock | None = None
    time: Clock | None = None


class Scenario(ContractModel):
    id: Annotated[str, StringConstraints(pattern=r"^S[0-9]{1,2}$")]
    title: Line
    story_refs: tuple[Annotated[str, StringConstraints(pattern=r"^US-[0-9]+\.[0-9]+$")], ...] = (
        Field(default=(), max_length=10)
    )
    goal: StartPlanInput | None = None
    busy: BusySet | None = None
    messages: tuple[Message, ...] = Field(min_length=1, max_length=3)
    profile: StudentProfile
    expected_courses: tuple[CourseCode, ...] = Field(default=(), max_length=10)
    expected_constraints: tuple[ExpectedConstraint, ...] = Field(default=(), max_length=10)

    @field_validator("busy")
    @classmethod
    def _busy_is_valid_tool_input(cls, busy: BusySet | None) -> BusySet | None:
        """BR-SCN-2: the same limits and checks as the ``set_busy_blocks`` tool."""
        if busy is not None:
            SetBusyBlocksInput(plan_id=_PLACEHOLDER_PLAN, weekly=busy.weekly, dated=busy.dated)
        return busy

    @property
    def start_input(self) -> StartPlanInput:
        return self.goal or DEFAULT_GOAL


def _id_order(scenario_id: str) -> tuple[int, str]:
    digits = scenario_id[1:]
    return (int(digits), scenario_id) if digits.isdigit() else (10**6, scenario_id)


def _field(error_loc: tuple[int | str, ...]) -> str:
    return ".".join(str(part) for part in error_loc) or "top level"


def load_scenario(path: Path) -> Scenario:
    """Read one file. Errors name the file and the field, never the content."""
    name = path.name
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise ScenarioError(f"scenario {name}: cannot be read") from exc
    if len(data) > MAX_SCENARIO_BYTES:
        raise ScenarioError(f"scenario {name}: larger than {MAX_SCENARIO_BYTES} bytes")
    try:
        raw = yaml.safe_load(data)
    except yaml.YAMLError:
        raise ScenarioError(f"scenario {name}: not valid YAML") from None
    if not isinstance(raw, dict):
        raise ScenarioError(f"scenario {name}: expected a mapping at the top level")
    try:
        scenario = Scenario.model_validate(raw)
    except ValidationError as exc:
        first = exc.errors()[0]
        raise ScenarioError(f"scenario {name}: {_field(first['loc'])}: {first['type']}") from None
    if scenario.id != path.stem:
        raise ScenarioError(f"scenario {name}: id must match the file name")
    return scenario


def load_scenarios(directory: Path, ids: list[str] | None = None) -> tuple[Scenario, ...]:
    """Load and validate every scenario file, then select ``ids`` (BR-SCN-1, BR-SCN-5).

    Every file is validated even when only some are selected, so a broken file is found
    before money is spent. The result is in ID order (S1, S2, ..., S10).
    """
    if not directory.is_dir():
        raise ScenarioError(f"scenario folder {directory.name}: not found")
    files = sorted(directory.glob("*.yaml"))
    if not files:
        raise ScenarioError(f"scenario folder {directory.name}: no .yaml files")
    loaded = {s.id: s for s in (load_scenario(path) for path in files)}
    if ids is None:
        chosen = list(loaded)
    else:
        unknown = [i for i in ids if i not in loaded]
        if unknown:
            shown = ", ".join(sorted(u for u in unknown if _ID.fullmatch(u))) or "(invalid ID)"
            raise ScenarioError(f"unknown scenario ID: {shown}")
        chosen = list(dict.fromkeys(ids))
    return tuple(loaded[i] for i in sorted(chosen, key=_id_order))
