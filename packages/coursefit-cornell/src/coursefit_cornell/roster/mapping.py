"""The recorded SP27 field mapping: roster JSON to U0 ``Course`` (field-mapping.md, FR-7.5).

Rules BR-C5-MP-1 to MP-9. Pure functions: the same input always gives the same result.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from pydantic import ValidationError

from coursefit_contracts import (
    Course,
    CourseKey,
    Meeting,
    Section,
    SectionGroup,
    Term,
    Weekday,
)
from coursefit_cornell.roster.raw import RawClass, RawGroup, RawMeeting, RawSection

FIELD_MAP_VERSION = "SP27-2026-12-12"


@dataclass(frozen=True, slots=True)
class FieldMap:
    """Mapping settings that could change between terms."""

    version: str
    async_modes: frozenset[str]


SP27_FIELD_MAP = FieldMap(version=FIELD_MAP_VERSION, async_modes=frozenset({"AD"}))
"""SP27: only instruction mode ``AD`` (Distance Learning-Asynchronous) is asynchronous."""


class SkipReason(StrEnum):
    """Why a class was skipped during a refresh (counted, never logged with content)."""

    BAD_RAW = "bad_raw"
    BAD_COURSE_ID = "bad_course_id"
    BAD_CATALOG_NUMBER = "bad_catalog_number"
    BAD_TIME = "bad_time"
    BAD_PATTERN = "bad_pattern"
    BAD_DATE = "bad_date"
    BAD_CREDITS = "bad_credits"
    BAD_COMPONENT = "bad_component"
    INVALID_MODEL = "invalid_model"


class MappingError(ValueError):
    """A roster class that can't become a valid ``Course`` (C5 FD Q3)."""

    def __init__(self, reason: SkipReason) -> None:
        super().__init__(reason.value)
        self.reason = reason


# ---------------------------------------------------------------- value parsers
_TIME = re.compile(r"^(0[1-9]|1[0-2]):([0-5][0-9])(AM|PM)$")


def parse_time(value: str) -> time:
    """``"02:55PM"`` -> 14:55 (BR-C5-MP-4). 12:xxAM is 00:xx and 12:xxPM is 12:xx."""
    match = _TIME.match(value)
    if not match:
        raise MappingError(SkipReason.BAD_TIME)
    hour = int(match.group(1)) % 12 + (12 if match.group(3) == "PM" else 0)
    return time(hour, int(match.group(2)))


def format_time(value: time) -> str:
    """The inverse of :func:`parse_time`, in the roster's zero-padded form."""
    hour = value.hour % 12 or 12
    return f"{hour:02d}:{value.minute:02d}{'PM' if value.hour >= 12 else 'AM'}"


_DAY_CODES: dict[str, Weekday] = {
    "M": Weekday.MO,
    "T": Weekday.TU,
    "W": Weekday.WE,
    "R": Weekday.TH,
    "F": Weekday.FR,
    "S": Weekday.SA,
    "Su": Weekday.SU,
}
_CODE_FOR_DAY = {day: code for code, day in _DAY_CODES.items()}


def parse_pattern(value: str) -> tuple[Weekday, ...]:
    """``"MWF"`` -> (MO, WE, FR); ``"SSu"`` -> (SA, SU) (BR-C5-MP-5).

    ``Su`` is Sunday and a lone ``S`` is Saturday; ``R`` is Thursday.
    """
    days: list[Weekday] = []
    i = 0
    while i < len(value):
        if value.startswith("Su", i):
            days.append(Weekday.SU)
            i += 2
        elif value[i] in _DAY_CODES:
            days.append(_DAY_CODES[value[i]])
            i += 1
        else:
            raise MappingError(SkipReason.BAD_PATTERN)
    if not days:
        raise MappingError(SkipReason.BAD_PATTERN)
    return tuple(days)


def format_pattern(days: tuple[Weekday, ...]) -> str:
    """The inverse of :func:`parse_pattern` for days in Monday-to-Sunday order."""
    return "".join(_CODE_FOR_DAY[day] for day in days)


def parse_date(value: str | None) -> date:
    """``"01/25/2027"`` -> 2027-01-25."""
    try:
        return datetime.strptime(value or "", "%m/%d/%Y").date()
    except ValueError as exc:
        raise MappingError(SkipReason.BAD_DATE) from exc


def parse_credits(value: float) -> Decimal:
    """Roster float -> Decimal; must be a multiple of 0.25 within 0-30 (BR-C5-MP-8)."""
    try:
        credits = Decimal(str(value))
    except InvalidOperation as exc:
        raise MappingError(SkipReason.BAD_CREDITS) from exc
    if not credits.is_finite() or credits < 0 or credits > 30 or (credits * 4) % 1 != 0:
        raise MappingError(SkipReason.BAD_CREDITS)
    return credits


