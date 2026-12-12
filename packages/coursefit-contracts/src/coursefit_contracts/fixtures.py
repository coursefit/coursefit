"""Fake SP27 courses and sample plans for other units' tests (Functional Design Q13).

Every course here is made up (IDs 9000xx-1, class numbers 9xxxx), but follows the
patterns seen in the real SP27 roster on 2026-12-12: enroll groups with required
components, quarter and half credits, asynchronous sections that still list meetings,
seven-week sessions, cross-listings with different course IDs, and TBA meetings.

No file I/O: everything is built in code and validated at import time.
"""

from datetime import UTC, date, datetime, time
from decimal import Decimal
from uuid import UUID

from coursefit_contracts.busy import BusySet, DatedBlock, WeeklyBlock
from coursefit_contracts.course import Course, Meeting, Section, SectionCombination, SectionGroup
from coursefit_contracts.planning import (
    BlockedTimeConstraint,
    Goal,
    Plan,
    PreferenceItem,
    Preferences,
    Selection,
)
from coursefit_contracts.values import CourseKey, Weekday

MO, TU, WE, TH, FR = Weekday.MO, Weekday.TU, Weekday.WE, Weekday.TH, Weekday.FR

TERM_START = date(2027, 1, 25)
LAST_CLASS_DAY = date(2027, 5, 11)
SESSION_END = date(2027, 5, 22)


def _meeting(
    days: tuple[Weekday, ...],
    start: str,
    end: str,
    first: date = TERM_START,
    last: date = LAST_CLASS_DAY,
) -> Meeting:
    return Meeting(
        days=days,
        start_time=time.fromisoformat(start),
        end_time=time.fromisoformat(end),
        start_date=first,
        end_date=last,
    )


def _section(
    class_number: int,
    component: str,
    code: str,
    *meetings: Meeting,
    is_async: bool = False,
    mode: str = "In Person",
    start: date = TERM_START,
    end: date = SESSION_END,
) -> Section:
    return Section(
        class_number=class_number,
        component=component,
        section_code=code,
        is_async=is_async,
        instruction_mode=mode,
        start_date=start,
        end_date=end,
        meetings=meetings,
    )


def _group(
    index: int,
    credits: tuple[str, str],
    required: tuple[str, ...],
    *sections: Section,
    session: str = "1",
) -> SectionGroup:
    return SectionGroup(
        index=index,
        credits_min=Decimal(credits[0]),
        credits_max=Decimal(credits[1]),
        required_components=required,
        session_code=session,
        sections=sections,
    )


# ---------------------------------------------------------------- courses
LECTURE_WITH_LAB = Course(
    id="900001-1",
    subject="INFO",
    catalog_number="2955",
    title="Data Science Lab Practicum",
    description="Hands-on data analysis in Python with weekly lab sessions.",
    groups=(
        _group(
            0,
            ("4", "4"),
            ("LEC", "LAB"),
            _section(90101, "LEC", "001", _meeting((TU, TH), "10:10", "11:25")),
            _section(90102, "LAB", "401", _meeting((MO,), "12:20", "14:15")),
            _section(90103, "LAB", "402", _meeting((WE,), "14:30", "16:25")),
            # Conflicts with the Friday morning work block in BUSY_PLAN.
            _section(90104, "LAB", "403", _meeting((FR,), "10:10", "12:05")),
        ),
    ),
    prerequisite_text="INFO 1998 or equivalent programming experience.",
)
"""A lecture with a required lab; one lab conflicts with BUSY_PLAN (NFR-4.4)."""

VARIABLE_CREDIT = Course(
    id="900002-1",
    subject="INFO",
    catalog_number="4998",
    title="Independent Design Project",
    description="Student-led design project with weekly critique.",
    groups=(
        _group(
            0,
            ("1", "4"),
            ("LEC",),
            _section(90201, "LEC", "001", _meeting((MO, WE), "13:25", "14:15")),
        ),
    ),
)
"""Credits 1-4 (FR-5.6)."""

HALF_CREDIT = Course(
    id="900003-1",
    subject="CS",
    catalog_number="2045",
    title="Shell Scripting Tools",
    description="Command-line tools and shell scripting.",
    groups=(
        _group(
            0,
            ("1.5", "1.5"),
            ("LEC",),
            _section(90301, "LEC", "001", _meeting((TU, TH), "19:30", "20:20")),
        ),
    ),
)
"""A 1.5-credit course (like CS 2043 in the real roster)."""

