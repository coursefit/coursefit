# CourseFit Services

Services are thin orchestrators in `packages/coursefit-planning` (`coursefit_planning`, U5). MCP tools call them. They coordinate components and own transaction boundaries (load plan, then change it, then save with a version check). They contain no fit or ranking logic themselves.

---

## S1 — PlanService
**Tools**: `start_plan`, `update_goal`, `set_busy_blocks`, `list_plans`, `get_plan`, `end_plan`
**Uses**: C3 Plan Store, C4 Catalog Rules (to validate `requirement_id`), C6 (to validate busy blocks against the term window)

- **Start or update a goal**: validate the term (SP27) and the credits, and check that the requirement is verified. If the requirement isn't supported, return `invalid_input` with the supported list, and leave the plan unchanged. `update_goal` is rejected if the new target is below the credits already selected, or the new per-course limit is below a selected course's credits. Changing the requirement keeps the selections (U5 FD Q9).
- **Set busy blocks**: validate the whole set first, then replace the old set atomically. On any validation error nothing is written (FR-3.4). A block lying entirely outside Spring 2027 (Jan 25 – May 22, 2027) rejects the whole set; partial overlap is allowed (U5 FD Q8).
- **Get plan, list plans, end plan**: these are always scoped to the client. `end_plan` deletes the plan immediately.

## S2 — ConversationService
**Tool**: `say`
**Uses**: C9 Interview Engine, S3 RecommendationService, C3

The per-turn pipeline (AD-3) is driven by code:

```
1. load plan (owner already verified), check its requirement is still supported, and create the turn-scoped model budget
2. keys     = assumption keys from deterministic eligibility (no model call)   # U5 FD Q1
   interp   = InterviewEngine.interpret(plan, message, budget=budget, assumption_keys=keys)
3. plan     = InterviewEngine.apply(plan, interp)               # pure: constraints, prefs, overrides, answers
4. if interp.wants_results -> recommendations due
   elif interp.clarification -> ask the clarification via C9
   elif only confirmed constraint/override edits -> recommendations due          # U5 FD Q2 (no "results shown" flag)
   else next = InterviewEngine.decide_next(plan, budget=budget, interpretation=interp)
        Ask  -> question
        Stop -> recommendations due
   if asking a question, plan = record_question(plan, question)
5. if recommendations are due, result = S3.shortlist(plan, budget=budget)
6. save plan after the result is ready (version check)
7. return TurnResult with interpretation_notes (how each constraint was read), on question turns too (U5 FD Q3),
   plus a note for each selected course that now clashes or changed in the roster (U5 FD Q7)
```

## S3 — RecommendationService
**Tools**: `get_recommendations`, `list_section_options`, and internally `say` and the selection tools
**Uses**: C10 Recommender

S3 delegates recommendations and section options to C10. U5 owns the planning workflow and persistence. C10 owns the sequence below and calls C7, C5, C4, and C6.

```
1. blocked   = schedule.blocked_time(plan, SP27_CALENDAR)
2. pool      = verified catalog matches or all SP27 courses, excluding earlier selections
3. terms     = expand_terms(plan, budget)                               # LLM step 3 (skipped if no interests yet)
4. retrieved = eligible BM25 matches in score order, or eligible course ID order without interests
5. feasible  = up to 20 candidates with feasible_options(c, plan, blocked).total > 0
6. if no search matches -> results with a refinement note
   if none fit -> conflict: explain_infeasibility(retrieved, plan, SP27_CALENDAR)
7. ranked    = rerank_and_explain(plan, evidence(feasible), budget)     # LLM step 4
8. ranked    = validate_ranked(ranked, evidence(feasible))     # verify course IDs and quotes
9. up to 5  -> choose_combination per course; attach assumptions, prereq text, async flag, counts
```

Model inputs for these steps contain task-relevant preference data and, for ranking, course evidence. Busy blocks and the client ID never enter a prompt (NFR-2.6).

## S4 — SelectionService
**Tools**: `select_course`, `remove_course`
**Uses**: C6, C5, C3, S3

- **Select**:
  1. Load the course and the chosen combination.
  2. Recheck its fit against the current blocked time.
  3. Check that the credits are valid.
  4. Call `apply_selection`, which is idempotent, so the same selection twice gives the same plan.
  5. Save, **before** the refresh (U5 FD Q4).
  6. Return the plan summary with a refreshed shortlist from S3. If the credit target is now met, return an `ack` saying so, with no model call (U5 FD Q5). If the model is unavailable during the refresh, the selection stays saved and the turn is an `ack` asking the student to request recommendations again (U5 FD Q4).
- **Remove**: call `remove_selection`, save, and refresh as above.
- **Infeasible selection**: return `infeasible_selection` with the reason. The plan is unchanged.
- **Existing selections are never changed by U5.** A pick that now clashes with busy time or constraints, or whose sections changed in the roster since it was picked, is kept and reported as a note (U5 FD Q7).
- **Unsupported requirement on a stored plan**: `say`, `get_recommendations`, `list_section_options` and `select_course` return `invalid_input` with the supported list, and the plan is unchanged (U5 FD Q6).

## S5 — DataOpsService (jobs and admin)
**Used by**: C12 Scheduled Jobs, C13 Admin CLI
**Uses**: C5, C3, C2, C4

- `refresh_roster(term)`: fetch at 1 request per second, map the fields, then swap the snapshot atomically. On failure, keep the previous snapshot and log the error.
- `cleanup_idle_plans()`: call `delete_idle(30 days)`.
- `issue_key` and `revoke_key`: pass through to C2.
- `scrape_catalog` and `check_catalog`: pass through to C4's offline tools.

## S6 — BenchmarkService
**Used by**: C14
**Uses**: S1–S4 in process, with `ModelGateway(allow_fallback=False)`

The service runs each scenario:
1. Start the plan.
2. Set its busy blocks.
3. Call `say` with the opening message.
4. Answer each question through `ProfileResponder`.
5. Record the metrics and the shortlist.
6. Check the hard constraints.

*(U8 FD, 2026-12-15:)* Each run uses a fresh in-memory plan repository and a shared roster snapshot file, with no database (Q5 A). A scenario may send up to three student messages, so S7 can send its correction after the first shortlist. The MVP runs S1, S2 and S7 against two models (Q1 A, Q2 A).

---

## Cross-Cutting Orchestration Rules
- **One request, one plan transaction.** Optimistic version checks prevent lost updates when an assistant retries.
- **Fail closed.** Any error before `save` leaves the plan unchanged. Authorization errors return `not_found`. The one deliberate exception is S4: a valid selection is saved before the shortlist refresh, so a later model failure doesn't lose it (U5 FD Q4).
- **No silent retry on a version conflict.** `VersionConflict` is returned to the host as `invalid_input` ("Please try again"); U5 never reloads and repeats a request (U5 FD Q10).
- **Model failures.** When the primary model and the fallback both fail, the service returns `model_unavailable` and the plan is not saved (FR-8.2, NFR-3.2).
- **Latency budget (target 60 s).** Model work shares a 45-second turn budget. Preserve 15 seconds of that budget for ranking while recommendations may be needed. Clamp attempts to the overall caller deadline. U5 gives U4 a deadline 3 s before the caller's, so the save and the reply always fit (U5 NFR-U5-P2).
