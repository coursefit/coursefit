# U0 Contracts: Code Generation Plan

**This plan is the single source of truth for U0 Code Generation.** Steps run in order. Each is checked off as soon as it is done.

## Unit context
- **Unit**: U0 Contracts, `packages/coursefit-contracts`, import name `coursefit_contracts`
- **Owner**: Aryan Patel. Reviewed by all four other owners (unit-of-work.md, U0 reviewers).
- **Project type**: Greenfield, a multi-unit modular monolith in a uv workspace. Code goes under `packages/` and `apps/` at the workspace root, never in `aidlc-docs/`.
- **Workspace root**: the repository root, `coursefit/`
- **Dependencies on other units**: none. U0 is the base layer.
- **Consumers**: U1–U8 all import U0. U3 and U5 also use `coursefit_contracts.testing`.
- **Stories**: U0 has no primary stories. It contributes the models for US-1.1 (start a plan), US-2.1 (busy times with no event-detail fields), and US-2.3 (replace busy times safely). All other stories use its models indirectly (unit-of-work-story-map.md).
- **Database entities**: none. The `Plan` aggregate is defined here, but U1 owns its storage.
- **Design inputs**: `aidlc-docs/construction/u0-contracts/functional-design/` and `.../nfr-requirements/` (both approved 2026-12-12)

## Layers that do not apply
- API layer, repository layer, frontend, database migrations, and deployment artifacts are N/A. U0 is a library with no I/O. The tool models are defined here, but U6 owns the MCP layer.

## Files to create

```text
coursefit/
  pyproject.toml                         # workspace root: members, dev group, ruff, mypy, pytest config
  .python-version                        # 3.12
  conftest.py                            # Hypothesis dev and ci profiles (PBT-08)
  uv.lock                                # generated and committed
  .github/workflows/ci.yml               # lint, format, mypy, pytest, pip-audit
  packages/coursefit-contracts/
    pyproject.toml
    README.md
    src/coursefit_contracts/
      __init__.py                        # public re-exports
      py.typed
      _base.py                           # ContractModel: frozen, extra="forbid", strict
      ids.py                             # ClientId, PlanId, CourseId, ClassNumber, CombinationId, RequirementId, ConstraintId
      values.py                          # Credits, Weekday, Component, Term, CatalogYear, CourseKey, TermWindow, SP27_WINDOW, text helpers
      course.py                          # Meeting, Section, SectionGroup, Course, SectionCombination, combination_id, parse_combination_id
      busy.py                            # WeeklyBlock, DatedBlock, BusySet, to_new_york
      planning.py                        # Goal, Constraint union, Preferences, Assumption, Selection, InterviewState, Plan
      errors.py                          # ErrorCode, ToolError
      tools/__init__.py
      tools/inputs.py                    # 12 tool input models
      tools/outputs.py                   # summaries, TurnResult union, Recommendation, SelectionResult, plan_summary
      fixtures.py                        # fake SP27 courses and sample plans (no I/O)
      testing/__init__.py
      testing/strategies.py              # Hypothesis strategies for every public model (PBT-07)
    tests/
      test_ids_values.py
      test_course.py
      test_busy.py
      test_planning.py
      test_tools.py
      test_fixtures.py
      test_roundtrip_properties.py       # PBT-02 and PBT-03
      test_performance.py                # NFR-U0-P1
aidlc-docs/construction/u0-contracts/code/code-summary.md
```

## Steps

- [x] **Step 1: Roster check (Functional Design Q13).** Compared the course models with 361 real SP27 classes (INFO, CS, PE, BIOG, STSCI; 6 requests at 1 per second; raw files kept outside the repository). Changes made to `domain-entities.md`, `business-rules.md`, and `business-logic-model.md`:
  - **`CourseId`**: `crseId`-`crseOfferNbr` is unique per listing, but cross-listed listings have **different** IDs, so FD Q1's "cross-listings share one ID" was wrong. A `CourseId` now identifies one listing. Cross-listings are linked through `cross_listings` (from the roster's `simpleCombinations`). **Needs user confirmation.**
  - **Credits**: 0.25-credit courses exist, so credits are multiples of 0.25 instead of half steps. `per_course_credit_limit` minimum is 0.25.
  - **Async**: `AD` (asynchronous) sections still list meetings. Async sections may have meetings, which U3 ignores.
  - **Meeting dates**: always present, and usually ending on the last class day. They are now required.
  - **Partial term**: `SectionGroup.session_code` added (`1`, `7W1`, `7W2`, `PR1`).
  - **Limits**: up to 50 enroll groups per course were found, so the group limit is now 100.
  - **`SP27_WINDOW`**: 2027-01-25 to 2027-05-22.
  - **U2 notes**: prerequisites come from `catalogPrereq` and `catalogCoreq`; restrictions from `catalogEnrollmentPriority` and `catalogForbiddenOverlaps`; TBA is an empty pattern with empty times.
  - **Confirmed as designed**: the hierarchy (Q4), components, class numbers, the catalog number format, and meeting dates within section dates.
