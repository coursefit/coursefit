# U0 Contracts: Domain Entities

Every model below is a Pydantic v2 model in `coursefit_contracts`. All of them are **frozen**, use **`extra="forbid"`**, and store lists as **tuples** (decisions Q11 and Q12). Validation rules are in [business-rules.md](business-rules.md), with rule IDs such as BR-ID-1. How the models move through the tools is in [business-logic-model.md](business-logic-model.md).

Decisions referenced (Q1–Q14) are in `aidlc-docs/construction/plans/u0-contracts-functional-design-plan.md`.

---

## 1. Identifiers and shared value types (`coursefit_contracts.ids`, `coursefit_contracts.values`)

| Type | Python type | JSON form | Example | Rule |
|---|---|---|---|---|
| `ClientId` | `UUID` (UUID4) | string | `"0b7e…"` | BR-ID-1 (Q2) |
| `PlanId` | `UUID` (UUID4) | string | `"3f2b9c1e-8a4d-4c6b-9e1f-0a7d2c5b8e41"` | BR-ID-1 (Q2) |
| `CourseId` | `str` | string | `"364037-1"` (roster `crseId` + `crseOfferNbr`; one per listing) | BR-ID-2 (Q1) |
| `ClassNumber` | `int` | number | `10234` | BR-ID-3 |
| `CombinationId` | `str` | string | `"10234+10235"` | BR-ID-4 (Q3) |
| `RequirementId` | `str` | string | `"is-ba.core.data-science"` | BR-ID-5 |
| `ConstraintId` | `UUID` | string | | BR-ID-1 |
| `Credits` | `Decimal` | number | `4`, `1.5`, `0.25` | BR-CR-1 (Q6) |
| `Weekday` | `StrEnum` | string | `"MO"` … `"SU"` | fixed set |
| `Component` | `str` | string | `"LEC"`, `"DIS"`, `"LAB"` | BR-CO-6 |
| `Term` | `Literal["SP27"]` | string | | FR-2.1 |
| `CatalogYear` | `Literal["2026-27"]` | string | | FR-2.1 |

`CourseKey` (`subject`, `catalog_number`) identifies a catalog listing, such as INFO 2950. U2 uses it to join catalog rules and cross-listings to a `CourseId`.

`TermWindow` (`term`, `first_day`, `last_day`) holds the SP27 term dates as a constant: `SP27_WINDOW` = 2027-01-25 to 2027-05-22, the Regular Academic Session dates confirmed by the roster check (most meetings end on 2027-05-11, the last class day).

---

## 2. Course models (`coursefit_contracts.course`)

These mirror the Class Roster hierarchy (Q4):

```text
Course
  groups: SectionGroup (one per roster enroll group)
    sections: Section (one per class number)
      meetings: Meeting
```

### Course
| Field | Type | Notes |
|---|---|---|
| `id` | `CourseId` | One per roster listing. Cross-listed listings have **different** IDs (roster check). U2 picks one listing to show. |
| `term` | `Term` | |
| `subject` | `str` | Display subject, for example `INFO` |
| `catalog_number` | `str` | Display number, for example `2950` |
| `cross_listings` | `tuple[CourseKey, ...]` | Linked listings from the roster's `simpleCombinations`. These are mostly cross-listings, but some are co-meeting pairs such as BIOG 4150/6150. |
| `title` | `str` | |
| `description` | `str` | Untrusted Cornell text (NFR-2.6) |
| `groups` | `tuple[SectionGroup, ...]` | At least one |
| `prerequisite_text` | `str \| None` | Shown, not enforced (FR-5.8). U2 fills it from the roster's `catalogPrereq` and `catalogCoreq`. |
| `restriction_text` | `str \| None` | Shown, not enforced (FR-5.8). U2 fills it from `catalogEnrollmentPriority` and `catalogForbiddenOverlaps`. |

### SectionGroup (a roster enroll group)
| Field | Type | Notes |
|---|---|---|
| `index` | `int` | Position within the course (0-based). Roster enroll groups have no ID of their own. |
| `credits_min` | `Credits` | Fixed-credit course: min equals max |
| `credits_max` | `Credits` | Variable-credit course: a range, such as 1–4 |
| `required_components` | `tuple[Component, ...]` | For example `("LEC", "LAB")`. Non-empty and unique. |
| `optional_components` | `tuple[Component, ...]` | Usually empty |
| `session_code` | `str` | Roster `sessionCode`: `1` (regular), `7W1`/`7W2` (seven-week halves), `PR1` and so on |
| `sections` | `tuple[Section, ...]` | At least one |

