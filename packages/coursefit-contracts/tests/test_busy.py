"""Example tests for busy time (BR-BT-1 to BR-BT-6, FR-3.3, NFR-2.1)."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from pydantic import ValidationError

from coursefit_contracts import NEW_YORK, BusySet, DatedBlock, Weekday, WeeklyBlock, to_new_york


def test_empty_busy_set_is_valid() -> None:
    assert BusySet() == BusySet(weekly=(), dated=())
    assert BusySet().active_range() is None


@pytest.mark.parametrize("field", ["title", "location", "attendees", "description", "notes"])
def test_busy_blocks_reject_event_details(field: str) -> None:
    with pytest.raises(ValidationError):
        WeeklyBlock.model_validate({"day": "MO", "start": "09:00", "end": "10:00", field: "x"})
    with pytest.raises(ValidationError):
        DatedBlock.model_validate(
            {"start": "2027-03-05T13:00", "end": "2027-03-05T14:00", field: "x"}
        )


@pytest.mark.parametrize(
    "data",
    [
        {"day": "MO", "start": "10:00", "end": "09:00"},
        {"day": "MO", "start": "10:00", "end": "10:00"},
        {
            "day": "MO",
            "start": "09:00",
            "end": "10:00",
            "from_date": "2027-03-01",
            "until_date": "2027-02-01",
        },
        {"day": "MONDAY", "start": "09:00", "end": "10:00"},
    ],
)
def test_weekly_block_rejects(data: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        WeeklyBlock.model_validate(data)


def test_naive_dated_block_is_new_york_time() -> None:
    block = DatedBlock.model_validate({"start": "2027-03-05T13:00", "end": "2027-03-05T14:00"})
    assert block.start == datetime(2027, 3, 5, 13, 0, tzinfo=NEW_YORK)
    assert block.start.utcoffset() == timedelta(hours=-5)


def test_offset_dated_block_is_converted() -> None:
    block = DatedBlock.model_validate(
        {"start": "2027-03-05T18:00Z", "end": "2027-03-05T19:00+00:00"}
    )
    assert block.start.tzinfo == NEW_YORK
    assert block.start.hour == 13


def test_dated_block_after_daylight_saving_uses_edt() -> None:
    block = DatedBlock(start=datetime(2027, 3, 20, 9, 0), end=datetime(2027, 3, 20, 10, 0))
    assert block.start.utcoffset() == timedelta(hours=-4)


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (datetime(2027, 3, 5, 14, 0), datetime(2027, 3, 5, 13, 0)),  # reversed
        (datetime(2026, 12, 1, 9, 0), datetime(2026, 12, 1, 10, 0)),  # before term - 7 days
        (datetime(2027, 6, 30, 9, 0), datetime(2027, 6, 30, 10, 0)),  # after term + 7 days
    ],
)
def test_dated_block_rejects(start: datetime, end: datetime) -> None:
    with pytest.raises(ValidationError):
        DatedBlock(start=start, end=end)


def test_dated_block_allows_seven_days_of_slack() -> None:
    DatedBlock(start=datetime(2027, 1, 19, 9, 0), end=datetime(2027, 1, 19, 10, 0))


def test_busy_set_size_limits() -> None:
    weekly = [{"day": "MO", "start": "09:00", "end": "10:00"}] * 101
    with pytest.raises(ValidationError):
        BusySet.model_validate({"weekly": weekly})
    dated = [{"start": "2027-03-05T13:00", "end": "2027-03-05T14:00"}] * 301
    with pytest.raises(ValidationError):
        BusySet.model_validate({"dated": dated})


def test_active_range() -> None:
    busy = BusySet(
        weekly=(
            WeeklyBlock(day=Weekday.MO, start=time(9), end=time(10), from_date=date(2027, 2, 1)),
        ),
        dated=(DatedBlock(start=datetime(2027, 1, 28, 9), end=datetime(2027, 1, 28, 10)),),
    )
    assert busy.active_range() == (date(2027, 1, 28), date(2027, 5, 22))


def test_to_new_york_keeps_the_instant() -> None:
    aware = datetime(2027, 3, 5, 18, 0, tzinfo=UTC)
    assert to_new_york(aware) == aware
    assert to_new_york(to_new_york(aware)) == to_new_york(aware)
