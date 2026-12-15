# U5 Planning Functional Design Plan

**Owner**: Uday Tyagi

**Components**: S1 PlanService, S2 ConversationService, S3 RecommendationService, S4 SelectionService

**Package**: `packages/coursefit-planning` (`src/coursefit_planning/{plan,conversation,recommendation,selection}.py`)

**Branch**: `u5-planning`

## Inputs and boundaries

- The [unit definition](../../inception/application-design/unit-of-work.md), the [services design](../../inception/application-design/services.md), and the [component interfaces](../../inception/application-design/component-methods.md) define S1–S4. component-methods.md has no S1–S4 signatures yet, so this design adds them.
- The [story map](../../inception/application-design/unit-of-work-story-map.md) makes U5 primary for US-1.1, US-1.3, US-2.1, US-2.3, US-3.3 and US-5.1, and a contributor to US-2.2, 2.4, 2.5, 3.1, 3.2, 4.1, 4.3, 4.5, 4.6, 5.2–5.4, 6.2 and 6.4.
- Requirements: FR-1.2–1.4, FR-2.1–2.5, FR-3.4, FR-3.5, FR-4.3, FR-5.7, FR-6.2–6.4, FR-8.2, NFR-2.4, NFR-2.6, NFR-3.2.
- **Upstream code that U5 calls** (all merged on master):
  - U0: `Plan`, `Goal`, the tool inputs, `TurnResult`, `PlanSummary`, `PlanDetail`, `SelectionResult`, and the `plan_summary`, `plan_detail` and `busy_blocks_summary` helpers.
  - U1: `PlanRepository` (`create`, `get`, `list`, `save(plan, expected_version)`, `delete`), and the errors `NotFound`, `PlanLimitReached` and `VersionConflict`. One load and one save per request (U1 FD Q13 A). `VersionConflict` maps to `invalid_input` (U1 FD Q10 A).
  - U2: `RuleCatalog.get` and `list_supported` (C4). If `get` returns `None` for a stored plan's requirement, treat it as unsupported and keep the plan (C4 code summary). `RosterRepository.get_course` (C5).
  - U3: `apply_selection(plan, course, combination_id, credits, calendar)`, `remove_selection`, `selection_conflicts`, `remaining_credits`, `SP27_CALENDAR`, and the errors `InfeasibleSelection`, `InvalidSelection` and `SelectionNotFound`. Selections are snapshots, so U5 detects roster changes to selected courses (U3 FD Q9).
  - U4: `InterviewEngine` (`interpret`, `apply`, `decide_next`), `record_question`, `Recommender` (`recommend`, `section_options`), `TurnBudget`, and the errors `ModelUnavailable` and `UnsupportedRequirement`. U5 creates one budget per turn, passes the assumption keys it previously displayed, and saves only after the model work succeeds (U4 README, NFR design).
- **Tests use** `FakeModelGateway` (scripted `(task, response_or_error)` pairs, with `.calls` recorded), `InMemoryRosterRepository` with U0 fixture courses, `InMemoryPlanRepository`, and a disposable Postgres for the S1–S10 service tests (unit-of-work "Done when").
- U5 contains no fit, eligibility or ranking logic. Those stay in U3, U2 and U4.

## Design defaults (not asked; follow existing decisions)

- **D1 Service shape.** S1–S4 are classes built once per Lambda instance from their dependencies (`PlanRepository`, `RuleCatalog`, `RosterRepository`, `InterviewEngine`, `Recommender`). Every method takes `client_id` and, where relevant, `plan_id`, and returns U0 types only (unit-of-work-dependency.md). No module-level instances.
- **D2 Ownership, a second check.** U6 calls `require_plan_owner` before the service. U5 still loads with `plans.get(client_id, plan_id)`, which is scoped to the client, and raises `NotFound` on `None`.
- **D3 Deadline.** Model-backed methods take the caller's monotonic `deadline` and build one `TurnBudget(deadline=...)` per request (U4 NFR design). U8 passes its own deadline.
- **D4 Saving.** Load once, change the frozen plan in memory, save once with `expected_version=plan.version`. Read-only methods (`get_plan`, `list_plans`, `list_section_options`, and `get_recommendations` unless Q2 changes this) never save.
- **D5 Section options.** An unknown `course_id` raises `NotFound` (U0 error mapping). A known course with no feasible combination returns an empty set with a total of 0. S3 passes U4's `FeasibleSet` (up to 50 options plus the full count) through unchanged, so the open carry-back item #8 (FR-6.2, US-4.3) can be decided either way without changing U5.

## Plan

