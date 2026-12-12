# U0 Contracts: Code Summary

Generated 2026-12-12 from `aidlc-docs/construction/plans/u0-contracts-code-generation-plan.md`. Branch `u0-contracts`, PR #4.

## Files created

| Path | Purpose |
|---|---|
| `pyproject.toml` | uv workspace root (`packages/*`, `apps/*`), Python `>=3.12,<3.13`, dev group, ruff/mypy/pytest config |
| `.python-version` | 3.12 |
| `conftest.py` | Hypothesis `dev` (100 examples) and `ci` (300 examples, `print_blob`) profiles |
| `uv.lock` | Locked dependencies (45 packages) |
| `.github/workflows/ci.yml` | Lint, format, mypy, pytest (`HYPOTHESIS_PROFILE=ci`), pip-audit |
| `apps/.gitkeep`, `tests/integration/.gitkeep` | Placeholders for later units |
| `packages/coursefit-contracts/pyproject.toml` | Runtime dependency `pydantic>=2.9,<3`, plus a `testing` extra (`hypothesis`) |
| `packages/coursefit-contracts/README.md` | How other units use U0 |
| `src/coursefit_contracts/_base.py` | `ContractModel` (frozen, `extra="forbid"`) and text types with length limits |
| `src/coursefit_contracts/ids.py` | `ClientId`, `PlanId`, `ConstraintId`, `CourseId`, `ClassNumber`, `CombinationId`, `RequirementId`; `combination_id`, `parse_combination_id` |
| `src/coursefit_contracts/values.py` | `Credits`, `Weekday`, `Days`, `Component`, `Term`, `CatalogYear`, `CourseKey`, `TermWindow`, `SP27_WINDOW`, `NEW_YORK`, `clean_text_items` |
| `src/coursefit_contracts/course.py` | `Meeting`, `Section`, `SectionGroup`, `SectionCombination`, `Course` (with `check_combination`) |
| `src/coursefit_contracts/busy.py` | `WeeklyBlock`, `DatedBlock`, `BusySet`, `to_new_york` |
| `src/coursefit_contracts/planning.py` | `Goal`, the four `Constraint` kinds and `CONSTRAINT_ADAPTER`, `Preferences`, `PreferenceItem`, `Assumption`, `AssumptionOverride`, `Selection`, `InterviewState`, `Plan` |
| `src/coursefit_contracts/errors.py` | `ErrorCode` (7 codes), `ToolError` |
| `src/coursefit_contracts/tools/inputs.py` | The 12 tool input models and `TOOL_INPUTS` |
| `src/coursefit_contracts/tools/outputs.py` | Summaries, `Recommendation`, the four `TurnResult` kinds and `TURN_RESULT_ADAPTER`, `SelectionResult`, `EndPlanResult`; `plan_summary`, `busy_blocks_summary`, `plan_detail` |
| `src/coursefit_contracts/fixtures.py` | 13 fake SP27 courses and 3 sample plans (no I/O) |
| `src/coursefit_contracts/testing/strategies.py` | Hypothesis strategies for every public model (PBT-07) |
| `tests/` (8 files) | Example tests, property tests, fixture tests, and a performance test |

Size: about 2,450 lines of source and 920 lines of tests. There are 167 tests.

## Verification (run in this environment, Python 3.12.13)

| Check | Result |
|---|---|
| `uv sync --locked --all-packages` | OK |
| `ruff check .` | Passed |
| `ruff format --check .` | Passed |
| `mypy packages/coursefit-contracts` (strict, Pydantic plugin; source and tests, clean cache) | No issues in 22 files |
| `pytest` (dev profile) | 167 passed |
| `HYPOTHESIS_PROFILE=ci pytest` | 167 passed |
| `pip-audit --skip-editable` | No known vulnerabilities |
| Runtime dependencies (`uv tree --no-dev`) | Pydantic only. Hypothesis comes only with the `testing` extra. |

