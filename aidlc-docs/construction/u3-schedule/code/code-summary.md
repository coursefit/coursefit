# U3 Schedule: Code Summary

Generated 2026-12-12 from `aidlc-docs/construction/plans/u3-schedule-code-generation-plan.md`. Branch `u3-schedule`, stacked on `u0-contracts` (PR #4).

## Files

| Path | Purpose |
|---|---|
| `pyproject.toml` (root) | Adds `coursefit-schedule[testing]` to the dev group, adds its `src` to the mypy path, sets pytest `--import-mode=importlib`, and allows S311 in tests |
| `.github/workflows/ci.yml` | The mypy step now covers U0 and U3 |
| `packages/coursefit-schedule/pyproject.toml` | Runtime dependency: `coursefit-contracts` only. A `testing` extra brings in `coursefit-contracts[testing]`. |
| `src/coursefit_schedule/calendar.py` | `DateRange`, `TermCalendar`, and `SP27_CALENDAR` with the verified break dates and the Registrar URL |
| `src/coursefit_schedule/intervals.py` | `Interval` (New York wall clock), `overlaps`, `local_interval`, `sorted_overlap` |
| `src/coursefit_schedule/expansion.py` | `matching_dates` (week-stepping), `expand_weekly`, `expand_meetings` |
| `src/coursefit_schedule/blocked.py` | `SourceKind`, `Source`, `BlockedInterval`, `TimeWindowRule`, `BlockedTime` (sorted index), `expand_busy`, `blocked_time`, `without` |
| `src/coursefit_schedule/combinations.py` | `Conflict`, `FitResult`, `FeasibleSet`, the per-call `SectionAnalysis` cache, `enumerate_combinations`, `check_combination`, `feasible_combinations` |
| `src/coursefit_schedule/credits.py` | `CreditFit`, `allowed_credits`, `remaining_credits`, `credit_fit`, `format_credits` |
| `src/coursefit_schedule/options.py` | `feasible_options` (time and credits; ignores the course's own selection) |
| `src/coursefit_schedule/selection.py` | `apply_selection`, `remove_selection`, `selection_conflicts`, `SelectionConflict` |
| `src/coursefit_schedule/explain.py` | `explain_infeasibility` (single-relaxation counts) |
| `src/coursefit_schedule/errors.py` | `ScheduleError`, `InfeasibleSelection`, `InvalidSelection`, `SelectionNotFound` |
| `src/coursefit_schedule/testing/` | Hypothesis strategies and plan builders for U3 and U5 |
| `tests/` (10 files) | Unit tests per module, the 15 required examples, 11 property tests, 4 speed tests |
| `README.md` | How U4, U5, and U6 use U3 |

Size: about 1,320 lines of source (including the test helpers) and 1,120 lines of tests. U3 has 80 tests; the workspace has 247.

## Verification (Python 3.12.13, clean caches)

| Check | Result |
|---|---|
| `uv lock --check`, `uv sync --locked --all-packages` | OK. No new third-party packages. |
| `ruff check .`, `ruff format --check .` | Passed |
| `mypy packages/coursefit-contracts packages/coursefit-schedule` (strict) | No issues in 46 files |
| `pytest` (dev profile, whole workspace) | 247 passed (41 s) |
| `HYPOTHESIS_PROFILE=ci pytest` | 247 passed (116 s) |
| Property suite repeated 6 times with random seeds | 6 of 6 passed (after the `too_slow` fix below) |
| `pip-audit --skip-editable` | No known vulnerabilities |

## Speed (NFR-U3-P1 to P4, developer laptop)

| Target | Measured |
|---|---|
| 500 candidates, maximum-size plan, ≤ 1 s | 0.60 s (382 of 500 fit; it was 1.02 s before the optimization below) |
| Explanation over 500 candidates, ≤ 5 s | 0.78 s |
| One selection, ≤ 50 ms | passes |
| A 1 × 20 × 20 course, ≤ 50 ms | passes |

## Findings during generation (logged under Team Standing Rule 2)

| Finding | Change | Docs updated |
|---|---|---|
| Comparing instants would make an interval in the 02:00–03:00 daylight-saving gap zero-length | All intervals use one New York zone object, so comparison is on wall-clock time | BR-CAL-3 |
| A selected course looked infeasible against its own selection | `feasible_options` ignores the course's own selection (meetings and credits), so students can see sections to switch to (FD Q6) | BR-EX-6 |
| The explanation counted courses that already fit as "opened" (found by the explanation property test) | Only courses that are blocked now are counted. If none are blocked, one plain note is returned. | BR-IF-2, BR-IF-7 (new) |
| An `exclude_course` constraint had no place in `FitResult` | Added `FitResult.excluded_by`; `SelectionConflict` now carries the full `FitResult` | domain-entities.md |
| Hypothesis `too_slow` health check, flaky (PBT-08: investigate, don't suppress) | The plan generator built and threw away selections, and each one generated a whole course. It now builds plans from their parts. | — |
| Feasibility for 500 candidates measured 1.02 s against the 1 s target | Window rules are checked once per weekday-and-time pattern instead of once per date, and date matching steps by week. Same results, 0.60 s. | — |
| pytest `importlib` mode can't import a helper file from `tests/` | U3 test helpers ship in `coursefit_schedule.testing`, as U0's do | Code generation plan, Step 10 |
| `TimeWindowRule.time` shadowed the `time` type inside the class (caught by mypy) | `ClockTime` alias | — |

All of these are rows 10 and 12 in `aidlc-docs/construction/plans/inception-carry-back-plan.md`. **Rule 1 check:** none of them changes a requirement or story. The open FR-6.2 / US-4.3 question about the 50-combination cap is unchanged.

## Notes for other units
- **U4 (Sai Vamsi)**: build `blocked_time` once per request and call `feasible_options(limit=1)` per candidate. Use `total - 1` for "other feasible". Call `explain_infeasibility` only when nothing fits. `credit_fit` takes the combination's group.
- **U5 (Uday)**: `apply_selection` and `remove_selection` return a new `Plan` and change only `selections`; U5 owns `version` and `last_activity`. Call `selection_conflicts` after constraint or busy-time changes and report the result (FD Q4). **Detect roster changes to selected courses**, because U3 uses the stored snapshot (FD Q9).
- **U6 (Uday)**: map `InfeasibleSelection`, `InvalidSelection`, and `SelectionNotFound` to `infeasible_selection`, `invalid_input`, and `not_found`. `.reason` is safe to show.