_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def clean_text(value: str | None, limit: int) -> str:
    """Trim, remove control characters other than newline and tab, cap at ``limit`` (BR-C5-MP-7)."""
    text = _CONTROL.sub("", value or "").strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


# ---------------------------------------------------------------- structure
_COURSE_ID = re.compile(r"^[0-9]{1,10}-[0-9]{1,3}$")
_CATALOG_NUMBER = re.compile(r"^[0-9]{4}[A-Z]?$")
_COMPONENT = re.compile(r"^[A-Z]{3}$")


def _meeting(raw: RawMeeting, section_start: date, section_end: date) -> Meeting:
    first = parse_date(raw.startDt) if raw.startDt else section_start
    last = parse_date(raw.endDt) if raw.endDt else section_end
    if not raw.pattern or not raw.timeStart or not raw.timeEnd:
        return Meeting(time_tba=True, start_date=first, end_date=last)
    return Meeting(
        days=parse_pattern(raw.pattern),
        start_time=parse_time(raw.timeStart),
        end_time=parse_time(raw.timeEnd),
        start_date=first,
        end_date=last,
    )


def _section(raw: RawSection, field_map: FieldMap) -> Section:
    if not _COMPONENT.match(raw.ssrComponent):
        raise MappingError(SkipReason.BAD_COMPONENT)
    start, end = parse_date(raw.startDt), parse_date(raw.endDt)
    return Section(
        class_number=raw.classNbr,
        component=raw.ssrComponent,
        section_code=raw.section,
        is_async=(raw.instructionMode or "") in field_map.async_modes,
        instruction_mode=clean_text(raw.instrModeDescr, 60) or None,
        start_date=start,
        end_date=end,
        meetings=tuple(_meeting(m, start, end) for m in raw.meetings),
    )


def _group(index: int, raw: RawGroup, field_map: FieldMap) -> SectionGroup:
    components = [*raw.componentsRequired, *raw.componentsOptional]
    if not raw.componentsRequired or not all(_COMPONENT.match(c) for c in components):
        raise MappingError(SkipReason.BAD_COMPONENT)
    allowed = set(components)
    if any(s.ssrComponent not in allowed for s in raw.classSections):
        raise MappingError(SkipReason.BAD_COMPONENT)
    return SectionGroup(
        index=index,
        credits_min=parse_credits(raw.unitsMinimum),
        credits_max=parse_credits(raw.unitsMaximum),
        required_components=tuple(raw.componentsRequired),
        optional_components=tuple(raw.componentsOptional),
        session_code=raw.sessionCode or "1",
        sections=tuple(_section(s, field_map) for s in raw.classSections),
    )


def _joined(*parts: tuple[str, str | None]) -> str | None:
    text = " ".join(f"{label}{clean_text(value, 2000)}" for label, value in parts if value)
    return clean_text(text, 2000) or None


def course_id_of(raw: RawClass) -> str:
    """``"{crseId}-{crseOfferNbr}"`` (BR-C5-MP-2)."""
    return f"{raw.crseId}-{raw.crseOfferNbr}"


def map_class(raw: RawClass, field_map: FieldMap = SP27_FIELD_MAP, term: Term = "SP27") -> Course:
    """Map one roster class to a U0 ``Course``; raise ``MappingError`` if it can't be valid."""
    course_id = course_id_of(raw)
    if not _COURSE_ID.match(course_id) or raw.crseId < 0 or raw.crseOfferNbr < 1:
        raise MappingError(SkipReason.BAD_COURSE_ID)
    if not _CATALOG_NUMBER.match(raw.catalogNbr):
        raise MappingError(SkipReason.BAD_CATALOG_NUMBER)
    own = (raw.subject, raw.catalogNbr)
    linked = sorted(
        {(c.subject, c.catalogNbr) for g in raw.enrollGroups for c in g.simpleCombinations} - {own}
    )
    try:
        groups = tuple(_group(i, g, field_map) for i, g in enumerate(raw.enrollGroups))
        return Course(
            id=course_id,
            term=term,
            subject=raw.subject,
            catalog_number=raw.catalogNbr,
            cross_listings=tuple(
                CourseKey(subject=subject, catalog_number=number) for subject, number in linked
            ),
            title=clean_text(raw.titleLong or raw.titleShort, 300),
            description=clean_text(raw.description, 5000),
            groups=groups,
            prerequisite_text=_joined(
                ("Prerequisite: ", raw.catalogPrereq), ("Corequisite: ", raw.catalogCoreq)
            ),
            restriction_text=_joined(
                ("", raw.catalogEnrollmentPriority),
                ("Forbidden overlaps: ", raw.catalogForbiddenOverlaps),
            ),
        )
    except ValidationError as exc:
        raise MappingError(SkipReason.INVALID_MODEL) from exc
