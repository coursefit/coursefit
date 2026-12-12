"""Small helpers for building test plans from the U0 fixtures."""

from typing import Any
from uuid import uuid4

from coursefit_contracts import Plan
from coursefit_contracts.fixtures import EMPTY_PLAN


def plan_with(
    base: Plan = EMPTY_PLAN,
    *,
    weekly: list[dict[str, Any]] | None = None,
    dated: list[dict[str, Any]] | None = None,
    constraints: list[dict[str, Any]] | None = None,
    target: int | str | None = None,
    limit: int | str | None = None,
) -> Plan:
    """A validated copy of ``base`` with the given busy time, constraints, or credit goal."""
    data = base.model_dump(mode="json")
    if weekly is not None or dated is not None:
        data["busy"] = {"weekly": weekly or [], "dated": dated or []}
    if constraints is not None:
        data["constraints"] = [
            {"id": str(uuid4()), "source_text": "test", "interpretation": "test"} | c
            for c in constraints
        ]
    if target is not None:
        data["goal"]["target_credits"] = target
    if limit is not None:
        data["goal"]["per_course_credit_limit"] = limit
    return Plan.model_validate(data)


def weekly(day: str, start: str, end: str, **extra: Any) -> dict[str, Any]:
    return {"day": day, "start": start, "end": end} | extra


def dated(start: str, end: str) -> dict[str, Any]:
    return {"start": start, "end": end}