- [x] 1. Review the unit scope, requirements, stories, and upstream interfaces and handoffs.
- [x] 2. Draft the Functional Design plan and record unresolved decisions.
- [x] 3. Collect answers and reasons. Resolve any ambiguity.
- [x] 4. Write `domain-entities.md`: service classes and their dependencies, method signatures, internal value types, and the exceptions U5 raises or passes through.
- [x] 5. Write `business-rules.md`: goal and busy-block validation, turn outcome choice, save rules (fail closed), selection and refresh, unsupported requirements, selected-course warnings, and error mapping.
- [x] 6. Write `business-logic-model.md`: the per-method pipelines (S1–S4), sequence diagrams for `say` and `select_course`, scenario coverage S1–S10, and the testable properties.
- [x] 7. Add the S1–S4 signatures to `component-methods.md` and update `services.md` where a decision changes it. Check requirements and story impact (Team Standing Rule 1) and propose edits for approval.
- [x] 8. Present the design for approval.
- [x] 9. Record approval and mark Functional Design complete in `aidlc-state.md`.

## Questions

Record each answer as a letter **and a reason** (Team Standing Rule 3), for example `A: no contract change needed`.

### Question 1 — Which assumption keys does `say` pass to U4?
To accept an override such as "I haven't counted that course toward anything else" (US-4.5), U4's `interpret` must be told which assumption keys the student has seen. The `Plan` doesn't record what the last shortlist displayed.

A) Recompute them. Before interpreting, U5 runs U4's deterministic eligibility for the plan's requirement over the roster snapshot and passes every assumption key it produces. This involves no model call and no contract change. It can include keys from courses that weren't in the top five. (Recommended)

B) Store them. Add an optional field to U0's `Plan` that records the assumption keys of the last shortlist, written when results are shown. This is exact, but it's a U0 contract change that all owners review.

C) Pass none. Overrides are accepted only for keys already in `assumption_overrides`. A first override could then never be accepted, which breaks US-4.5 and scenario S8.

D) Other (describe after the answer tag).

[Answer]: A: recompute keys, no model call and no U0 contract change.

### Question 2 — What does `say` return when a message only changes a constraint or an assumption?
For example, "actually I'm free Friday mornings" fixes a misread constraint (US-2.5, S7). services.md says to recompute results if results were shown before, but nothing records that. U0's sketch returns `ack` instead.

A) Always recompute. A message that only edits confirmed constraints or overrides makes results due, so the shortlist refreshes as FR-3.5 and FR-5.7 say. This costs one ranking call. The interview is skipped only when the message has nothing else in it. (Recommended)

B) Always acknowledge. Return `ack` with the interpretation notes. The host or student then calls `get_recommendations`. This needs no model call, but the shortlist doesn't refresh until asked, which bends FR-3.5 ("the shortlist is recomputed").

C) Remember. Add a `results_shown` flag to U0's `Plan` (a contract change) and follow services.md exactly: recompute if results were shown before, otherwise continue the interview.

D) Other (describe after the answer tag).

[Answer]: A: always recompute so the shortlist refreshes per FR-3.5 and FR-5.7.

### Question 3 — How are interpretation notes shown when the turn returns a follow-up question?
FR-3.5 says a constraint binds right away and the response shows how it was read. U0's `QuestionTurn` has no `interpretation_notes` field, so a message like "I work Fridays after noon, and I like data science" followed by a question would hide the interpretation.

A) Add an optional `interpretation_notes` field (default empty, at most 10) to U0's `QuestionTurn`. This is a small, backward-compatible contract change; Aryan reviews it. (Recommended)

B) Fold the notes into `why_it_matters`. No contract change, but it mixes two messages and can exceed the 500-character limit.

C) Return `ack` with the notes and keep the question pending. The student sees the question only on the next turn or in `get_plan`.

D) Other (describe after the answer tag).

[Answer]: A: small backward-compatible field so the interpretation is visible with the follow-up question.

### Question 4 — If the shortlist refresh after a selection fails, is the selection saved?
`select_course` and `remove_course` return a refreshed shortlist (FR-6.4), which needs model calls. The selection itself is deterministic and has already passed U3's checks.

A) Save the selection first, then refresh. If the model is unavailable, return the saved plan summary with an `ack` turn saying the shortlist couldn't be refreshed and to ask again. The student's valid choice isn't lost to an OpenRouter outage. (Recommended)

B) Fail closed for the whole request. Return `model_unavailable` and don't save the selection. This is strictest against services.md, but a model outage blocks building a schedule.

C) Other (describe after the answer tag).

[Answer]: A: save the valid selection first so a model outage never loses the student's choice.

### Question 5 — What does the refresh show once the selections reach the target credits?
With 9 target credits and 9 selected, nothing else fits, so U4 would return a `conflict` blaming credits.

A) Skip the refresh. Return an `ack` saying the plan meets its credit target, with no model call. The student can raise the target or remove a course to see more. (Recommended)