- [x] **Step 2: Workspace setup.** Create the root `pyproject.toml`:
  - `[tool.uv.workspace] members = ["packages/*", "apps/*"]`
  - `requires-python = ">=3.12,<3.13"`
  - a dev dependency group with pytest, hypothesis, ruff, mypy, and pip-audit
  - ruff rule sets `E F I B UP S`, with `S101` allowed in tests
  - mypy strict with the `pydantic.mypy` plugin
  - pytest `testpaths`

  Also create `.python-version` (3.12), the root `conftest.py` with the Hypothesis `dev` and `ci` profiles (NFR-U0-T4), and `.gitignore` additions for `.venv/`, `__pycache__/`, `.mypy_cache/`, `.pytest_cache/`, `.ruff_cache/`, and `.hypothesis/`.
- [x] **Step 3: Package skeleton.** Create `packages/coursefit-contracts/pyproject.toml` with the `uv_build` backend, `pydantic>=2.9,<3` as the only runtime dependency, and a `testing = ["hypothesis>=6.100"]` extra. Add the `src/coursefit_contracts/` layout and `py.typed`.
- [x] **Step 4: Base and value types.** Write `_base.py`, `ids.py`, and `values.py`, implementing BR-GEN-1 to BR-GEN-4, BR-ID-1 to BR-ID-6, BR-CR-1, BR-CO-9 (weekday ordering), and BR-TX-1 (`clean_text_items`).
- [x] **Step 5: Course models.** Write `course.py`, implementing BR-CO-1 to BR-CO-11, BR-CR-3, and BR-ID-4, plus `combination_id` and `parse_combination_id`.
- [x] **Step 6: Busy-time models.** Write `busy.py`, implementing BR-BT-1 to BR-BT-6, plus `to_new_york`.
- [x] **Step 7: Planning models.** Write `planning.py`, implementing BR-CR-2, BR-CR-5, and BR-PL-1 to BR-PL-6, with the `Constraint` discriminated union on `kind` (FD Q7).
- [x] **Step 8: Errors and tool I/O.** Write `errors.py`, `tools/inputs.py` (12 input models; BR-IN-1 to BR-IN-4), and `tools/outputs.py`, covering BR-CR-4, BR-OUT-1 to BR-OUT-4, the `TurnResult` union, and `plan_summary`.
- [x] **Step 9: Public API.** Re-export every public model and helper from `coursefit_contracts/__init__.py` with an explicit `__all__`.
- [x] **Step 10: Fixtures.** Write `fixtures.py` with the 11 fake courses and 3 sample plans from business-logic-model.md, section 3, plus `COURSES` and `COURSES_BY_ID`.
- [x] **Step 11: Hypothesis strategies (PBT-07).** Write `testing/strategies.py` with strategies for every public model. They generate valid values only, and every business rule holds.
- [x] **Step 12: Example tests.** Add rejection and acceptance tests for each module, covering:
  - an unknown field
  - a busy block with `title`
  - a message that is too long
  - too many blocks
  - start ≥ end
  - a mismatched combination ID
  - a TBA meeting that has times
  - a non-quarter-step credit value
  - a missing required component
  - duplicate selections
  - the `update_goal` cases where a field is left out and where it is sent as null
  - naive and offset datetimes

  Also add a fixture import test.
- [x] **Step 13: Property tests (PBT-02, PBT-03).** Add a JSON round-trip test for every public model (via the strategies), the `combination_id` round-trip and order-independence, idempotence of weekday ordering and text cleanup, the `to_new_york` instant preservation, and the credit JSON number form.
- [x] **Step 14: Performance test (NFR-U0-P1).** Validate and serialize a plan at the maximum allowed size in under 50 ms.
- [x] **Step 15: CI workflow.** Write `.github/workflows/ci.yml` to run on pull requests and pushes to master. It uses pinned `actions/checkout` and `astral-sh/setup-uv` release tags and a pinned uv version, then runs:
  - `uv sync --locked --all-packages`
  - `ruff check` and `ruff format --check`
  - `mypy packages/coursefit-contracts`
  - `pytest` with `HYPOTHESIS_PROFILE=ci`
  - `pip-audit`
- [x] **Step 16: Lock and verify locally.** Run `uv lock`, then run ruff, the format check, mypy, pytest (both profiles), and pip-audit in this environment. Fix anything that fails. Commit `uv.lock`.
- [ ] **Step 17: Documentation.** Write `packages/coursefit-contracts/README.md` (what's in the package, how other units import the models, fixtures, and strategies, and the change rule). Write `aidlc-docs/construction/u0-contracts/code/code-summary.md` (files, rule coverage, and test results).
- [ ] **Step 18: Update PR #4.** Push, update the PR description with the stage status and test results, and present the Code Generation completion message. The PR stays a draft until the user approves the code.

## Story and rule traceability
| Item | Steps |
|---|---|
| US-1.1 (start a plan: `StartPlanInput`, `Goal`, `Plan`, `PlanSummary`) | 7, 8 |
| US-2.1 (busy times with no event-detail fields) | 6, 12 |
| US-2.3 (replace busy times: `SetBusyBlocksInput`, `BusyBlocksSummary`) | 6, 8 |
| SECURITY-05 | 4–8, 12 |
| SECURITY-10 | 2, 3, 15, 16 |
| PBT-02, PBT-03 | 13 |
| PBT-07 | 11 |
| PBT-08 | 2, 15 |
| PBT-09 | 2, 3 |

## Estimated scope
18 steps, about 14 source files and 8 test files. Model code should come to roughly 1,000–1,300 lines, plus tests.
