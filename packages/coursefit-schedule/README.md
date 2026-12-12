# coursefit-schedule (U3)

The pure scheduling engine, component C6. It works out which section combinations fit a student's plan, does the credit arithmetic, and applies and removes selections. It does no I/O, reads no clock, and keeps no global state. It depends only on `coursefit-contracts` (U0) and the Python standard library.

The design is in `aidlc-docs/construction/u3-schedule/` (functional design and NFR requirements). The business-rule IDs (BR-...) cited in the docstrings are defined in `functional-design/business-rules.md`.

## Using it (U4, U5)

```python
from coursefit_schedule import (
    SP27_CALENDAR, blocked_time, feasible_options, credit_fit, remaining_credits,
    apply_selection, remove_selection, selection_conflicts, explain_infeasibility,
    InfeasibleSelection, InvalidSelection, SelectionNotFound,
)

blocked = blocked_time(plan, SP27_CALENDAR)                 # build once per request
options = feasible_options(course, plan, blocked, limit=1)  # options.total = full count
if options.total:
    combo = options.combinations[0]
    fit = credit_fit(course.groups[combo.group_index], remaining_credits(plan),
                     plan.goal.per_course_credit_limit)     # fit.assumed_credits (FR-5.6)

plan = apply_selection(plan, course, combination_id, credits, SP27_CALENDAR)
plan = remove_selection(plan, course_id)
conflicts = selection_conflicts(plan, SP27_CALENDAR)        # after constraints change (report only)
reasons = explain_infeasibility(candidates, plan, SP27_CALENDAR)   # -> U0 BlockingConstraint
```

## Error mapping (U6)
| Exception | `ErrorCode` |
|---|---|
| `InfeasibleSelection` | `infeasible_selection` |
| `InvalidSelection` | `invalid_input` |
| `SelectionNotFound` | `not_found` |

Each exception has a `.reason` that is safe to show the student.

## Rules worth knowing
- **Times**: everything is America/New_York wall-clock time. Ends are exclusive, so back-to-back meetings are fine and a one-minute overlap conflicts.
- **Breaks**: class meetings skip February break (Feb 13–16) and spring break (Mar 27 – Apr 4, 2027), verified against the Registrar. Busy blocks don't skip them.
- **Async and TBA**: asynchronous sections never conflict, even when they list meetings. TBA meetings make a combination not feasible, but `enumerate_combinations` still lists it.
- **Selections**: an identical repeat is a no-op, and a different combination or credit value replaces the selection in place. `feasible_options` ignores a course's own selection, so a student can see the sections they could switch to. Selections use their stored snapshot: **U5 must detect roster changes** to selected courses.
- **Credits**: the allowed values are the whole numbers in a group's range plus its fractional ends. The assumed value is the largest that fits.
- **Section options**: `limit=50` for `list_section_options`. `total` is always the full count.

## Tests
```bash
uv run pytest packages/coursefit-schedule                                  # 100 examples per property
HYPOTHESIS_PROFILE=ci uv run pytest packages/coursefit-schedule            # 300 examples
```

Property tests compare pruned enumeration with brute force, check soundness and monotonicity, check that apply then remove returns the original plan, and check that explanation counts are exact. Speed tests check 500 candidates in under 1 s, explanations in under 5 s, a selection in under 50 ms, and a 1 × 20 × 20 course in under 50 ms. U5 can reuse `coursefit_schedule.testing` (strategies and plan builders) through the `testing` extra.
