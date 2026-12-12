# U3 Schedule: Code Generation Plan

**This plan is the single source of truth for U3 Code Generation.** Steps run in order. Each is checked off as soon as it's done. Under Team Standing Rule 2, any design decision made while coding updates the U3 design documents, and `component-methods.md` too if an interface changes. Under Rule 1, the change is also checked against requirements and stories before continuing.

## Unit context
- **Unit**: U3 Schedule, component C6. `packages/coursefit-schedule`, import name `coursefit_schedule`.
- **Owner**: Aryan Patel. Branch `u3-schedule`, stacked on `u0-contracts` (PR #4).
- **Project type**: greenfield modular monolith (uv workspace). Code goes in `packages/`, never in `aidlc-docs/`.
- **Depends on**: U0 `coursefit-contracts` only (runtime), plus `coursefit-contracts[testing]` for tests.
- **Consumers**: U4 (`blocked_time`, `feasible_options`, `credit_fit`, `explain_infeasibility`) and U5 (`apply_selection`, `remove_selection`, `selection_conflicts`, `remaining_credits`).
- **Stories (primary)**: US-2.2, US-4.1, US-4.3, US-4.6, US-5.2, US-5.3, US-5.4. **Demo scenarios**: S1, S2, S3, S5, S6, S9.
- **Database entities**: none.
- **Design inputs**: `aidlc-docs/construction/u3-schedule/functional-design/` and `.../nfr-requirements/`, both approved 2026-12-12.

## Layers that do not apply
API, repository, frontend, migrations, and deployment are N/A. U3 is a pure library.

## Files

```text
pyproject.toml                          # add coursefit-schedule to the dev group and mypy path; pytest importlib mode
.github/workflows/ci.yml                # mypy step covers U3
packages/coursefit-schedule/
  pyproject.toml                        # depends on coursefit-contracts only
  README.md
  src/coursefit_schedule/
    __init__.py                         # public API with __all__
    py.typed
    calendar.py                         # DateRange, TermCalendar, SP27_CALENDAR (verified break dates)
    intervals.py                        # Interval, overlaps, local-to-aware conversion, date iteration
    expansion.py                        # expand_busy, expand_meetings, constraint expansion
    blocked.py                          # SourceKind, Source, BlockedInterval, TimeWindowRule, BlockedTime, blocked_time
    combinations.py                     # Conflict, FitResult, FeasibleSet, enumerate_combinations, check_combination, feasible_combinations
    credits.py                          # CreditFit, allowed_credits, remaining_credits, credit_fit
    options.py                          # feasible_options (time and credits together)
    selection.py                        # apply_selection, remove_selection, selection_conflicts, SelectionConflict
    explain.py                          # explain_infeasibility
    errors.py                           # InfeasibleSelection, InvalidSelection, SelectionNotFound
    testing/strategies.py               # interval, calendar, and small-course generators (PBT-07; `testing` extra)
  tests/
    test_intervals.py
    test_expansion.py
    test_blocked.py
    test_combinations.py
    test_credits.py
    test_selection.py
    test_explain.py
    test_examples.py                    # the 15 required example cases (NFR-4.4, stories, scenarios)
    test_properties.py                  # PBT-02, 03, 04, 05
    test_schedule_performance.py        # NFR-U3-P1 to P4 (unique name: mypy rejects two test_performance modules)
aidlc-docs/construction/u3-schedule/code/code-summary.md
```

## Steps
- [x] **Step 1: Workspace wiring.**
  - Add `coursefit-schedule` (workspace source) to the root dev group.
  - Add its `src` to the mypy path.
  - Set pytest `--import-mode=importlib`, so test files with the same name in two packages don't collide.
  - Extend the CI mypy step to `packages/coursefit-schedule`.
  - Create the package's `pyproject.toml` (depends on `coursefit-contracts` only) and `py.typed`.
- [x] **Step 2: Calendar and intervals.** Write `calendar.py`, with `SP27_CALENDAR`, the verified break dates, and the Registrar URL in a comment (BR-CAL-1 to BR-CAL-3). Write `intervals.py`, with `Interval` and `overlaps` (BR-OV-1, BR-OV-2).
- [x] **Step 3: Expansion.** Write `expansion.py`, implementing BR-EX-1 to BR-EX-7: weekly and dated blocks; meetings skipping break dates; async and TBA handling; constraint windows.
- [x] **Step 4: Blocked time.** Write `blocked.py`: sources with grouping keys and student-facing labels, window rules, excluded courses, a sorted index with binary-search lookup, and `blocked_time(plan, calendar, ignore_course=...)` (BR-EX-6, BR-CN-1 to BR-CN-3).
- [x] **Step 5: Combinations.** Write `combinations.py`, implementing BR-CB-1 to BR-CB-5: enumeration, `check_combination`, pruning, internal overlap, deterministic order, cap, and full count.
- [x] **Step 6: Credits and options.** Write `credits.py` (BR-CR-1 to BR-CR-3) and `options.py` (BR-CR-4).
- [x] **Step 7: Selections.** Write `errors.py` and `selection.py`, implementing BR-SL-1 to BR-SL-9: validation, credits, fit, idempotence, replace in place, limit, remove, and `selection_conflicts` (BR-CN-4).
- [x] **Step 8: Explanations.** Write `explain.py`, implementing BR-IF-1 to BR-IF-6.
- [x] **Step 9: Public API.** Write `__init__.py` with an explicit `__all__`.
- [x] **Step 10: Test generators (PBT-07).** Write `src/coursefit_schedule/testing/strategies.py` (in the package behind a `testing` extra, as in U0, because pytest's importlib mode can't import a helper file from `tests/`; U5 can reuse them) with intervals, calendars, and small courses, reusing the U0 strategies.
- [x] **Step 11: Unit tests.** One test file per module, covering the rules and edge cases: back-to-back, a one-minute overlap, daylight saving, break dates, async, TBA, an internal overlap, credits at the limits, `InvalidSelection` and `SelectionNotFound` cases.
- [x] **Step 12: Required example cases.** `test_examples.py` covers the 15 cases in business-logic-model.md, section 3 (NFR-4.4, S1, S2, S3, S5, S6, S9).
- [x] **Step 13: Property tests.** `test_properties.py` covers every property in business-logic-model.md, section 4: overlap invariants, expansion soundness, feasibility soundness, the brute-force oracle, monotonicity, empty-plan completeness, credit invariants, the apply-then-remove round trip, idempotence, and explanation accuracy.
- [x] **Step 14: Performance tests.** `test_schedule_performance.py` checks NFR-U3-P1 to P4 with generated courses shaped like the roster and a maximum-size plan.
- [x] **Step 15: Verify.** Run `uv lock` and `uv sync --locked`, then ruff, the format check, mypy (U0 and U3, clean cache), pytest in both profiles, and pip-audit. Fix anything that fails.
- [x] **Step 16: Documentation.** Write the package `README.md` and `aidlc-docs/construction/u3-schedule/code/code-summary.md`. Apply Rule 2: if coding changed any design decision, update the U3 design documents and add a row to `inception-carry-back-plan.md`.
- [x] **Step 17: Push and present.** *(Pushed. GitHub CI runs only on pull requests and pushes to master, and `u3-schedule` has no pull request yet, so every CI step was run locally instead; see code-summary.md.)* Commit, push, check CI, and present the Code Generation completion message.

## Story and rule traceability
| Item | Steps |
|---|---|
| US-2.2 (empty schedule) | 3, 5, 12 |
| US-4.1 (feasible shortlist: exclusive ends, lab conflict, async) | 2, 3, 5, 12, 13 |
| US-4.3 (alternative section sets) | 5, 6, 12 |
| US-4.6 (why nothing fits) | 8, 12, 13 |
| US-5.2 (idempotent selection) | 7, 12, 13 |
| US-5.3 (variable credits) | 6, 7, 12 |
| US-5.4 (remove a selection) | 7, 12 |
| PBT-02, 03, 04, 05 | 13 |
| PBT-07 | 10 |
| PBT-08, 09 | 1, 15 (shared profiles, CI) |
| NFR-U3-P1 to P4 | 14 |
| NFR-U3-M2 (strict mypy) | 1, 15 |

## Estimated scope
17 steps, about 12 source files and 11 test files. The source should come to roughly 900–1,200 lines, plus tests.

## Approval
**Code Generation approved 2026-12-13**: A: all 17 plan steps are done, 247 tests and GitHub CI pass, and every speed target is met.