QUARTER_CREDIT = Course(
    id="900004-1",
    subject="INFO",
    catalog_number="4996",
    title="Research Colloquium",
    description="Weekly research talks.",
    groups=(
        _group(
            0,
            ("0.25", "0.25"),
            ("SEM",),
            _section(90401, "SEM", "101", _meeting((FR,), "12:20", "13:10")),
        ),
    ),
)
"""A 0.25-credit course (0.25 credits exist in the real SP27 roster)."""

ASYNC_ONLY = Course(
    id="900005-1",
    subject="INFO",
    catalog_number="3465",
    title="Online Communities",
    description="Study of online communities, taught asynchronously online.",
    groups=(
        _group(
            0,
            ("3", "3"),
            ("LEC",),
            # Real AD sections still list a meeting; U3 ignores it (FR-5.4).
            _section(
                90501,
                "LEC",
                "030",
                _meeting((MO, WE), "09:30", "10:45"),
                is_async=True,
                mode="Distance Learning-Asynchronous",
            ),
        ),
    ),
)
"""An asynchronous section that still lists a meeting time."""

PARTIAL_TERM = Course(
    id="900006-1",
    subject="CS",
    catalog_number="1385",
    title="Intro to Data Visualization",
    description="A seven-week introduction to visualization.",
    groups=(
        _group(
            0,
            ("2", "2"),
            ("LEC",),
            _section(
                90601,
                "LEC",
                "001",
                _meeting((TU, TH), "15:35", "16:50", TERM_START, date(2027, 3, 12)),
                end=date(2027, 3, 24),
            ),
            session="7W1",
        ),
    ),
)
"""A first seven-week (7W1) section, Jan 25 - Mar 24 (FR-5.3)."""

CROSS_LISTED_INFO = Course(
    id="900007-1",
    subject="INFO",
    catalog_number="1265",
    cross_listings=(CourseKey(subject="CS", catalog_number="1345"),),
    title="Choices and Consequences in Computing",
    description="Ethics and policy questions raised by computing.",
    groups=(
        _group(
            0,
            ("3", "3"),
            ("LEC",),
            _section(90701, "LEC", "001", _meeting((MO, WE), "11:15", "12:05")),
        ),
    ),
)
CROSS_LISTED_CS = Course(
    id="900008-1",
    subject="CS",
    catalog_number="1345",
    cross_listings=(CourseKey(subject="INFO", catalog_number="1265"),),
    title="Choices and Consequences in Computing",
    description="Ethics and policy questions raised by computing.",
    groups=(
        _group(
            0,
            ("3", "3"),
            ("LEC",),
            _section(90801, "LEC", "001", _meeting((MO, WE), "11:15", "12:05")),
        ),
    ),
)
"""Two listings of one course: different course IDs and class numbers (Q1)."""

TBA_SECTION = Course(
    id="900009-1",
    subject="INFO",
    catalog_number="4910",
    title="Independent Reading",
    description="Independent reading arranged with a faculty member.",
    groups=(
        _group(
            0,
            ("1", "3"),
            ("IND",),
            _section(
                90901,
                "IND",
                "601",
                Meeting(time_tba=True, start_date=TERM_START, end_date=LAST_CLASS_DAY),
                mode="Independent Studies",
            ),
        ),
    ),
)
"""A meeting with no time yet (FR-5.2)."""

BACK_TO_BACK_A = Course(
    id="900010-1",
    subject="INFO",
    catalog_number="2450",
    title="Communication and Technology",
    description="How technology shapes communication.",
    groups=(
        _group(
            0,
            ("3", "3"),
            ("LEC",),
            _section(91001, "LEC", "001", _meeting((MO, WE, FR), "10:10", "11:00")),
        ),
    ),
)
BACK_TO_BACK_B = Course(
    id="900011-1",
    subject="INFO",
    catalog_number="3450",
    title="Human-Computer Interaction Design",
    description="Designing interactive systems around people.",
    groups=(
        _group(
            0,
            ("3", "3"),
            ("LEC",),
            _section(91101, "LEC", "001", _meeting((MO, WE, FR), "11:00", "11:50")),
        ),
    ),
)
"""Ends at 11:00 / starts at 11:00: back-to-back, no conflict (NFR-4.4)."""

ONE_MINUTE_OVERLAP = Course(
    id="900012-1",
    subject="STSCI",
    catalog_number="2150",
    title="Introductory Statistics for Data",
    description="Statistical reasoning with real data sets.",
    groups=(
        _group(
            0,
            ("4", "4"),
            ("LEC",),
            _section(91201, "LEC", "001", _meeting((MO, WE, FR), "11:49", "12:39")),
        ),
    ),
)
"""Overlaps BACK_TO_BACK_B by one minute (NFR-4.4)."""