## Findings during generation
- **A PBT-02 round-trip test found a contract bug.** Serializing `UpdateGoalInput` wrote fields the caller left out as `null`, which means "clear" when read back. The model now omits fields that weren't sent when serializing, and a regression test covers it.
- **pip-audit found PYSEC-2026-1845 in pytest 8.4.2** (a dev-only dependency). The pytest floor is now 9.0.3, and 9.2.0 is locked.
- **The first CI run failed on mypy**: two `type: ignore` comments were unused. A stale local mypy cache had hidden this. Both comments were removed, and every check was rerun from a clean cache.
- **mypy can't type `TypeAdapter` on annotated unions in tests.** U0 ships `CONSTRAINT_ADAPTER` and `TURN_RESULT_ADAPTER`, so other units don't need workarounds.

## Changes from the Functional Design
- There are 13 fixture courses instead of the planned 11: a `QUARTER_CREDIT` course was added, and the cross-listed pair counts as two listings, both reflecting the roster check.
- Added `Course.check_combination` and `SectionCombination.build`. These are pure helpers for BR-CO-10.
- Added `BusySet.active_range` and `plan_detail`, which are pure helpers for the summaries.

## Rule coverage
| Rule | Where | Tests |
|---|---|---|
| SECURITY-05 (types, limits, formats, control characters) | `_base.py`, `ids.py`, `values.py`, every model | `test_ids_values`, `test_course`, `test_busy`, `test_planning`, `test_tools` |
| NFR-2.1 / FR-3.3 (no event details) | `busy.py` | `test_busy_blocks_reject_event_details`, `test_set_busy_blocks_rejects_event_titles` |
| SECURITY-10 (lock, scan, pinned CI) | `uv.lock`, `ci.yml` | pip-audit run |
| PBT-02 (round-trips) | All models, `combination_id` | `test_roundtrip_properties` |
| PBT-03 (invariants) | `combination_id` order, `Days`, credit steps | `test_roundtrip_properties` |
| PBT-07 (generators) | `testing/strategies.py` | Used by every property test |
| PBT-08 (seeds, shrinking, CI) | `conftest.py`, `ci.yml` | `ci` profile run |
| PBT-09 (framework) | Hypothesis with pytest | — |
| NFR-4.4 example cases (empty calendar, lab conflict, back-to-back, one-minute overlap) | `fixtures.py` | `test_fixtures`. The scheduling checks themselves are U3's. |
| NFR-U0-P1 (under 50 ms) | — | `test_performance` |

## Notes for other units
Owners follow the revised split in `unit-of-work.md` (PR #5).
- **U2 C5 Roster Data (Aryan)**: map prerequisites from `catalogPrereq` and `catalogCoreq`, and restrictions from `catalogEnrollmentPriority` and `catalogForbiddenOverlaps`. TBA is an empty `pattern` with empty times. Set `is_async` when the instruction mode is `AD`. Unit floats such as `1.5` map exactly to `Decimal`. Cross-listings come from `simpleCombinations` and fill `Course.cross_listings`.
- **U2 C4 Catalog Rules (Saksham)**: rules join to roster listings through `CourseKey` (subject and catalog number). Cross-listed listings are separate `Course`s with different `CourseId`s, so match a rule against a listing or any of its `cross_listings`. Assumption keys must match `^[a-z][a-z0-9_]{0,63}$`.
- **U3 (Aryan)**: ignore meetings of async sections. Treat `time_tba` meetings as not schedulable. Meeting dates, not section dates, bound when a meeting happens.
- **U6 tools and handler (Uday)**: map `ValidationError` to a generic `invalid_input` error, and never forward Pydantic's message. `TOOL_INPUTS` maps each tool name to its input model.
- **U6 infrastructure (Aditya)**: bundle `tzdata` if the Lambda runtime has no IANA time zone database. Set the Function URL request body limit from the largest valid input (`SetBusyBlocksInput` with 100 weekly and 300 dated blocks).
- **U8 Benchmark (Uday)**: `coursefit_contracts.fixtures` provides the fake courses and sample plans for S1–S10 scenarios. Use `coursefit-contracts[testing]` for generators.