B) Refresh anyway and return U4's `conflict`. That's consistent, but it reads as an error at the moment of success.

C) Other (describe after the answer tag).

[Answer]: A: Reaching the credit target is the student's goal, so the reply should confirm success ("target met"), not show a conflict that reads as an error. Skipping the refresh also saves a model call. The student can raise the target or remove a course to see more options.

### Question 6 — What happens when a stored plan's requirement is no longer supported?
A rule can be unverified after a plan was made (C4 returns `None`, U4 raises `UnsupportedRequirement`).

A) Return `invalid_input` saying the requirement is no longer supported, naming the supported requirement IDs. Keep the plan unchanged, so the student can choose another or clear it with `update_goal`. This matches US-1.3 and the C4 handoff. (Recommended)

B) Clear the requirement automatically, search all SP27 courses, and add a note. This is smoother, but it changes the plan without the student asking.

C) Other (describe after the answer tag).

[Answer]: A: Changing a saved plan without the student asking would be surprising and could hide why the results changed. Returning invalid_input with the supported requirement IDs keeps the plan intact and lets the student choose another requirement or clear it, consistent with US-1.3 and the C4 handoff.

### Question 7 — How are problems with already-selected courses reported?
Two cases: (1) the roster changed a selected course's sections since it was selected (U3 FD Q9), and (2) new busy blocks or a new constraint now clash with a selection (U3 BR-CN-4: kept, only reported). Neither `PlanDetail` nor `PlanSummary` has a warnings field.

A) Report them as notes. Add one short note per affected course to the turn U5 returns (`results`, `ack` or `conflict` notes or suggestions) on `say`, `get_recommendations`, `select_course` and `remove_course`. Never change the selection. No contract change. (Recommended)

B) Add a `selection_warnings` field to `PlanSummary` and `PlanDetail` (a U0 contract change), so `get_plan` and `set_busy_blocks` also show them.

C) Don't report; only recheck when the student selects again.

D) Other (describe after the answer tag).

[Answer]: A, covering both cases (clashes, and roster changes to a picked course's sections, confirmed in a follow-up): Students need to know when a chosen course no longer fits, but the choice is theirs, so we never remove it automatically. Short notes on the turns they already see deliver the warning without a U0 contract change. Silently ignoring the clash until they reselect would mislead them.

### Question 8 — Should busy blocks outside Spring 2027 be rejected?
services.md says S1 validates busy blocks against the term window (Jan 25 – May 22, 2027). A host can send the wrong year, for example 2026 dates.

A) Reject the whole set (`invalid_input`, nothing written, FR-3.4) if any block lies entirely outside the term: a dated block, or a weekly block whose `from_date`–`until_date` range misses the term. Partial overlap is fine. This catches wrong-year mistakes. (Recommended)

B) Accept them. Blocks outside the term can never clash, and the summary's active date range shows what was stored.

C) Other (describe after the answer tag).

[Answer]: A, the term window (the user said "reject busy times from the wrong year"; the reason's allowance for blocks that start before or end after the term confirms the window check): A host sending 2026 dates is a likely mistake. Accepting those blocks would make every course look free and produce wrong recommendations. Rejecting the whole set with nothing written follows FR-3.4, and partial overlap stays allowed for blocks that legitimately start before or end after the term.

### Question 9 — Can `update_goal` make existing selections not fit the goal?
For example, lowering target credits from 9 to 3 with 6 credits selected, or lowering the per-course limit below a selected course's credits.

A) Reject with `invalid_input` and a message naming the problem (for example "6 credits are already selected; remove a course first"). Changing the requirement is allowed and keeps the selections, since they're the student's choice. (Recommended)

B) Allow it. Keep the selections, show 0 remaining credits, and add a note.

C) Other (describe after the answer tag).

[Answer]: A: A goal smaller than what's already selected leaves the plan in a state that makes no sense. A clear message like "6 credits are already selected; remove a course first" tells the student exactly what to do. Changing only the requirement still keeps their selections, since those are their choice.

### Question 10 — Should U5 retry when another request saved the plan first?
U1 raises `VersionConflict`, which maps to `invalid_input` with "This plan was changed by another request. Please try again." (U1 FD Q10 A).

A) No retry. Pass it through. The host assistant retries, and model turns are never repeated behind the student's back. (Recommended)

B) Retry once, but only for deterministic writes (`update_goal`, `set_busy_blocks`, `select_course`, `remove_course`): reload, reapply, save. Model turns are not retried.

C) Other (describe after the answer tag).

[Answer]: A: Silently retrying could repeat model work or apply a change twice behind the student's back. Passing the version conflict to the host keeps behaviour predictable. The host assistant can simply resend the request, and the message already tells the student to try again.
