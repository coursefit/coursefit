# U0 Contracts: Business Logic Model

U0 has almost no logic of its own. It defines the shapes that other units' logic passes around. This document covers four things: how those shapes flow through the 12 tools, the few pure helpers U0 owns, the fixture set, and the testable properties (PBT-01 analysis).

## 1. Models by tool

Every tool call follows the same path. U6 validates the request into the tool's **input model**, and the service (U5) loads the `Plan` (U1), changes it, and saves it. U6 then returns an **output model** or a `ToolError`.

| Tool | Input | Plan models read or changed | Output |
|---|---|---|---|
| `list_requirements` | `ListRequirementsInput` | none | `tuple[RequirementSummary, ...]` |
| `start_plan` | `StartPlanInput` | creates `Plan` (`Goal`, empty `BusySet`, `Preferences`, `InterviewState`) | `PlanSummary` |
| `update_goal` | `UpdateGoalInput` | `Plan.goal` | `PlanSummary` |
| `set_busy_blocks` | `SetBusyBlocksInput` | replaces `Plan.busy` in full. A validation failure leaves it unchanged (FR-3.4). | `BusyBlocksSummary` |
| `say` | `SayInput` | `constraints`, `preferences`, `assumption_overrides`, `interview` | `TurnResult` (any kind) |
| `get_recommendations` | `GetRecommendationsInput` | reads everything | `TurnResult` (`results` or `conflict`) |
| `list_section_options` | `ListSectionOptionsInput` | reads `busy`, `constraints`, `selections` | `tuple[SectionCombination, ...]` |
| `select_course` | `SelectCourseInput` | adds or keeps a `Selection` (idempotent, FR-6.4) | `SelectionResult` |
| `remove_course` | `RemoveCourseInput` | removes a `Selection` | `SelectionResult` |
| `list_plans` | `ListPlansInput` | none | `tuple[PlanListItem, ...]` |
| `get_plan` | `GetPlanInput` | reads everything | `PlanDetail` |
| `end_plan` | `EndPlanInput` | deletes the plan | `EndPlanResult` |

Because models are frozen (Q11), each change produces a new `Plan`. U5 saves it only after the whole request succeeds, so a failure leaves the stored plan unchanged (NFR-3.2).

### TurnResult choice (made by U5 and U4; U0 fixes the shapes)

```text
say(message)
  constraints or preferences changed, and no results were asked for -> ack
  a follow-up question is worth asking (below about 4)              -> question
  results asked for, or the ceiling reached:
    at least 1 feasible course                                      -> results (up to 5)
    no feasible course                                              -> conflict (at least 1 blocking constraint)
```

### Error mapping (U6 applies it; U0 defines `ToolError` and `ErrorCode`)

| Situation | `ErrorCode` |
|---|---|
| A key is missing or unknown | `unauthenticated` |
| The per-key rate limit is exceeded | `rate_limited` |
| The plan doesn't exist or isn't the caller's; the course or combination is unknown | `not_found` |
| A Pydantic `ValidationError` on input, or a credits value missing for a variable-credit course | `invalid_input` |
| The selected combination no longer fits | `infeasible_selection` |
| OpenRouter is unavailable after a retry and the fallback | `model_unavailable` |
| Anything else | `internal` |

## 2. Pure helpers owned by U0

| Helper | Purpose | Properties |
|---|---|---|
| `combination_id(class_numbers) -> CombinationId` | Builds the canonical ID (BR-ID-4) | The result doesn't depend on input order, and it parses back to the same set of class numbers |
| `parse_combination_id(CombinationId) -> tuple[ClassNumber, ...]` | The inverse of the above | Round-trip with `combination_id` |
| `clean_text_items(items) -> tuple[str, ...]` | BR-TX-1 cleanup | Idempotent; the output has no duplicates ignoring case; order is kept |
| `to_new_york(datetime) -> datetime` | BR-BT-2 time zone handling | Idempotent; the instant is unchanged for aware input |
| `plan_summary(plan, remaining_credits) -> PlanSummary` | Builds the summary without I/O. U3 supplies the remaining credits. | Counts match the plan |

## 3. Fixture set (`coursefit_contracts.fixtures`; Q13)

This is Python code that builds the models directly, with no file I/O. All courses are **fake** but realistic SP27 offerings, with made-up IDs and class numbers.

