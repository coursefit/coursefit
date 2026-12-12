"""Course models mirroring the Class Roster hierarchy (Functional Design Q4, Q5).

Course -> SectionGroup (roster enroll group) -> Section (class number) -> Meeting.
Rules BR-CO-1 to BR-CO-11, BR-CR-3, BR-ID-4.
"""

from datetime import date
from typing import Annotated, Self

from pydantic import Field, StringConstraints, model_validator

from coursefit_contracts._base import ContractModel, DescriptionText, LineText, LongText
from coursefit_contracts.ids import ClassNumber, CombinationId, CourseId, combination_id
from coursefit_contracts.values import (
    CatalogNumber,
    Component,
    CourseKey,
    Credits,
    Days,
    LocalTime,
    SessionCode,
    Subject,
    Term,
)

SectionCode = Annotated[str, StringConstraints(pattern=r"^[0-9A-Z]{1,4}$")]


class Meeting(ContractModel):
    """One meeting pattern of a section (roster ``meetings[]``).

    A TBA meeting (roster: empty pattern and times) has ``time_tba=True``, no days, and
    null times; U3 treats it as not schedulable (BR-CO-8, FR-5.2).
    """

    days: Days = ()
    time_tba: bool = False
    start_time: LocalTime | None = None
    end_time: LocalTime | None = None
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.time_tba:
            if self.start_time is not None or self.end_time is not None:
                raise ValueError("a TBA meeting must not have start or end times")
        else:
            if self.start_time is None or self.end_time is None:
                raise ValueError("a scheduled meeting needs start and end times")
            if self.start_time >= self.end_time:
                raise ValueError("meeting start_time must be before end_time")
            if not self.days:
                raise ValueError("a scheduled meeting needs at least one day")
        if self.start_date > self.end_date:
            raise ValueError("meeting start_date must not be after end_date")
        return self


class Section(ContractModel):
    """One class section (roster ``classSections[]``), identified by its class number."""

    class_number: ClassNumber
    component: Component
    section_code: SectionCode
    is_async: bool = False
    instruction_mode: Annotated[str, StringConstraints(max_length=60)] | None = None
    start_date: date
    end_date: date
    meetings: tuple[Meeting, ...] = Field(default=(), max_length=20)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.start_date > self.end_date:
            raise ValueError("section start_date must not be after end_date")
        if not self.is_async and not self.meetings:
            raise ValueError("a section that is not asynchronous needs at least one meeting")
        for meeting in self.meetings:
            if meeting.start_date < self.start_date or meeting.end_date > self.end_date:
                raise ValueError("meeting dates must lie within the section dates")
        return self


class SectionGroup(ContractModel):
    """A roster enroll group: credits, required components, and their sections."""

    index: int = Field(ge=0, le=99)
    credits_min: Credits
    credits_max: Credits
    required_components: tuple[Component, ...] = Field(min_length=1, max_length=10)
    optional_components: tuple[Component, ...] = Field(default=(), max_length=10)
    session_code: SessionCode = "1"
    sections: tuple[Section, ...] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.credits_min > self.credits_max:
            raise ValueError("credits_min must not exceed credits_max")
        required = set(self.required_components)
        if len(required) != len(self.required_components):
            raise ValueError("required_components must be unique")
        allowed = required | set(self.optional_components)
        present = {section.component for section in self.sections}
        if missing := required - present:
            raise ValueError(f"no section for required component(s): {sorted(missing)}")
        if extra := present - allowed:
            raise ValueError(f"section component(s) not listed for the group: {sorted(extra)}")
        return self


class SectionCombination(ContractModel):
    """One section per required component, all from one group (Q4).

    ``id`` is derived from the class numbers (BR-ID-4). Whether the sections really belong
    to the named group is checked against the course with :meth:`Course.check_combination`.
    """

    id: CombinationId
    course_id: CourseId
    group_index: int = Field(ge=0, le=99)
    sections: tuple[Section, ...] = Field(min_length=1, max_length=10)

    @model_validator(mode="after")
    def _check(self) -> Self:
        numbers = [section.class_number for section in self.sections]
        if numbers != sorted(numbers):
            raise ValueError("sections must be sorted by class number")
        if self.id != combination_id(numbers):
            raise ValueError("id does not match the sections' class numbers")
        components = [section.component for section in self.sections]
        if len(set(components)) != len(components):
            raise ValueError("a combination has at most one section per component")
        return self

    @classmethod
    def build(cls, course_id: str, group_index: int, sections: list[Section]) -> Self:
        """Build a combination with its canonical ID and sorted sections."""
        ordered = tuple(sorted(sections, key=lambda s: s.class_number))
        return cls(
            id=combination_id(s.class_number for s in ordered),
            course_id=course_id,
            group_index=group_index,
            sections=ordered,
        )


class Course(ContractModel):
    """One SP27 roster listing. Cross-listed listings are separate courses (Q1)."""

    id: CourseId
    term: Term = "SP27"
    subject: Subject
    catalog_number: CatalogNumber
    cross_listings: tuple[CourseKey, ...] = Field(default=(), max_length=10)
    title: LineText
    description: DescriptionText = ""
    groups: tuple[SectionGroup, ...] = Field(min_length=1, max_length=100)
    prerequisite_text: LongText | None = None
    restriction_text: LongText | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        for position, group in enumerate(self.groups):
            if group.index != position:
                raise ValueError("group index must equal its position in groups")
        numbers = [s.class_number for g in self.groups for s in g.sections]
        if len(set(numbers)) != len(numbers):
            raise ValueError("class numbers must be unique within a course")
        own_key = CourseKey(subject=self.subject, catalog_number=self.catalog_number)
        if own_key in self.cross_listings:
            raise ValueError("cross_listings must not include the course's own listing")
        return self

    @property
    def key(self) -> CourseKey:
        """This listing's catalog key."""
        return CourseKey(subject=self.subject, catalog_number=self.catalog_number)

    def check_combination(self, combination: SectionCombination) -> None:
        """Raise ValueError unless the combination is valid for this course (BR-CO-10)."""
        if combination.course_id != self.id:
            raise ValueError("combination belongs to a different course")
        if combination.group_index >= len(self.groups):
            raise ValueError("combination names a group the course does not have")
        group = self.groups[combination.group_index]
        if set(combination.sections) - set(group.sections):
            raise ValueError("combination uses sections from outside its group")
        components = sorted(s.component for s in combination.sections)
        if components != sorted(group.required_components):
            raise ValueError("combination needs exactly one section per required component")
