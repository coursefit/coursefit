# U3 Schedule: Business Logic Model

## 1. How other units call U3

```text
U4 Recommender.recommend(plan)
  blocked = blocked_time(plan, SP27_CALENDAR)                  once per request
  for each candidate course:
      options = feasible_options(course, plan, blocked, limit=1)
      keep if options.total > 0; other_feasible_count = options.total - 1
      assumed = credit_fit(group of the chosen combination, remaining_credits(plan), limit)
  if no candidate is kept:
      explain_infeasibility(candidates, plan, SP27_CALENDAR)   -> ConflictTurn

U4 Recommender.section_options(plan, course_id)
  feasible_options(course, plan, blocked, limit=50)           -> FeasibleSet (Q8)

U5 SelectionService.select(plan, course, combination_id, credits)
  apply_selection(plan, course, combination_id, credits, SP27_CALENDAR)
      -> new Plan, or InfeasibleSelection / InvalidSelection
  U5 also calls selection_conflicts(plan) after constraint changes (Q4)

U5 SelectionService.remove(plan, course_id)
  remove_selection(plan, course_id)                            -> new Plan, or SelectionNotFound
```

## 2. Algorithms

**`blocked_time(plan, calendar, ignore_course=None)`**
1. Expand weekly busy blocks (BR-EX-1). Their source key groups blocks with the same time and date range.
2. Expand dated blocks (BR-EX-2). The source is the dated-blocks group.
3. Expand `blocked_time` constraints (BR-EX-7). Turn `no_class_before` and `no_class_after` into window rules, and collect `exclude_course` constraints.
4. Expand each selection's snapshot meetings (BR-EX-6), skipping `ignore_course`.
5. Sort all blocked intervals by start.

A plan at the size limits produces about 100 × 17 weekly occurrences, 300 dated blocks, 20 × 7 × 17 constraint occurrences, and 10 × 3 × 2 × 17 selection occurrences. That is under 5,000 intervals.

**`check_combination(combo, blocked)`**
1. If the course is excluded, it fails with that source.
2. Any TBA meeting is recorded in `tba_sections`.
3. Expand each non-async section's meetings (BR-EX-3). For each occurrence, binary-search the sorted blocked intervals for overlaps (BR-OV-1) and test the window rules (BR-CN-1, BR-CN-2). Keep the first conflict per section and source.
4. Check the combination's sections against each other for overlap (BR-CB-3).
5. `ok` is true only if every check passed.

**`feasible_combinations(course, blocked, limit)`**
1. For each group, test each section on its own (step 3 above). Drop sections that conflict or are TBA (BR-CB-2).
2. For each group, take the product of the remaining sections per required component, and keep the combinations with no internal overlap (BR-CB-3).
3. Sort (BR-CB-4), count, and cap (BR-CB-5).

**`feasible_options(course, plan, blocked, limit)`**: does the same as above, but skips groups whose credits don't fit (BR-CR-3, BR-CR-4).

**`apply_selection`**: validates (BR-SL-1), resolves credits (BR-SL-2), checks for the idempotent case (BR-SL-4), checks fit against `blocked_time(..., ignore_course)` (BR-SL-3), then adds or replaces the selection (BR-SL-5, BR-SL-6) and returns `plan.model_copy(update=...)`, validated again through U0.

**`explain_infeasibility`**: builds the source list (BR-IF-1). For each source, it builds the blocked time **without that source** and counts the candidates with at least one feasible option. It then ranks the sources (BR-IF-2 to BR-IF-5). That costs (number of sources + 1) feasibility passes over the candidates. The source list is bounded (at most about 100 weekly groups, 20 constraints, and 3 fixed groups), and pruning makes each pass cheap. Performance targets are set in NFR Requirements.

## 3. Required example cases (NFR-4.4 and stories)

| Case | Fixture or setup | Expected |
|---|---|---|
| Empty calendar (US-2.2, S2) | `EMPTY_PLAN` | Every non-TBA course with a non-overlapping combination and fitting credits is feasible |
| Same selection retried (US-5.2) | `apply_selection` twice | The second call returns a plan equal to the first result |
| Lecture fits, required lab conflicts (US-4.1, S3) | `LECTURE_WITH_LAB` and a busy block over every lab | No feasible combination; the conflicts name the labs |
| Back-to-back (US-4.1) | `BACK_TO_BACK_A` selected, `BACK_TO_BACK_B` a candidate | Feasible |
| One-minute overlap (US-4.1) | `BACK_TO_BACK_B` selected, `ONE_MINUTE_OVERLAP` a candidate | Not feasible |
| Partial term (FR-5.3) | `PARTIAL_TERM` (7W1) and a dated block in April | Feasible; the section has ended by April |
| Async (FR-5.4) | `ASYNC_ONLY` with a busy block over its listed meeting | Feasible; async meetings are ignored |
| TBA (FR-5.2, Q3) | `TBA_SECTION` | Not feasible; reported as TBA |
| Spring break (Q2) | A dated block across spring break | Doesn't conflict with weekly classes |
| Daylight saving (BR-CAL-1) | A weekly 10:00 block and a 10:00 meeting | Conflict both before and after March 14 |
| Variable credits (US-5.3, S9) | `VARIABLE_CREDIT`, 3 credits remaining | Assumes 3; selecting with 2 drops remaining by 2; 5 or 0.5 is rejected |
| Remove (US-5.4) | `PLAN_WITH_SELECTION` | Credits and meetings freed; removing again raises `SelectionNotFound` |
| Second selection changes what fits (S5) | Select `BACK_TO_BACK_B` | `ONE_MINUTE_OVERLAP` goes from feasible to not feasible |
| Nothing fits (US-4.6, S6) | A Tue/Thu afternoon block plus Tue/Thu-only candidates | `explain_infeasibility` names the Tue/Thu block and its count |
| Constraint versus selection (Q4) | Add a `no_class_before` 11:00 after selecting a 10:10 course | Selection kept; `selection_conflicts` reports it |

## 4. Testable properties (PBT-01 analysis)

| Category | Property | Rule |
|---|---|---|
| Invariant | `overlaps` is symmetric. Back-to-back intervals never overlap. Any positive overlap is detected. | **PBT-03** |
| Invariant | Every expanded meeting occurrence falls on one of the meeting's days, within its dates, not on a no-class date, and keeps its local wall-clock times across daylight saving | **PBT-03** |
| Invariant (soundness) | Every combination in `feasible_combinations` has one section per required component of one group, and none of its occurrences overlaps blocked time or breaks a window rule | **PBT-03** |
| Oracle (completeness) | Pruned enumeration gives exactly the same feasible set as brute force over every combination | PBT-05 (advisory, included) |
| Metamorphic | Adding a busy block or constraint never grows the feasible set, and removing one never shrinks it | PBT-03 |
| Invariant | With no busy time, constraints, or selections, every non-TBA combination without internal overlap is feasible | PBT-03 |
| Credit invariants | `0 ≤ remaining ≤ target`. `assumed_credits` is allowed, ≤ cap, and the largest such value. Selected credits never exceed the target. | **PBT-03** |
| Round-trip | `remove_selection(apply_selection(p, c), c.id) == p` when `c` wasn't selected before | PBT-02 |
| Idempotence | `apply_selection` twice equals once | PBT-04 (advisory, included) |
| Explanation | For each reported source with count n, relaxing only that source gives exactly n feasible candidates | PBT-03 |

**Generators (PBT-07)**: these reuse `coursefit_contracts.testing.strategies` (courses, plans, busy sets, constraints). U3 adds strategies for intervals and calendars, plus a "small course" strategy so the brute-force oracle stays fast.
