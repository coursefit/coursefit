"""The pure mapping between a U0 ``Plan`` and its stored row (FD Q9; BR-PL-8; property P1).

Columns hold what the database queries or indexes. ``state`` holds the rest of the plan as
JSON text written by the U0 models. ``requirement_id`` and ``selection_count`` are derived
copies, rewritten on every save and never read back into the plan.

JSON numbers in ``state`` are parsed as ``Decimal``, so credits round-trip exactly.
"""

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Final
from uuid import UUID

from pydantic import ValidationError

from coursefit_contracts import Plan
from coursefit_platform.errors import StoredPlanInvalid

STATE_FIELDS: Final = frozenset(
    {
        "catalog_year",
        "goal",
        "busy",
        "constraints",
        "preferences",
        "assumption_overrides",
        "interview",
        "selections",
    }
)


@dataclass(frozen=True)
class PlanRow:
    id: UUID
    client_id: UUID
    version: int
    term: str
    requirement_id: str | None
    selection_count: int
    state: str
    created_at: datetime
    last_activity: datetime


def to_row(plan: Plan) -> PlanRow:
    return PlanRow(
        id=plan.id,
        client_id=plan.client_id,
        version=plan.version,
        term=plan.term,
        requirement_id=plan.goal.requirement_id,
        selection_count=len(plan.selections),
        state=plan.model_dump_json(include=set(STATE_FIELDS)),
        created_at=plan.created_at,
        last_activity=plan.last_activity,
    )


def from_row(row: PlanRow) -> Plan:
    """Rebuild and validate the plan; raise ``StoredPlanInvalid`` if it no longer validates."""
    try:
        state: Any = json.loads(row.state, parse_float=Decimal)
        if not isinstance(state, dict) or set(state) - STATE_FIELDS:
            raise StoredPlanInvalid
        return Plan.model_validate(
            {
                **state,
                "id": row.id,
                "client_id": row.client_id,
                "version": row.version,
                "term": row.term,
                "created_at": row.created_at,
                "last_activity": row.last_activity,
            }
        )
    except (ValueError, ValidationError) as error:  # JSONDecodeError is a ValueError
        raise StoredPlanInvalid from error
