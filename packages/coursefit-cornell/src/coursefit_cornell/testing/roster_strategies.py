"""Hypothesis strategies for C5 property tests (PBT-07): raw roster class objects in the real
SP27 shape (field-mapping.md). Kept separate from C4's ``strategies.py``.
"""

from datetime import date, timedelta
from typing import Any

from hypothesis import strategies as st

from coursefit_cornell.roster.mapping import clean_text

_TERM_START = date(2027, 1, 25)
_TERM_END = date(2027, 5, 22)
_PATTERN_LETTERS = ["M", "T", "W", "R", "F", "S", "Su"]


def roster_dates(first: date = _TERM_START, last: date = _TERM_END) -> st.SearchStrategy[date]:
    return st.dates(first, last)


def fmt_date(value: date) -> str:
    return value.strftime("%m/%d/%Y")


def roster_times() -> st.SearchStrategy[str]:
    """``hh:mmAM`` / ``hh:mmPM`` strings, every minute of the day."""
    return st.integers(0, 23 * 60 + 59).map(
        lambda m: f"{(m // 60) % 12 or 12:02d}:{m % 60:02d}{'PM' if m >= 720 else 'AM'}"
    )


def patterns() -> st.SearchStrategy[str]:
    """Canonical day patterns: Monday-to-Sunday order, no repeats."""
    return st.lists(st.sampled_from(_PATTERN_LETTERS), min_size=1, max_size=7, unique=True).map(
        lambda days: "".join(sorted(days, key=_PATTERN_LETTERS.index))
    )


@st.composite
def raw_meetings(draw: st.DrawFn, first: date, last: date) -> dict[str, Any]:
    if draw(st.integers(0, 9)) == 0:  # TBA
        return {
            "classMtgNbr": 1,
            "pattern": "",
            "timeStart": "",
            "timeEnd": "",
            "startDt": fmt_date(first),
            "endDt": fmt_date(last),
        }
    start = draw(st.integers(7 * 60, 21 * 60))
    end = draw(st.integers(start + 1, min(start + 180, 23 * 60 + 59)))

    def to_text(m: int) -> str:
        return f"{(m // 60) % 12 or 12:02d}:{m % 60:02d}{'PM' if m >= 720 else 'AM'}"

    meeting_first = draw(st.dates(first, last))
    return {
        "classMtgNbr": 1,
        "pattern": draw(patterns()),
        "timeStart": to_text(start),
        "timeEnd": to_text(end),
        "startDt": fmt_date(meeting_first),
        "endDt": fmt_date(draw(st.dates(meeting_first, last))),
        "instructors": [],
    }


@st.composite
def raw_classes(draw: st.DrawFn) -> dict[str, Any]:
    """A valid raw class object: ``map_class(parse_raw_class(x))`` must succeed."""
    numbers = iter(draw(st.lists(st.integers(1, 99999), min_size=30, max_size=30, unique=True)))
    subject = draw(st.from_regex(r"[A-Z]{2,8}", fullmatch=True))
    groups = []
    for _ in range(draw(st.integers(1, 3))):
        required = draw(
            st.lists(
                st.sampled_from(["LEC", "DIS", "LAB", "SEM", "IND"]),
                min_size=1,
                max_size=3,
                unique=True,
            )
        )
        sections = []
        for component in required:
            for _ in range(draw(st.integers(1, 3))):
                first = draw(roster_dates(_TERM_START, _TERM_START + timedelta(days=60)))
                last = draw(roster_dates(first, _TERM_END))
                sections.append(
                    {
                        "ssrComponent": component,
                        "section": f"{draw(st.integers(1, 999)):03d}",
                        "classNbr": next(numbers),
                        "instructionMode": draw(st.sampled_from(["P", "AD", "SD", "HY", "IS"])),
                        "instrModeDescr": "In Person",
                        "startDt": fmt_date(first),
                        "endDt": fmt_date(last),
                        "openStatus": "O",
                        "meetings": [
                            draw(raw_meetings(first, last)) for _ in range(draw(st.integers(1, 2)))
                        ],
                    }
                )
        low = draw(st.integers(0, 16)) / 4
        groups.append(
            {
                "unitsMinimum": low,
                "unitsMaximum": low + draw(st.sampled_from([0, 0, 1, 3])),
                "componentsRequired": required,
                "componentsOptional": [],
                "sessionCode": draw(st.sampled_from(["1", "7W1", "7W2", "PR1"])),
                "simpleCombinations": [
                    {
                        "subject": draw(st.from_regex(r"[A-Z]{2,8}", fullmatch=True)),
                        "catalogNbr": draw(st.from_regex(r"[0-9]{4}", fullmatch=True)),
                        "type": "B",
                    }
                    for _ in range(draw(st.integers(0, 2)))
                ],
                "classSections": sections,
            }
        )
    return {
        "crseId": draw(st.integers(1, 999999)),
        "crseOfferNbr": draw(st.integers(1, 9)),
        "subject": subject,
        "catalogNbr": draw(st.from_regex(r"[0-9]{4}[A-Z]?", fullmatch=True)),
        # Any text, including control characters, as long as something printable remains
        # after cleaning (a title that cleans to nothing is skipped as invalid_model).
        "titleLong": draw(
            st.text(st.characters(codec="utf-8"), min_size=1, max_size=120).filter(
                lambda t: clean_text(t, 200) != ""
            )
        ),
        "description": draw(st.none() | st.text(max_size=200)),
        "catalogPrereq": draw(st.none() | st.just("INFO 1300.")),
        "catalogCoreq": None,
        "catalogEnrollmentPriority": None,
        "catalogForbiddenOverlaps": None,
        "acadCareer": draw(st.sampled_from(["UG", "GR"])),
        "enrollGroups": groups,
    }
