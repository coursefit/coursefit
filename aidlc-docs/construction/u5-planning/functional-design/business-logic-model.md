# U5 Planning: Business Logic Model

U5 is the orchestration layer between the MCP tools (U6) or the benchmark (U8) and the components in U1–U4. Each tool maps to one service method. Each method follows a fixed pipeline: load, check, call components, decide, save, return. Rule IDs refer to `business-rules.md`. Types are in `domain-entities.md`.

## 1. Tool to service map

| Tool (U6) | Service method | Model calls | Saves |
|---|---|---|---|
| `start_plan` | `PlanService.start_plan` | none | creates |
| `update_goal` | `PlanService.update_goal` | none | yes, if changed |
| `set_busy_blocks` | `PlanService.set_busy_blocks` | none | yes, if changed |
| `list_plans` | `PlanService.list_plans` | none | no |
| `get_plan` | `PlanService.get_plan` | none | no |
| `end_plan` | `PlanService.end_plan` | none | deletes |
| `say` | `ConversationService.say` | interpret; then follow_up, or expand_terms + rank | yes, if changed, after the result is ready |
| `get_recommendations` | `RecommendationService.get_recommendations` | expand_terms + rank | no |
| `list_section_options` | `RecommendationService.list_section_options` | none | no |
| `select_course` | `SelectionService.select_course` | expand_terms + rank (skipped when the target is met) | yes, **before** the refresh |
| `remove_course` | `SelectionService.remove_course` | expand_terms + rank | yes, **before** the refresh |

`list_requirements` doesn't touch a plan. U6 calls `catalog.list_supported` directly.

## 2. S1 PlanService

```text
start_plan(client_id, req)
  1. if req.requirement_id: check_supported(req.requirement_id)           # BR-GOAL-3
  2. plan = plans.create(client_id, Goal(req.target_credits, req.per_course_credit_limit,
                                         req.requirement_id))              # PlanLimitReached passes through
  3. return plan_summary(plan, remaining_credits(plan))                     # remaining = target (US-1.1)

update_goal(client_id, req)
  1. plan = load(client_id, req.plan_id)                                   # BR-TX-2
  2. goal = plan.goal with each field in req.provided_fields() replaced     # BR-GOAL-4 (null clears)
  3. if goal.requirement_id changed and is not None: check_supported(...)  # BR-GOAL-3
  4. check goal.target_credits >= plan.selected_credits and
           every selection.credits <= goal.per_course_credit_limit         # BR-GOAL-5 -> GoalBelowSelections
  5. new = plan with goal; save_if_changed(plan, new)                       # BR-TX-1, BR-TX-4
  6. return plan_summary(new, remaining_credits(new))

set_busy_blocks(client_id, req)
  1. plan = load(...)
  2. busy = BusySet(weekly=req.weekly, dated=req.dated)                    # U0 already validated the shape
  3. outside = blocks entirely outside SP27_CALENDAR.window                 # BR-BUSY-3
     if outside: raise BusyBlocksOutsideTerm(len(outside))                 # nothing written (FR-3.4)
  4. new = plan with busy; save_if_changed(plan, new)                       # full replace (BR-BUSY-1)
  5. return busy_blocks_summary(busy)

list_plans(client_id)        -> plans.list(client_id)
get_plan(client_id, id)      -> plan_detail(load(...), remaining_credits(plan))   # busy blocks as counts only
end_plan(client_id, id)      -> plans.delete(...) or raise NotFound; EndPlanResult()
```

`check_supported(id)` passes when `id` is in `catalog.list_supported("2026-27")` and `catalog.get(id)` is not `None`. Otherwise it raises `RequirementNotSupported(supported_ids)` (BR-REQ-4).

## 3. S2 ConversationService: the `say` pipeline