| Fixture | Case it covers | Used by |
|---|---|---|
| `LECTURE_WITH_LAB` | A lecture (TR 10:10–11:25) plus 3 lab sections, one of which conflicts with a common busy block | U3 lab-conflict test (NFR-4.4), S-scenario with a required-lab conflict |
| `VARIABLE_CREDIT` | Credits 1–4, one lecture | U3 credit fit, FR-5.6 |
| `HALF_CREDIT` | A 1.5-credit course, plus a 0.25-credit course | Q6 decimal credits (both exist in SP27) |
| `ASYNC_ONLY` | One async section that still lists a meeting (as the real roster does) | FR-5.4 |
| `PARTIAL_TERM` | A `7W1` section (Jan 25 – Mar 24), as in the real roster | FR-5.3 date handling |
| `CROSS_LISTED` | An INFO listing and a CS listing that link to each other, with different `CourseId`s | U2 cross-listing join |
| `TBA_SECTION` | A meeting with `time_tba` true | FR-5.2 |
| `BACK_TO_BACK_A`, `BACK_TO_BACK_B` | MWF 10:10–11:00 and MWF 11:00–11:50 | NFR-4.4 back-to-back meetings |
| `ONE_MINUTE_OVERLAP` | MWF 11:49–12:39, overlapping `BACK_TO_BACK_B` by one minute | NFR-4.4 one-minute overlap |
| `MULTI_GROUP` | Two enroll groups with different credits | Q4 group rule |

`COURSES` is a tuple of all of the above, and `COURSES_BY_ID` is a mapping. The sample plans are:
- `EMPTY_PLAN`: no busy blocks (FR-3.2, NFR-4.4)
- `BUSY_PLAN`: weekly classes and work, a few dated events, one `blocked_time` constraint, and preferences
- `PLAN_WITH_SELECTION`: `BUSY_PLAN` plus one selection of `LECTURE_WITH_LAB`

Every fixture is validated when it is imported (frozen, `extra="forbid"`), so a model change that breaks a fixture fails right away (Q13).

**Pre-coding check (Q13)**: done on 2026-12-12 against 361 real SP27 classes (INFO, CS, PE, BIOG, STSCI). Changes made: cross-listed listings have different `CourseId`s; credits use quarter steps; async sections can list meetings; meeting dates are required; `session_code` was added; the group limit was raised to 100; `SP27_WINDOW` is 2027-01-25 to 2027-05-22.

## 4. Testable properties (PBT-01 analysis)

| Category | Property | Rule | Test |
|---|---|---|---|
| Round-trip | For every public model, `validate_json(dump_json(m)) == m` | **PBT-02 (blocking)** | One Hypothesis test per model family, using generators for valid models |
| Round-trip | `parse_combination_id(combination_id(xs)) == sorted(set(xs))` | **PBT-02 (blocking)** | Hypothesis |
| Round-trip | `to_new_york` keeps the instant: `to_new_york(d) == d` for aware `d` | PBT-02 | Hypothesis |
| Invariant | `combination_id` does not depend on input order | PBT-03 (blocking) | Hypothesis, with shuffled input |
| Invariant | Weekday tuples are always stored sorted and unique, whatever the input order | PBT-03 | Hypothesis |
| Idempotence | `clean_text_items(clean_text_items(x)) == clean_text_items(x)`, and the same for `to_new_york` | PBT-04 (advisory) | Hypothesis |
| Invariant | Every valid `Credits` value times 2 is an integer, and JSON keeps the number form | PBT-03 | Hypothesis |
| Oracle | N/A. U0 has no algorithm to compare. | PBT-05 (advisory) | |
| Stateful | N/A. U0 has no state transitions. | PBT-06 (advisory) | |

**Generators (PBT-07)**: domain-aware Hypothesis strategies for every model are kept in a test-support module. They create valid models only, for example a start before an end, credits in quarter steps, and a section per required component. U3 and U5 can then reuse them. Where that module lives, and how Hypothesis is declared as a dependency, is decided in NFR Requirements (PBT-09).

**Example tests** check the rejection cases: an unknown field, a too-long message, too many blocks, start ≥ end, a mismatched combination ID, a TBA meeting with times, a credit value that isn't a quarter step, and a busy block that carries a `title`.