MULTI_GROUP = Course(
    id="900013-1",
    subject="INFO",
    catalog_number="4945",
    title="Special Topics in Information Science",
    description="Rotating special topics.",
    groups=(
        _group(
            0,
            ("3", "3"),
            ("LEC",),
            _section(91301, "LEC", "001", _meeting((TU, TH), "13:00", "14:15")),
        ),
        _group(
            1,
            ("1", "4"),
            ("LEC",),
            _section(91302, "LEC", "002", _meeting((TU,), "16:00", "17:15")),
        ),
    ),
)
"""Two enroll groups with different credits (like INFO 4940 in the real roster)."""

COURSES: tuple[Course, ...] = (
    LECTURE_WITH_LAB,
    VARIABLE_CREDIT,
    HALF_CREDIT,
    QUARTER_CREDIT,
    ASYNC_ONLY,
    PARTIAL_TERM,
    CROSS_LISTED_INFO,
    CROSS_LISTED_CS,
    TBA_SECTION,
    BACK_TO_BACK_A,
    BACK_TO_BACK_B,
    ONE_MINUTE_OVERLAP,
    MULTI_GROUP,
)
COURSES_BY_ID: dict[str, Course] = {course.id: course for course in COURSES}

# ---------------------------------------------------------------- sample plans
CLIENT_ID = UUID("00000000-0000-4000-8000-0000000000c1")
CREATED_AT = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)

EMPTY_PLAN = Plan(
    id=UUID("00000000-0000-4000-8000-000000000001"),
    client_id=CLIENT_ID,
    goal=Goal(target_credits=Decimal(15)),
    created_at=CREATED_AT,
    last_activity=CREATED_AT,
)
"""No busy blocks, constraints, or selections (FR-3.2, NFR-4.4)."""

BUSY_PLAN = Plan(
    id=UUID("00000000-0000-4000-8000-000000000002"),
    client_id=CLIENT_ID,
    version=3,
    goal=Goal(
        target_credits=Decimal(15),
        per_course_credit_limit=Decimal(4),
        requirement_id="is-ba.core.data-science",
    ),
    busy=BusySet(
        weekly=(
            WeeklyBlock(day=MO, start=time(9, 5), end=time(9, 55)),
            WeeklyBlock(day=WE, start=time(9, 5), end=time(9, 55)),
            WeeklyBlock(day=FR, start=time(10, 0), end=time(12, 0)),
            WeeklyBlock(
                day=TH,
                start=time(17, 0),
                end=time(19, 0),
                from_date=date(2027, 2, 1),
                until_date=date(2027, 4, 30),
            ),
        ),
        dated=(
            DatedBlock(start=datetime(2027, 3, 5, 13, 0), end=datetime(2027, 3, 5, 17, 0)),
            DatedBlock(start=datetime(2027, 4, 16, 8, 0), end=datetime(2027, 4, 16, 12, 0)),
        ),
    ),
    constraints=(
        BlockedTimeConstraint(
            id=UUID("00000000-0000-4000-8000-0000000000a1"),
            source_text="I work Fridays after noon",
            interpretation="Busy every Friday from 12:00 to 23:59",
            days=(FR,),
            start=time(12, 0),
            end=time(23, 59),
        ),
    ),
    preferences=Preferences(
        interests=("data visualization", "UX research"),
        career_goals=("product design",),
        time_of_day="afternoon",
        must_haves=(PreferenceItem(text="hands-on projects", source="student"),),
        inferred=(PreferenceItem(text="prefers small classes", source="model"),),
    ),
    created_at=CREATED_AT,
    last_activity=datetime(2026, 12, 12, 15, 30, tzinfo=UTC),
)
"""Weekly classes and work, two dated events, one constraint, and preferences."""

PLAN_WITH_SELECTION = BUSY_PLAN.model_copy(
    update={
        "id": UUID("00000000-0000-4000-8000-000000000003"),
        "version": 4,
        "selections": (
            Selection(
                course_id=LECTURE_WITH_LAB.id,
                combination=SectionCombination.build(
                    LECTURE_WITH_LAB.id,
                    0,
                    [
                        LECTURE_WITH_LAB.groups[0].sections[0],
                        LECTURE_WITH_LAB.groups[0].sections[2],
                    ],
                ),
                credits=Decimal(4),
            ),
        ),
    }
)
# model_copy skips validation, so validate the result explicitly.
PLAN_WITH_SELECTION = Plan.model_validate(PLAN_WITH_SELECTION.model_dump())
"""BUSY_PLAN plus LECTURE_WITH_LAB (LEC 001 + LAB 402)."""

PLANS: tuple[Plan, ...] = (EMPTY_PLAN, BUSY_PLAN, PLAN_WITH_SELECTION)