```text
say(client_id, req, deadline)
  1. plan   = load(client_id, req.plan_id)
  2. check_stored_requirement(plan)                                         # BR-REQ-1, before any model call
  3. budget = TurnBudget(deadline=deadline - SAVE_RESERVE)                   # one per request (BR-TURN-5)
  4. keys   = recommender.assumption_keys(plan)                             # BR-ASM-1: deterministic, no model (I-U4-1)
  5. interp = interview.interpret(plan, req.message, budget=budget, assumption_keys=keys)
  6. updated = interview.apply(plan, interp)
  7. outcome (BR-TURN-1):
       interp.wants_results                   -> results
       interp.clarification                   -> ask (decide_next returns the clarification)
       is_edit_only(interp)                   -> results                    # Q2, BR-TURN-2
       else decide_next(updated, budget, interp): Ask -> ask, Stop -> results
  8. ask:     updated = record_question(updated, ask)
              turn = QuestionTurn(ask.question, ask.why_it_matters,
                                  updated.interview.questions_asked,
                                  interpretation_notes = notes(interp, warnings(updated)))   # Q3
     results: turn = recommendations.shortlist(updated, budget=budget)
              turn = add_notes(turn, interp.notes, BR-REC-2 note, warnings(updated))
  9. save_if_changed(plan, updated)                                         # only now (BR-TURN-6)
 10. return turn
  # ModelUnavailable at step 5, 7 or 8 -> propagates; nothing saved (BR-TX-3)
  # UnsupportedRequirement at step 8   -> RequirementNotSupported; nothing saved (BR-REQ-3)
```

```mermaid
sequenceDiagram
    participant T as U6 say tool
    participant S2 as S2 ConversationService
    participant R as U1 PlanRepository
    participant I as U4 InterviewEngine
    participant S3 as S3 RecommendationService
    participant C as U4 Recommender
    T->>S2: say(client_id, plan_id, message, deadline)
    S2->>R: get(client_id, plan_id)
    R-->>S2: plan (version v)
    S2->>S2: check requirement, assumption keys, new TurnBudget
    S2->>I: interpret(plan, message, budget, keys)
    I-->>S2: interp
    S2->>I: apply(plan, interp)
    I-->>S2: updated
    alt results due
        S2->>S3: shortlist(updated, budget)
        S3->>C: recommend(updated, budget)
        C-->>S3: results or conflict
        S3-->>S2: turn plus notes
    else ask
        S2->>I: decide_next(updated, budget, interp)
        I-->>S2: Ask
        S2->>S2: record_question, QuestionTurn with notes
    end
    S2->>R: save(updated, expected_version v)
    S2-->>T: TurnResult
```

Text alternative: the tool calls `say`. S2 loads the plan, checks the requirement, computes assumption keys and creates one budget. It asks U4 to interpret the message and apply it. If results are due, S2 asks S3 for a shortlist, which calls U4's recommender, and the notes are added. Otherwise S2 asks U4 whether to ask a follow-up, records the question, and builds a question turn with notes. Only then does S2 save the plan with the loaded version, and it returns the turn.

## 4. S3 RecommendationService

```text
get_recommendations(client_id, plan_id, deadline)
  1. plan = load(...); check_stored_requirement(plan)                       # BR-REQ-1
  2. turn = shortlist(plan, budget=TurnBudget(deadline=deadline - SAVE_RESERVE))
  3. return add_notes(turn, BR-REC-2 note, warnings(plan))                  # never saves (BR-TX-6)

shortlist(plan, budget)                                                     # no load, no save
  -> recommender.recommend(plan, budget=budget)                             # C10 owns retrieval, fit, ranking

list_section_options(client_id, plan_id, course_id)
  1. plan = load(...); check_stored_requirement(plan)
  2. roster.get_course(plan.term, course_id) is None -> NotFound            # BR-REC-3
  3. return recommender.section_options(plan, course_id)                    # FeasibleSet (<= 50 + total)
```

## 5. S4 SelectionService

