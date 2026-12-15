# U5 Planning: Business Rules

Rule IDs are `BR-<area>-<n>`. "Q" refers to the answers in `aidlc-docs/construction/plans/u5-planning-functional-design-plan.md`, and "D" to its design defaults. U5 contains no fit, eligibility or ranking logic. It sequences U1–U4 and decides what is saved and what the student sees.

## Transactions and saving (TX)

- **BR-TX-1 (one load, one save; D4, U1 FD Q13)**: Every request that changes a plan loads it once with `plans.get(client_id, plan_id)`, changes the frozen plan in memory, and saves once with `expected_version` equal to the loaded version. `select_course` and `remove_course` are the only exception (BR-SEL-4).
- **BR-TX-2 (ownership, a second check; D2)**: A `None` from `plans.get` raises `NotFound`, whether the plan doesn't exist or belongs to another client. U6's `require_plan_owner` runs first. This check makes sure no U5 path can bypass it.
- **BR-TX-3 (fail closed; NFR-3.2, FR-8.2)**: Any exception before `save` leaves the stored plan unchanged. Nothing is saved after a model failure, a validation failure, or a U3 selection error.
- **BR-TX-4 (save only real changes)**: If the new plan equals the loaded plan (compared by `model_dump()`), U5 doesn't call `save`, so the version doesn't change. This keeps an identical retried selection (US-5.2) and a results-only turn from creating new versions.
- **BR-TX-5 (no retry on conflict; Q10)**: `VersionConflict` from `save` is passed through unchanged. U5 never reloads and repeats a request, so model work is never repeated behind the student's back.
- **BR-TX-6 (read-only methods; D4)**: `list_plans`, `get_plan`, `get_recommendations` and `list_section_options` never call `save`. U6's `require_plan_owner` already records the activity (U1 FD Q11).

## Goal (GOAL)