### Section
| Field | Type | Notes |
|---|---|---|
| `class_number` | `ClassNumber` | Unique within the course |
| `component` | `Component` | |
| `section_code` | `str` | For example `001` or `403` |
| `is_async` | `bool` | True when the roster `instructionMode` is `AD` (asynchronous distance learning). It never conflicts (Q5, FR-5.4). **Async sections can still list meetings** (roster check), and U3 ignores those meetings. |
| `instruction_mode` | `str \| None` | Display only, for example `In Person` |
| `start_date` | `date` | First day of the section. A partial-term section has a narrower range (FR-5.3). |
| `end_date` | `date` | Last day, inclusive |
| `meetings` | `tuple[Meeting, ...]` | At least one unless `is_async` is true |

### Meeting
| Field | Type | Notes |
|---|---|---|
| `days` | `tuple[Weekday, ...]` | Sorted and unique. Empty only when `time_tba` is true. |
| `time_tba` | `bool` | The roster lists the meeting but no time. Roster form: empty `pattern`, `timeStart`, and `timeEnd` (Q5). |
| `start_time` | `time \| None` | Local America/New_York time. Null if and only if `time_tba` is true. |
| `end_time` | `time \| None` | Exclusive end (FR-5.3) |
| `start_date` | `date` | First day of this meeting pattern. Always present in the roster. |
| `end_date` | `date` | Last day, inclusive. Usually the last class day (2027-05-11), earlier than the section end. |

### SectionCombination
One section for each required component, all from one group (Q4).

| Field | Type | Notes |
|---|---|---|
| `id` | `CombinationId` | Derived from the class numbers (BR-ID-4) |
| `course_id` | `CourseId` | |
| `group_index` | `int` | The `SectionGroup.index` it came from |
| `sections` | `tuple[Section, ...]` | Sorted by class number |

Helper (pure): `combination_id(class_numbers) -> CombinationId`.

---

## 3. Busy time (`coursefit_contracts.busy`)

These hold **times only**. No field can hold an event title, attendees, a location, or notes (FR-3.3, NFR-2.1), and `extra="forbid"` rejects any attempt to add one.

### WeeklyBlock
| Field | Type | Notes |
|---|---|---|
| `day` | `Weekday` | |
| `start` | `time` | Local America/New_York time (Q10) |
| `end` | `time` | Exclusive |
| `from_date` | `date \| None` | Optional first date |
| `until_date` | `date \| None` | Optional last date, inclusive |

### DatedBlock
| Field | Type | Notes |
|---|---|---|
| `start` | `datetime` | Stored aware, in America/New_York. Naive input is read as New York time, and input with an offset is converted (Q10). |
| `end` | `datetime` | Exclusive |

### BusySet
| Field | Type | Notes |
|---|---|---|
| `weekly` | `tuple[WeeklyBlock, ...]` | At most 100 (Q9) |
| `dated` | `tuple[DatedBlock, ...]` | At most 300 (Q9) |

An empty `BusySet` is valid (FR-3.2).

---

## 4. Planning state (`coursefit_contracts.planning`)

### Goal
| Field | Type | Notes |
|---|---|---|
| `target_credits` | `Credits` | 1–30 (Q9) |
| `per_course_credit_limit` | `Credits \| None` | 0.5–12 (Q9) |
| `requirement_id` | `RequirementId \| None` | None means every SP27 offering (FR-2.4) |