```text
select_course(client_id, req, deadline)
  1. plan = load(...); check_stored_requirement(plan)                       # BR-REQ-1
  2. course = roster.get_course(plan.term, req.course_id) or raise NotFound # BR-SEL-1
  3. new = apply_selection(plan, course, req.combination_id, req.credits, SP27_CALENDAR)
           # InvalidSelection / InfeasibleSelection pass through; nothing saved (BR-SEL-2)
  4. saved = save_if_changed(plan, new)                                     # BEFORE the refresh (Q4)
  5. turn = refresh(saved, deadline)                                        # BR-SEL-5
  6. return SelectionResult(plan_summary(saved, remaining_credits(saved)), turn)

remove_course(client_id, req, deadline)
  1. plan = load(...)                                                       # no requirement check (BR-REQ-2)
  2. new = remove_selection(plan, req.course_id)                            # SelectionNotFound passes through
  3. saved = save(new, expected_version=plan.version)
  4-5. as select_course steps 5-6

refresh(saved, deadline)
  if remaining_credits(saved) == 0: return AckTurn("target met" note)       # Q5, no model call
  try:    turn = shortlist(saved, budget=TurnBudget(deadline=deadline - SAVE_RESERVE))
  except ModelUnavailable or UnsupportedRequirement:
          return AckTurn("saved, couldn't refresh" note) + warnings          # Q4, BR-REQ-3
  return add_notes(turn, warnings(saved))
```

```mermaid
sequenceDiagram
    participant T as U6 select_course tool
    participant S4 as S4 SelectionService
    participant R as U1 PlanRepository
    participant K as U2 RosterRepository
    participant U3 as U3 apply_selection
    participant S3 as S3 RecommendationService
    T->>S4: select_course(client_id, plan_id, course_id, combination_id, credits)
    S4->>R: get(client_id, plan_id)
    R-->>S4: plan (version v)
    S4->>K: get_course(SP27, course_id)
    K-->>S4: course
    S4->>U3: apply_selection(plan, course, combination_id, credits)
    U3-->>S4: new plan, or InvalidSelection or InfeasibleSelection
    S4->>R: save(new, expected_version v)
    R-->>S4: saved (version v+1)
    alt remaining credits are 0
        S4->>S4: ack, target met
    else
        S4->>S3: shortlist(saved, budget)
        S3-->>S4: results or conflict, or ModelUnavailable becomes ack
    end
    S4-->>T: SelectionResult(summary, turn)
```

Text alternative: the tool calls `select_course`. S4 loads the plan and the course, and asks U3 to apply the selection. U3 either returns the new plan or raises an error, in which case nothing is saved. S4 saves the new plan first. If no credits remain, it returns an acknowledgement that the target is met. Otherwise it asks S3 for a refreshed shortlist. A model failure at that point becomes an acknowledgement, and the selection stays saved. S4 returns the summary of the saved plan with the turn.

## 6. Shared helpers

| Helper | Behavior | Rules |
|---|---|---|
| `load(client_id, plan_id)` | `plans.get` or raise `NotFound` | BR-TX-2 |
| `save_if_changed(old, new)` | `new` if `old.model_dump() == new.model_dump()`, else `plans.save(new, old.version)` | BR-TX-1, BR-TX-4 |
| `check_stored_requirement(plan)` | `check_supported(plan.goal.requirement_id)` when set | BR-REQ-1 |
| `recommender.assumption_keys(plan)` (U4, I-U4-1) | distinct keys from U4 eligibility over `roster.all_courses`, at most 50 | BR-ASM-1 |
| `is_edit_only(interp)` | the definition in BR-TURN-2 | BR-TURN-2 |
| `warnings(plan)` | `selection_conflicts` plus the roster comparison, as `SelectionWarning`s | BR-WARN-1, BR-WARN-2 |
| `add_notes(turn, ...)` | merge, dedupe and bound the notes into the right field | BR-NOTE-1, BR-NOTE-2, BR-WARN-4 |
| `within_term(block)` | the term-window test | BR-BUSY-3 |