- **BR-GOAL-1 (term; FR-2.1, US-1.1)**: Only `SP27` is accepted. U0's `Term` literal already rejects anything else at input validation. U5 adds no term check of its own.
- **BR-GOAL-2 (credits; FR-2.5, US-1.1)**: Target credits (1–30) and the optional per-course limit (0.25–12) are validated by U0. U5 stores the limit separately from the total.
- **BR-GOAL-3 (requirement must be supported; US-1.3, FR-7.2)**: When `start_plan` or `update_goal` names a `requirement_id`, it must appear in `catalog.list_supported(plan.catalog_year)` **and** `catalog.get(id)` must return a rule. Otherwise U5 raises `RequirementNotSupported` and nothing is created or changed.
- **BR-GOAL-4 (update semantics; U0 BR-IN-3)**: `update_goal` changes only the fields in `request.provided_fields()`. A field sent as `null` is cleared (`per_course_credit_limit`, `requirement_id`). `target_credits` can't be cleared (U0 enforces this).
- **BR-GOAL-5 (goal can't drop below the picks; Q9)**: `update_goal` raises `GoalBelowSelections` if the new `target_credits` is less than `plan.selected_credits`, or if the new `per_course_credit_limit` is less than any picked course's credits. The message names the credits or the course. Equal values are allowed (0 remaining).
- **BR-GOAL-6 (requirement change keeps picks; Q9)**: Changing or clearing the requirement never removes a selection. Picks are the student's choice.
- **BR-GOAL-7 (plan limit)**: `start_plan` passes U1's `PlanLimitReached` through (20 plans per client, U1 FD Q12).
- **BR-GOAL-8 (new plan state)**: A new plan has an empty `BusySet`, no constraints, default `Preferences`, no overrides, an empty interview, and no selections. Its summary shows remaining credits equal to the target (US-1.1).

## Busy blocks (BUSY)

- **BR-BUSY-1 (replace atomically; FR-3.4, US-2.3)**: `set_busy_blocks` replaces `plan.busy` with the new weekly and dated sets in full. It never merges with the old set.
- **BR-BUSY-2 (validate the whole set first; FR-3.4)**: U0 validates the shape (fields, sizes, start before end, no extra fields, New York time zone). U5 then applies BR-BUSY-3. If any check fails, U5 raises before saving and the old set stays unchanged.
- **BR-BUSY-3 (term window; Q8)**: The window is `SP27_CALENDAR.window` (Jan 25 – May 22, 2027, America/New_York). A block is **entirely outside** when:
  - a dated block ends at or before 00:00 on Jan 25, 2027, or starts at or after 00:00 on May 23, 2027; or
  - a weekly block's `until_date` is before Jan 25, 2027, or its `from_date` is after May 22, 2027 (a weekly block with neither date spans the whole term).

  If any block is entirely outside, U5 raises `BusyBlocksOutsideTerm(count)` and writes nothing. A block that partly overlaps the term is accepted.
- **BR-BUSY-4 (empty set; FR-3.2, US-2.2)**: An empty set is valid. It clears all busy time.
- **BR-BUSY-5 (privacy; NFR-2.1, NFR-2.7)**: The response is `busy_blocks_summary` (counts and active dates only). U5 never logs block contents, and busy blocks never reach a model prompt (U4 enforces the prompt allow-list).
- **BR-BUSY-6 (nothing else changes)**: `set_busy_blocks` changes only `busy`. Selections that now clash are kept and reported on later turns (BR-WARN-1). The response has no field for warnings (Q7).

## Turn outcome in `say` (TURN)

- **BR-TURN-1 (outcome order)**: After `interpret` and `apply`, U5 decides the outcome in this order:
  1. `interp.wants_results` → results due (FR-4.3, US-3.3).
  2. `interp.clarification` is set → ask the clarification (U4 `decide_next` returns `Ask(is_clarification=True)`; it doesn't count toward the about-4 ceiling).
  3. The message was **edit-only** (BR-TURN-2) → results due (Q2; FR-3.5, FR-5.7).
  4. Otherwise `decide_next`: `Ask` → a question; `Stop` → results due (FR-4.1, FR-4.2).
- **BR-TURN-2 (edit-only message; Q2)**: The message is edit-only when `interp.constraint_operations` or `interp.verified_overrides` is non-empty, **and** the interpretation adds no interests, learning objectives, career goals, must-haves or inferences, sets no `time_of_day` or `avoid_days`, and doesn't answer the pending question (`answered_question` is false). A message with any of that content continues the interview normally.
- **BR-TURN-3 (question turn)**: When asking, U5 records the question with `record_question` and returns `QuestionTurn{question, why_it_matters, questions_asked, interpretation_notes}`. The notes are `interp.notes` plus any selection warnings, within the limit (Q3, needs I-U0-1).
- **BR-TURN-4 (results turn)**: When results are due, U5 calls `RecommendationService.shortlist(updated_plan, budget)` and adds `interp.notes` and the selection warnings to the turn's notes (BR-NOTE-1).
- **BR-TURN-5 (one budget)**: One `TurnBudget`, built with a model deadline 3 s before the caller's deadline (`SAVE_RESERVE`, NFR-U5-P2), is shared by `interpret`, `decide_next` and `recommend` in the same `say` (D3; U4 NFR design).
- **BR-TURN-6 (save after the result is ready)**: The plan (constraints, preferences, overrides, interview state, and any recorded question) is saved only after the whole turn result is built. A `ModelUnavailable` at any point saves nothing (BR-TX-3).

## Assumptions (ASM)

- **BR-ASM-1 (keys passed to `interpret`; Q1)**: Before `interpret`, U5 calls `recommender.assumption_keys(plan)` (I-U4-1, CG Q1). U4 runs its deterministic eligibility over `roster.all_courses(plan.term)` and returns the distinct keys of the **overridable** assumptions found (only `unique_credit` today), in first-seen order and at most 50. Non-overridable keys are left out because a student can't override them (decided in CG Step 3). U5 passes them as `assumption_keys`. With no requirement, the result is `()`. This makes no model call. An unsupported requirement raises `UnsupportedRequirement`, which BR-REQ-1 has already ruled out before this point.
- **BR-ASM-2 (an override refreshes results)**: An accepted override is an edit (BR-TURN-2), so an override-only message produces a refreshed shortlist with the affected courses re-evaluated (FR-5.7, US-4.5, S8).

## Requirement still supported (REQ)

- **BR-REQ-1 (check before work; Q6)**: `say`, `get_recommendations`, `list_section_options` and `select_course` first check that a stored plan's `requirement_id` (if any) is still supported (BR-GOAL-3). If it isn't, they raise `RequirementNotSupported` before any model call or change. The plan is unchanged.
- **BR-REQ-2 (the way out)**: The student can still use `update_goal` to choose another requirement or clear it, plus `get_plan`, `list_plans`, `end_plan`, `set_busy_blocks` and `remove_course`.
- **BR-REQ-3 (translate U4's error)**: If U4 raises `UnsupportedRequirement` anyway (a race with a catalog reload), U5 raises `RequirementNotSupported` in its place. Inside the selection refresh (BR-SEL-5), it becomes an `ack` note instead, because the selection is already saved.
- **BR-REQ-4 (message)**: `RequirementNotSupported.public_message` lists the supported IDs from `list_supported`. If the full message would exceed 300 characters, it lists as many as fit and ends with "see list_requirements".

## Recommendations and section options (REC)

- **BR-REC-1 (delegate)**: `get_recommendations` and `shortlist` call `Recommender.recommend(plan, budget=budget)` and return its `ResultsTurn` or `ConflictTurn`. U5 adds notes only (BR-NOTE-1).
- **BR-REC-2 (results before any questions; US-3.3)**: If a `ResultsTurn` is returned and `plan.interview.answers` is empty, U5 adds the note "Answering a few questions about your interests could improve these results." `can_refine` stays true.
- **BR-REC-3 (section options; D5)**: `list_section_options` raises `NotFound` if `roster.get_course(plan.term, course_id)` is `None`. Otherwise it returns `Recommender.section_options(plan, course_id)` unchanged: up to 50 combinations plus the full count. A known course with no feasible combination gives an empty set with a total of 0. Whether U6 shows the count depends on the open carry-back item #8.

## Selection (SEL)

- **BR-SEL-1 (course must exist)**: `select_course` raises `NotFound` if `roster.get_course(plan.term, course_id)` is `None`.
- **BR-SEL-2 (U3 decides)**: U5 calls `apply_selection(plan, course, combination_id, credits, SP27_CALENDAR)`. U3 rechecks the fit against the current blocked time, validates the credits and the per-course limit, and is idempotent (FR-6.4, US-5.1–5.3). Its errors pass through and nothing is saved.
- **BR-SEL-3 (eligibility isn't enforced on picks)**: U5 doesn't require a picked course to match the plan's requirement. The student may pick any SP27 course they found through `list_section_options`, and picks survive requirement changes (BR-GOAL-6).
- **BR-SEL-4 (save, then refresh; Q4)**: The changed plan is saved **before** the shortlist refresh. An identical repeat selection saves nothing (BR-TX-4) but still refreshes.
- **BR-SEL-5 (refresh outcome)**: After saving:
  - **Target met (Q5)**: if `remaining_credits(plan)` is 0, U5 makes no model call and returns `AckTurn` with the note "Your plan meets its {target}-credit target. Raise the target or remove a course to see more options."
  - **Otherwise**: U5 calls `shortlist(plan, budget)`. If it raises `ModelUnavailable` (Q4) or `UnsupportedRequirement` (BR-REQ-3), U5 returns `AckTurn` with a note: "Your selection was saved, but the shortlist couldn't be refreshed right now. Ask for recommendations again in a moment." The saved selection stays.
- **BR-SEL-6 (result)**: `SelectionResult{plan: plan_summary(saved_plan, remaining_credits(saved_plan)), turn}`. The summary always reflects the saved version.
- **BR-SEL-7 (remove)**: `remove_course` calls `remove_selection`. `SelectionNotFound` passes through (`not_found`). On success U5 saves, then refreshes as in BR-SEL-5. The requirement check (BR-REQ-1) doesn't block removal.

## Selected-course warnings (WARN)

- **BR-WARN-1 (clashes; Q7, U3 BR-CN-4)**: On `say`, `get_recommendations`, `select_course` and `remove_course`, U5 calls `selection_conflicts(plan, SP27_CALENDAR)` on the plan being returned. Each clashing pick gives a `SelectionWarning(reason="clash")`. Picks are never changed or removed.
- **BR-WARN-2 (roster changes; Q7, U3 FD Q9)**: For each pick, U5 loads `roster.get_course(plan.term, course_id)`:
  - `None` → `roster_removed`.
  - Otherwise, if the course has no section group containing the same class numbers, or if rebuilding the combination from the current sections differs from the stored snapshot (meetings, dates, or instruction mode) → `roster_changed`.

  The pick keeps its stored snapshot in every case.
- **BR-WARN-3 (wording)**: One note per affected course, naming the course and the action, for example "CS 2110 (your pick) now conflicts with your busy times. It's kept; use list_section_options to choose another section or remove it." or "INFO 2950's sections changed in the Cornell roster since you picked it. Check list_section_options and select again." Notes never include busy-block times or student text.
- **BR-WARN-4 (where the notes go)**: `ResultsTurn.interpretation_notes`, `AckTurn.interpretation_notes`, `QuestionTurn.interpretation_notes` (I-U0-1), and `ConflictTurn.suggestions`.

## Notes and bounds (NOTE)

- **BR-NOTE-1 (merge order)**: Notes are merged in this order: U4's own notes on the turn, then `interp.notes`, then BR-REC-2 or BR-SEL-5 notes, then selection warnings. Duplicates (ignoring case) are dropped.
- **BR-NOTE-2 (U0 limits)**: At most 10 notes, each at most 500 characters. If warnings would push the list past 10, the last kept note becomes "N more selected courses need attention." No note is ever cut mid-sentence; a note over 500 characters is replaced by a shorter fixed message.

## Errors (ERR)

- **BR-ERR-1 (mapping)**: U5 raises only `PlanningInputError` subclasses (→ `invalid_input`) and passes through the U1, U3 and U4 errors listed in domain-entities.md, section 4. U6's `error_boundary` maps everything, and anything unexpected becomes `internal` (NFR-2.9).
- **BR-ERR-2 (safe messages)**: `public_message` uses fixed templates with course IDs, credit values, counts and requirement IDs only. It never echoes the student's message or busy-block contents (NFR-2.7, U0 NFR-U0-S4).
- **BR-ERR-3 (no logging of content)**: U5 doesn't log anything that U1's log-field allow-list wouldn't accept. It adds no free-text log messages (NFR-2.7, carry-back #16).
