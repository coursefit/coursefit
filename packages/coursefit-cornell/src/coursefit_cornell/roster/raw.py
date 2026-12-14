"""Raw Class Roster API v2.0 shapes (field-mapping.md; C5 domain-entities.md).

These models use ``extra="ignore"``: the roster sends many fields C5 doesn't use and may
add more, so unknown fields are dropped rather than rejected. This is the one deliberate
difference from U0's ``extra="forbid"``, because it reads an external source.
Field names match the roster's JSON keys.
"""

from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError


class _Raw(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class RawMeeting(_Raw):
    pattern: str | None = None
    timeStart: str | None = None
    timeEnd: str | None = None
    startDt: str | None = None
    endDt: str | None = None


class RawSection(_Raw):
    classNbr: int
    ssrComponent: str
    section: str
    instructionMode: str | None = None
    instrModeDescr: str | None = None
    startDt: str
    endDt: str
    meetings: list[RawMeeting] = []


class RawCombination(_Raw):
    subject: str
    catalogNbr: str


class RawGroup(_Raw):
    unitsMinimum: float
    unitsMaximum: float
    componentsRequired: list[str]
    componentsOptional: list[str] = []
    sessionCode: str | None = None
    simpleCombinations: list[RawCombination] = []
    classSections: list[RawSection]


class RawClass(_Raw):
    crseId: int
    crseOfferNbr: int
    subject: str
    catalogNbr: str
    titleLong: str | None = None
    titleShort: str | None = None
    description: str | None = None
    catalogPrereq: str | None = None
    catalogCoreq: str | None = None
    catalogEnrollmentPriority: str | None = None
    catalogForbiddenOverlaps: str | None = None
    enrollGroups: list[RawGroup]


def parse_raw_class(obj: Mapping[str, Any]) -> RawClass:
    """Parse one class object from a roster response.

    Raises ``MappingError(SkipReason.BAD_RAW)`` if the object lacks the fields C5 needs,
    so one malformed class is skipped without failing its whole subject.
    """
    from coursefit_cornell.roster.mapping import MappingError, SkipReason

    try:
        return RawClass.model_validate(obj)
    except ValidationError as exc:
        raise MappingError(SkipReason.BAD_RAW) from exc