## 7. Demo scenarios S1–S10 (the unit's "Done when")

Each scenario is an in-process service test using `FakeModelGateway` scripted with `(task, response)` pairs, `InMemoryRosterRepository` over the U0 fixture courses, the verified rule file, and a disposable Postgres `PlanRepository`. Each test asserts the order of `gateway.calls` (task names), as the U4 README describes.

| # | Scenario | Service path and what is asserted |
|---|---|---|
| S1 | Busy schedule plus a plain-language work constraint | `set_busy_blocks`, then `say("I work Fridays after noon ...")`: the constraint is stored, the notes show its interpretation (on a question turn too, Q3), and no recommended combination overlaps a busy block or the constraint. |
| S2 | Empty schedule, no requirement | `start_plan` with no requirement, `say` asking for results: the candidates come from all fixture courses, with the BR-REC-2 note. |
| S3 | Lecture fits but required lab conflicts | Results exclude that course or choose a lab that fits. A `select_course` of the conflicting combination raises `InfeasibleSelection`, and the stored version is unchanged. |
| S4 | Unsupported requirement requested | `start_plan` or `update_goal` with an unknown ID raises `RequirementNotSupported` listing the supported IDs, and nothing is created or changed. |
| S5 | Second selection changes what fits | Two `select_course` calls. After the second, the refreshed shortlist has no course that clashes with either pick, and remaining credits drop each time. |
| S6 | No course satisfies the must-haves | `get_recommendations` returns `ConflictTurn` with at least one blocking constraint, and nothing is saved. |
| S7 | Misread constraint corrected | `say` with a correction only: edit-only (Q2), so the constraint is replaced and the shortlist is recomputed in the same turn. |
| S8 | Double-count assumption overridden | The keys passed to `interpret` include the requirement's assumption key (Q1). The override is stored and the refreshed results re-evaluate it. |
| S9 | Variable-credit course selected at a lower value | `select_course` with `credits` below the assumed value: stored at that value; remaining credits reflect it. |
| S10 | Plan resumed in a later session | `list_plans` then `get_plan` return the same goal, constraints, overrides, picks and pending question; a following `say` continues the interview. |

Additional example tests: a model failure in `say` (the stored version is unchanged); a model failure during the selection refresh (the selection saved, an `ack` returned, Q4); target met (no model call, Q5); a stored plan whose requirement is no longer supported (Q6); a clash after new busy blocks and a roster change to a pick, both reported as notes (Q7); wrong-year busy blocks rejected and the old set kept (Q8); `update_goal` below the picks rejected (Q9); `VersionConflict` passed through (Q10); and another client's plan returning `NotFound` on every method.

## 8. Testable properties (PBT)

U5 is orchestration, not the deterministic core that NFR-4.3 makes blocking. These properties are still worth testing with Hypothesis, reusing the generators from `coursefit_contracts.testing` and `coursefit_schedule.testing`. The NFR Requirements stage decides which become required.

| Property | Category | Statement |
|---|---|---|
| P-U5-1 Fail closed | Invariant | For any request whose dependency raises (a model, U3 or validation error), the stored plan before and after is identical, including its version. |
| P-U5-2 Idempotent selection | Idempotence | Applying the same valid `select_course` twice leaves the same stored plan and version as applying it once. |
| P-U5-3 Busy replace | Invariant | After a successful `set_busy_blocks`, the stored `busy` equals the request's set exactly. After a rejected one, it equals the previous set. |
| P-U5-4 Term window | Oracle | `within_term` agrees with a brute-force check that expands each block's dates and tests intersection with the window. |
| P-U5-5 Notes bound | Invariant | `add_notes` never returns more than 10 notes or a note over 500 characters, and it keeps the U4 and interpretation notes ahead of the warnings. |
| P-U5-6 Goal guard | Invariant | After any accepted `update_goal`, `target_credits >= selected_credits` and every pick is within the per-course limit. |
