"""Shared value types: credits, weekdays, components, term, and text cleanup."""

import re
from collections.abc import Iterable
from datetime import date, time
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, Field, PlainSerializer, StringConstraints

from coursefit_contracts._base import ContractModel, ShortText

NEW_YORK = ZoneInfo("America/New_York")
"""All local times are America/New_York (FR-3.1, Q10)."""

Term = Literal["SP27"]
CatalogYear = Literal["2026-27"]


# ---------------------------------------------------------------- credits (Q6, BR-CR-1)
def _check_credit_step(value: Decimal) -> Decimal:
    if (value * 4) % 1 != 0:
        raise ValueError("credits must be a multiple of 0.25")
    return value


def _credits_to_json(value: Decimal) -> int | float:
    # Multiples of 0.25 are exact in binary floating point, so this loses nothing.
    if value == value.to_integral_value():
        return int(value)
    return float(value)


Credits = Annotated[
    Decimal,
    Field(ge=0, le=30, allow_inf_nan=False),
    AfterValidator(_check_credit_step),
    PlainSerializer(_credits_to_json, when_used="json"),
]
"""Credits: a Decimal multiple of 0.25 from 0 to 30, serialized as a JSON number."""


# ---------------------------------------------------------------- weekdays (BR-CO-9)
class Weekday(StrEnum):
    """Days of the week, in roster order Monday to Sunday."""

    MO = "MO"
    TU = "TU"
    WE = "WE"
    TH = "TH"
    FR = "FR"
    SA = "SA"
    SU = "SU"


_WEEKDAY_ORDER = {day: i for i, day in enumerate(Weekday)}


def canonical_days(days: Iterable[Weekday]) -> tuple[Weekday, ...]:
    """Sort weekdays Monday to Sunday and drop duplicates (idempotent)."""
    return tuple(sorted(set(days), key=_WEEKDAY_ORDER.__getitem__))


Days = Annotated[tuple[Weekday, ...], Field(max_length=7), AfterValidator(canonical_days)]
"""Weekday tuple stored in canonical order, whatever the input order."""


# ---------------------------------------------------------------- roster codes
Component = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
"""Roster component code (ssrComponent), e.g. LEC, DIS, LAB (BR-CO-6)."""

Subject = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2,8}$")]
CatalogNumber = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}[A-Z]?$")]
SessionCode = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9]{1,8}$")]


def _check_naive_time(value: time) -> time:
    if value.tzinfo is not None:
        raise ValueError("local times must not carry a time zone (America/New_York is implied)")
    return value


LocalTime = Annotated[time, AfterValidator(_check_naive_time)]
"""A wall-clock time in America/New_York, without a time zone (Q10)."""


class CourseKey(ContractModel):
    """A catalog listing, such as INFO 2950. U2 joins catalog rules through it."""

    subject: Subject
    catalog_number: CatalogNumber


class TermWindow(ContractModel):
    """First and last day of a term, inclusive."""

    term: Term
    first_day: date
    last_day: date


SP27_WINDOW = TermWindow(term="SP27", first_day=date(2027, 1, 25), last_day=date(2027, 5, 22))
"""Spring 2027 Regular Academic Session, confirmed by the roster check on 2026-12-12."""


# ---------------------------------------------------------------- text cleanup (BR-TX-1)
_WHITESPACE = re.compile(r"\s+")


def clean_text(value: str) -> str:
    """Trim and collapse whitespace; reject an empty result."""
    cleaned = _WHITESPACE.sub(" ", value).strip()
    if not cleaned:
        raise ValueError("text must not be empty")
    return cleaned


def clean_text_items(items: Iterable[str]) -> tuple[str, ...]:
    """Clean each item and drop case-insensitive duplicates, keeping the first wording.

    Idempotent: cleaning twice gives the same result as cleaning once (BR-TX-1).
    """
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        cleaned = clean_text(item)
        key = cleaned.casefold()
        if key not in seen:
            seen.add(key)
            result.append(cleaned)
    return tuple(result)


TextItems = Annotated[tuple[ShortText, ...], Field(max_length=20), AfterValidator(clean_text_items)]
"""Up to 20 short free-text items, cleaned and de-duplicated (Q8, BR-TX-1)."""
