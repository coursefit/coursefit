# U3 Schedule: Domain Entities

U3 (`coursefit_schedule`) is the pure scheduling engine, component C6. It reads U0 models (`Plan`, `Course`, `SectionGroup`, `Section`, `Meeting`, `SectionCombination`, `Selection`, `Constraint`, `BusySet`) and returns U0 models where other units need them (`Plan`, `SectionCombination`, `BlockingConstraint`). Its own types, below, are internal values. They are frozen dataclasses with slots, because they're created in large numbers and never serialized.

Decisions referenced (Q1–Q9) are in `aidlc-docs/construction/plans/u3-schedule-functional-design-plan.md`.

## Calendar

| Type | Fields | Notes |
|---|---|---|
| `DateRange` | `first: date`, `last: date` | Inclusive. `first` ≤ `last`. |
| `TermCalendar` | `window: DateRange`, `no_class_dates: frozenset[date]` | Class meetings are never generated on `no_class_dates` (Q2). Busy blocks still are. |
| `SP27_CALENDAR` | constant | `window` is 2027-01-25 to 2027-05-22 (U0 `SP27_WINDOW`). `no_class_dates` holds February break (2027-02-13 to 02-16) and spring break (2027-03-27 to 04-04), verified against the Cornell Registrar's 2026–27 academic calendar on 2026-12-12 (business-rules.md, BR-CAL-2). |

## Intervals and sources

| Type | Fields | Notes |
|---|---|---|
| `Interval` | `start: datetime`, `end: datetime` | Aware, America/New_York. Half-open `[start, end)`, so back-to-back intervals don't overlap. `start` < `end`. |
| `SourceKind` | enum | `weekly_block`, `dated_blocks`, `constraint`, `selection`, `credits` |
| `Source` | `kind: SourceKind`, `key: str`, `label: str`, `constraint_id: UUID \| None` | Where a blocked interval or rule came from. `key` groups sources for explanations: weekly blocks with the same start, end, and date range on different days share one key (Q7). `label` is student-facing, for example `"Tue/Thu 13:00–17:00"`. |
| `BlockedInterval` | `interval: Interval`, `source: Source` | |
| `TimeWindowRule` | `kind: "no_class_before" \| "no_class_after"`, `time: time`, `days: frozenset[Weekday]`, `source: Source` | From `no_class_before` and `no_class_after` constraints. Empty `days` means every day. |

## Blocked time

| Type | Fields | Notes |
|---|---|---|
| `BlockedTime` | `intervals: tuple[BlockedInterval, ...]` (sorted by start), `window_rules: tuple[TimeWindowRule, ...]`, `excluded_courses: Mapping[CourseId, Source]`, `calendar: TermCalendar` | Everything a candidate must avoid. Built once per plan by `blocked_time(plan, calendar)` (Q9: no course lookup; selections use their snapshots). Lookups use binary search on the sorted starts. |

## Results

| Type | Fields | Notes |
|---|---|---|
| `Conflict` | `class_number: int`, `when: Interval`, `source: Source` | The first clashing occurrence for a section and a source. Only one per pair is kept, to keep results small. |
| `FitResult` | `ok: bool`, `conflicts: tuple[Conflict, ...]`, `tba_sections: tuple[int, ...]`, `internal_overlap: bool`, `excluded_by: Source \| None` | `ok` is true only when there are no conflicts, no TBA sections, no overlap between the combination's own sections, and no `exclude_course` constraint names the course. *(`excluded_by` added during Code Generation.)* |
| `FeasibleSet` | `combinations: tuple[SectionCombination, ...]`, `total: int` | Sorted deterministically. `combinations` is capped by the caller's `limit`, but `total` is always the full count (Q8). |
| `CreditFit` | `fits: bool`, `assumed_credits: Decimal \| None`, `allowed: tuple[Decimal, ...]`, `reason: str \| None` | `assumed_credits` is the largest allowed value that still fits (FR-5.6). `reason` explains a failure, for example `"needs at least 3 credits; 2 remain"`. |
| `SelectionConflict` | `course_id: CourseId`, `fit: FitResult` (with a `conflicts` property) | A selected course that clashes with the plan's current busy time or constraints (Q4). Reported, never removed. |

## Exceptions

| Exception | Raised by | Maps to (`ErrorCode`, U6) |
|---|---|---|
| `InfeasibleSelection(conflicts, reason)` | `apply_selection` when the combination doesn't fit in time, is TBA, or is excluded | `infeasible_selection` |
| `InvalidSelection(reason)` | `apply_selection` for a combination that isn't valid for the course, credits that aren't allowed or exceed a limit, a variable-credit course with no credits given, or an 11th selection | `invalid_input` |
| `SelectionNotFound(course_id)` | `remove_selection` when the course isn't selected | `not_found` |

## Public functions

These keep the `component-methods.md` names. Two signatures change, and the changes are recorded for U4 and U5:
- `blocked_time(plan, calendar)` takes no `courses_by_id` (Q9).
- `credit_fit` takes a `SectionGroup`, because credits differ per enroll group (the roster check found courses with groups of 3 credits and of 1–4 credits).

```python
def expand_busy(busy: BusySet, calendar: TermCalendar) -> list[BlockedInterval]
def expand_meetings(section: Section, calendar: TermCalendar) -> list[Interval]
def overlaps(a: Interval, b: Interval) -> bool
def blocked_time(plan: Plan, calendar: TermCalendar, *, ignore_course: CourseId | None = None) -> BlockedTime
def enumerate_combinations(course: Course) -> Iterator[SectionCombination]
def check_combination(combo: SectionCombination, blocked: BlockedTime) -> FitResult
def feasible_combinations(course: Course, blocked: BlockedTime, *, limit: int | None = None) -> FeasibleSet
def allowed_credits(group: SectionGroup) -> tuple[Decimal, ...]
def remaining_credits(plan: Plan) -> Decimal
def credit_fit(group: SectionGroup, remaining: Decimal, per_course_limit: Decimal | None) -> CreditFit
def feasible_options(course: Course, plan: Plan, blocked: BlockedTime, *, limit: int | None = None) -> FeasibleSet  # time and credits together
def apply_selection(plan: Plan, course: Course, combination_id: str, credits: Decimal | None, calendar: TermCalendar) -> Plan
def remove_selection(plan: Plan, course_id: CourseId) -> Plan
def selection_conflicts(plan: Plan, calendar: TermCalendar) -> tuple[SelectionConflict, ...]
def explain_infeasibility(candidates: Sequence[Course], plan: Plan, calendar: TermCalendar) -> tuple[BlockingConstraint, ...]
```
