"""Busy time sent by the student's host assistant (FR-3.1 to FR-3.4; Q9, Q10).

These models hold times only. No field can carry an event title, attendees, a location,
or notes, and ``extra="forbid"`` rejects any attempt to add one (BR-BT-5, NFR-2.1).
Expansion over the term, including the March daylight-saving change, is U3's job (BR-BT-6).
"""

from datetime import date, datetime, timedelta
from typing import Annotated, Self

from pydantic import AfterValidator, Field, model_validator

from coursefit_contracts._base import ContractModel
from coursefit_contracts.values import NEW_YORK, SP27_WINDOW, LocalTime, Weekday

MAX_WEEKLY_BLOCKS = 100
MAX_DATED_BLOCKS = 300
DATED_BLOCK_SLACK = timedelta(days=7)


def to_new_york(value: datetime) -> datetime:
    """Return an aware America/New_York datetime (BR-BT-2).

    A naive value is read as New York wall-clock time; an aware value is converted, so its
    instant is unchanged. Idempotent.
    """
    if value.tzinfo is None:
        return value.replace(tzinfo=NEW_YORK)
    return value.astimezone(NEW_YORK)


NewYorkDatetime = Annotated[datetime, AfterValidator(to_new_york)]


class WeeklyBlock(ContractModel):
    """A recurring weekly busy time in America/New_York (BR-BT-1)."""

    day: Weekday
    start: LocalTime
    end: LocalTime
    from_date: date | None = None
    until_date: date | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.start >= self.end:
            raise ValueError("start must be before end")
        if (
            self.from_date is not None
            and self.until_date is not None
            and self.from_date > self.until_date
        ):
            raise ValueError("from_date must not be after until_date")
        return self


class DatedBlock(ContractModel):
    """A one-off busy time (BR-BT-2, BR-BT-3)."""

    start: NewYorkDatetime
    end: NewYorkDatetime

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.start >= self.end:
            raise ValueError("start must be before end")
        earliest = datetime.combine(SP27_WINDOW.first_day, datetime.min.time(), NEW_YORK)
        latest = datetime.combine(
            SP27_WINDOW.last_day + timedelta(days=1), datetime.min.time(), NEW_YORK
        )
        if self.start < earliest - DATED_BLOCK_SLACK or self.end > latest + DATED_BLOCK_SLACK:
            raise ValueError("dated blocks must fall within the SP27 term, give or take 7 days")
        return self


class BusySet(ContractModel):
    """All busy time for a plan. An empty set is valid (FR-3.2, BR-BT-4)."""

    weekly: tuple[WeeklyBlock, ...] = Field(default=(), max_length=MAX_WEEKLY_BLOCKS)
    dated: tuple[DatedBlock, ...] = Field(default=(), max_length=MAX_DATED_BLOCKS)

    def active_range(self) -> tuple[date, date] | None:
        """First and last date any block applies, or None for an empty set.

        A weekly block with no from or until date applies across the whole SP27 term.
        """
        starts: list[date] = []
        ends: list[date] = []
        for weekly in self.weekly:
            starts.append(weekly.from_date or SP27_WINDOW.first_day)
            ends.append(weekly.until_date or SP27_WINDOW.last_day)
        for dated in self.dated:
            starts.append(dated.start.date())
            ends.append(dated.end.date())
        if not starts:
            return None
        return min(starts), max(ends)