### Constraint (a discriminated union on `kind`; Q7)
Common fields: `id: ConstraintId`, `source_text: str` (the student's own words), and `interpretation: str` (how CourseFit read it, shown back per FR-3.5).

| `kind` | Extra fields | Meaning |
|---|---|---|
| `blocked_time` | `days: tuple[Weekday, ...]` (non-empty), `start: time`, `end: time` | Treated like a weekly busy block, for example "I work Fridays after noon" |
| `no_class_before` | `time: time`, `days: tuple[Weekday, ...]` (empty means every day) | No meeting may start before this time |
| `no_class_after` | `time: time`, `days: tuple[Weekday, ...]` (empty means every day) | No meeting may end after this time |
| `exclude_course` | `course_id: CourseId` | Never recommend this course |

### Preferences (Q8)
| Field | Type | Notes |
|---|---|---|
| `interests` | `tuple[str, ...]` | Short phrases. Cleaned per BR-TX-1. |
| `learning_objectives` | `tuple[str, ...]` | |
| `career_goals` | `tuple[str, ...]` | |
| `time_of_day` | `Literal["morning", "afternoon", "evening", "none"]` | Defaults to `none` |
| `avoid_days` | `tuple[Weekday, ...]` | A soft preference, not binding |
| `must_haves` | `tuple[PreferenceItem, ...]` | Stated explicitly by the student (FR-4.4) |
| `inferred` | `tuple[PreferenceItem, ...]` | Inferred by the model (FR-4.4) |

`PreferenceItem`: `text: str` and `source: Literal["student", "model"]`.

### Assumption and AssumptionOverride (FR-5.7)
`Assumption`: `key: str` (for example `unique_credit`), `statement: str`, `course_id: CourseId | None`, `requirement_id: RequirementId | None`, `overridable: bool`.
`AssumptionOverride`: `key: str` and `holds: bool`. Overrides are stored on the plan as a tuple, with unique keys.

### Selection
| Field | Type | Notes |
|---|---|---|
| `course_id` | `CourseId` | Unique within a plan |
| `combination` | `SectionCombination` | A snapshot, so the plan still knows its meetings if the roster changes |
| `credits` | `Credits` | The value the student chose (FR-5.6) |

### InterviewState
| Field | Type | Notes |
|---|---|---|
| `answers` | `tuple[InterviewAnswer, ...]` | `InterviewAnswer`: `question: str` and `answer: str` |
| `pending_question` | `PendingQuestion \| None` | `PendingQuestion`: `question: str` and `why_it_matters: str` |
| `questions_asked` | `int` | At least 0. U4 enforces the soft ceiling of about 4 (FR-4.2). |

### Plan (the persisted aggregate; FR-1.2)
| Field | Type | Notes |
|---|---|---|
| `id` | `PlanId` | |
| `client_id` | `ClientId` | The owner (NFR-2.4) |
| `version` | `int` | At least 0. Used for optimistic concurrency in U1. |
| `term` | `Term` | |
| `catalog_year` | `CatalogYear` | |
| `goal` | `Goal` | |
| `busy` | `BusySet` | |
| `constraints` | `tuple[Constraint, ...]` | At most 20 (Q9) |
| `preferences` | `Preferences` | |
| `assumption_overrides` | `tuple[AssumptionOverride, ...]` | |
| `interview` | `InterviewState` | |
| `selections` | `tuple[Selection, ...]` | At most 10, with unique course IDs (Q9) |
| `created_at` | `datetime` | Aware, UTC |
| `last_activity` | `datetime` | Aware, UTC. Drives the 30-day cleanup (FR-1.4). |

---

## 5. Tool inputs (`coursefit_contracts.tools.inputs`)

There is one input model per MCP tool (component-methods.md, C1). Each is frozen, uses `extra="forbid"`, and has the limits from Q9.

| Tool | Input model | Fields |
|---|---|---|
| `list_requirements` | `ListRequirementsInput` | `catalog_year: CatalogYear = "2026-27"` |
| `start_plan` | `StartPlanInput` | `term: Term`, `target_credits`, `per_course_credit_limit?`, `requirement_id?` |
| `update_goal` | `UpdateGoalInput` | `plan_id`; and `target_credits`, `per_course_credit_limit`, and `requirement_id`, each optional. A field that is left out is not changed. A field set to `null` is cleared (BR-IN-3). |
| `set_busy_blocks` | `SetBusyBlocksInput` | `plan_id`, `weekly: tuple[WeeklyBlock, ...]`, `dated: tuple[DatedBlock, ...]` |
| `say` | `SayInput` | `plan_id`, `message: str` (1–2,000 characters) |
| `get_recommendations` | `GetRecommendationsInput` | `plan_id` |
| `list_section_options` | `ListSectionOptionsInput` | `plan_id`, `course_id` |
| `select_course` | `SelectCourseInput` | `plan_id`, `course_id`, `combination_id`, `credits: Credits \| None` |
| `remove_course` | `RemoveCourseInput` | `plan_id`, `course_id` |
| `list_plans` | `ListPlansInput` | No fields |
| `get_plan` | `GetPlanInput` | `plan_id` |
| `end_plan` | `EndPlanInput` | `plan_id` |

---

## 6. Tool outputs (`coursefit_contracts.tools.outputs`)

| Model | Fields |
|---|---|
| `RequirementSummary` | `id`, `program`, `category`, `catalog_year`, `source_url` (https URL) |
| `PlanSummary` | `plan_id`, `version`, `term`, `goal`, `selected_credits`, `remaining_credits`, `weekly_block_count`, `dated_block_count`, `constraint_count`, `selection_count` |
| `BusyBlocksSummary` | `weekly_count`, `dated_count`, `active_from: date \| None`, `active_until: date \| None` |
| `PlanListItem` | `plan_id`, `term`, `requirement_id`, `selection_count`, `last_activity` |
| `PlanDetail` | `summary: PlanSummary`, `constraints`, `preferences`, `assumption_overrides`, `selections`, `pending_question` (busy blocks appear only as counts, inside the summary) |
| `SelectionResult` | `plan: PlanSummary`, `turn: TurnResult` |
| `EndPlanResult` | `deleted: Literal[True]` |
| `ToolError` | `code: ErrorCode`, `message: str` (generic, NFR-2.9) |

`ErrorCode` (Q14) takes one of these values: `unauthenticated`, `rate_limited`, `not_found`, `invalid_input`, `infeasible_selection`, `model_unavailable`, or `internal`.

### TurnResult (a discriminated union on `kind`; Q14)
| `kind` | Model | Fields |
|---|---|---|
| `question` | `QuestionTurn` | `question`, `why_it_matters`, `questions_asked`, `interpretation_notes` (up to 10 notes, each at most 500 characters, default empty; added by I-U0-1 in U5, 2026-12-15) |
| `results` | `ResultsTurn` | `recommendations: tuple[Recommendation, ...]` (at most 5, FR-5.9), `interpretation_notes: tuple[str, ...]`, `can_refine: bool` |
| `conflict` | `ConflictTurn` | `blocking_constraints: tuple[BlockingConstraint, ...]` (at least 1), `suggestions: tuple[str, ...]` |
| `ack` | `AckTurn` | `interpretation_notes: tuple[str, ...]` |

`BlockingConstraint`: `source: Literal["busy_blocks", "constraint", "credits", "requirement", "selections"]`, `constraint_id: ConstraintId | None`, `description: str`, and `affected_course_count: int`.

### Recommendation (FR-6.1)
| Field | Type | Notes |
|---|---|---|
| `course_id`, `subject`, `number`, `title` | | |
| `credits_min`, `credits_max` | `Credits` | The course's range |
| `assumed_credits` | `Credits` | The largest value that still fits (FR-5.6) |
| `recommended_combination` | `SectionCombination` | |
| `other_feasible_count` | `int` | At least 0 |
| `matched_requirement` | `RequirementSummary \| None` | |
| `explanation` | `str` | |
| `evidence_quotes` | `tuple[str, ...]` | Quotes from the course description |
| `tradeoffs` | `tuple[str, ...]` | |
| `assumptions` | `tuple[Assumption, ...]` | |
| `prerequisite_text`, `restriction_text` | `str \| None` | Labeled as not checked (`prerequisites_checked: Literal[False]`) |
| `is_async` | `bool` | |

---

## Not in U0

These belong to other units, even though the design names them:
- `Interval`, `BlockedTime`, `FitResult`, `CreditFit`, and `DateRange` belong to U3.
- `RequirementRule`, `RuleMatch`, `RawClass`, and `FieldMap` belong to U2.
- `Interpretation`, `NextStep`, `ModelResult`, and `PromptPayload` belong to U4.
- `IssuedKey` belongs to U1.

They can move into U0 later if two units end up sharing them.
