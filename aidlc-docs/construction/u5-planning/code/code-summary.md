# U5 Planning: Code Summary

**Unit:** U5 Planning, services S1–S4. **Owner:** Uday Tyagi. **Branch:** `u5-planning`, draft PR #18.
**Plan:** `aidlc-docs/construction/plans/u5-planning-code-generation-plan.md` (Steps 1–17).

## Files

| Path | What it holds |
|---|---|
| `packages/coursefit-planning/pyproject.toml` | Dependencies: workspace packages only (contracts, platform, cornell, schedule, recommend) plus Pydantic. No new third-party dependency (NFR Q6). |
| `src/coursefit_planning/errors.py` | `PlanningInputError` and three subclasses: `RequirementNotSupported`, `GoalBelowSelections`, `BusyBlocksOutsideTerm`. Messages come from fixed templates and are at most 300 characters. |
| `src/coursefit_planning/_shared.py` | Shared helpers: `load` and `save_if_changed`; the requirement checks; `within_term` and `count_outside_term`; `selection_warnings`; `merge_notes` and `add_notes`; `SAVE_RESERVE = 3.0` and `new_budget`. |
| `src/coursefit_planning/plan.py` | S1 `PlanService`. |
| `src/coursefit_planning/recommendation.py` | S3 `RecommendationService`: `get_recommendations`, `list_section_options`, `shortlist`, `assumption_keys`. |
| `src/coursefit_planning/conversation.py` | S2 `ConversationService.say` and `is_edit_only`. |
| `src/coursefit_planning/selection.py` | S4 `SelectionService`: `select_course`, `remove_course`. |
| `src/coursefit_planning/wiring.py`, `__init__.py` | `PlanningServices.build(plans, roster, catalog, gateway, *, clock)` and the public exports. |
| `README.md` | Wiring for U6 and U8, the deadline, errors, saving, and how to run the tests. |
| `tests/u5_db.py`, `tests/conftest.py` | A disposable PostgreSQL 17 with U1's bootstrap, migrations and roles (NFR Design Q2). Same pattern as C5 and U7. |
| `tests/u5_support.py` | Builders, the Postgres helpers, `FakeClock`, `RecordingGateway`, `GatedGateway`, `DB_SETTINGS`. |
| `tests/test_planning_*.py` | 14 test modules (see Verification). |

**Changes outside U5, each in its own commit for its owner's review:**

| Commit | Package | Change |
|---|---|---|
| `c4d8ee3` | U0 `coursefit-contracts` (Aryan) | I-U0-1: `QuestionTurn.interpretation_notes`, default `()`, at most 10. `Note` moved above `QuestionTurn`. The strategy and an example test are updated. |
| `7502c9a` | U4 `coursefit-recommend` (Sai) | I-U4-1: `async Recommender.assumption_keys(plan)` returns the overridable keys, with no model call. 4 tests, and the README is updated. |
| `d7fe624` | Workspace | Root `pyproject.toml` (dev group, sources, mypy path, pytest path), the CI mypy step, and `uv.lock` (adds only `coursefit-planning`; still lock revision 5, checked with uv 0.11.32). |

## Verification

Run on 2026-12-15 with Python 3.12, uv 0.11.32 (the CI pin) and Docker Postgres 17.

| Check | Result |
|---|---|
| `uv lock --check`, `uv sync --locked --all-packages` | OK |
| `ruff check .`, `ruff format --check .` | Passed (191 files) |
| Strict mypy over the CI list plus `packages/coursefit-planning` | No issues in 187 source files |
| `pip-audit --skip-editable` | No known vulnerabilities |
| `coursefit-admin catalog check rules/2026-27.yaml` | `ok` |
| Whole-workspace `pytest` (`HYPOTHESIS_PROFILE=ci`, `CI=1`, Postgres) | **851 passed**, 0 failed (3 min 34 s) |
| U5 alone | 85 tests, all pass (in that run) |

**U5 tests by module:**
- `shared` (21): errors, the requirement check, saving, the term window, warnings and notes.
- `plan` (13): S1, including another client's plan.
- `recommendation` (6): S3.
- `conversation` (11): S2 outcomes, edit-only, assumption keys, and model failure at each step.
- `selection` (9): S4, including target met, outage, U3 errors, removal and clash.
- `wiring` (1).
- `db` (1): smoke test.
- `scenarios` (10): S1–S10 on Postgres.
- `concurrency` (2), `deadline` (2) and `no_logging` (2).
- `properties` (6): P-U5-1 to 6.
- `performance` (1).

**Properties under the `ci` profile:**
- P-U5-1 and P-U5-3: 50 examples each.
- P-U5-2: 21, which exhausts every feasible fixture pick.
- P-U5-4, P-U5-5 and P-U5-6: 300 each.

**Speed (NFR-U5-P1, 2 s limit):** best of 3 on 4,000 courses with a warm cache.
- A results `say`: about **0.01 s**.
- A tenth `select_course` with warnings and the refresh: about **0.03 s**.

## Decisions made during Code Generation (design docs updated first, Rule 2)

1. **I-U4-1 shape (CG Q1 A):** `Recommender.assumption_keys(plan)`. It returns only the overridable keys (today `unique_credit`), because a student can't override the others. Updated: BR-ASM-1, domain-entities §5, component-methods C10.
2. **S3 `assumption_keys(plan)`:** a pass-through for S2, which holds `RecommendationService` rather than the `Recommender`. It turns `UnsupportedRequirement` into `RequirementNotSupported`. Updated: domain-entities §1, component-methods S3, logic model step 4.
3. **`TurnOutcome` dropped:** S2 decides with U4's `Ask | Stop`. Updated: domain-entities §3.
4. **Per-course goal message names the course by ID** (`Course 900001-1 is selected at ...`), because S1 has no roster dependency. Updated: domain-entities §4.
5. **`add_notes` returns a validated copy** (`model_validate`), because `model_copy` would skip U0's limits.
6. **Overrides, found while writing S8:** an override with `holds=False` excludes the course. `holds=True` keeps the assumption on the result (C4 `match_rule`). S8 tests the `holds=False` path. No design change was needed.
7. **U0 busy-set strategy:** `cs.busy_sets()` can draw a dated block whose UTC offset makes it Jan 24 in New York, and BR-BUSY-3 correctly rejects it. U5's properties filter those out of the "valid" sets and generate out-of-term blocks on purpose for P-U5-3 and P-U5-4. This is a note for Aryan, not a U0 bug.

## Notes for U6 (Uday: tools and handler; Aditya: infrastructure)

- Build `PlanningServices` once per Lambda instance.
- Pass `deadline = time.monotonic() + 55` (55 s since U6 NFR Requirements Q2, 2026-12-15, so the reply beats a 60 s host cut-off; NFR-1.1 still holds), taken at tool-call start, to `say`, `get_recommendations`, `select_course` and `remove_course`.
- Register `PlanningInputError` → `invalid_input`.
- `list_requirements` calls `catalog.list_supported` directly.
- `list_section_options` returns U3's `FeasibleSet` (at most 50 plus the total). U6 maps it, depending on carry-back item #8.
- **Aditya:** the MCP Lambda's timeout must be above 60 s.

## Notes for U8

- Use `PlanningServices.build` with a gateway that has fallback disabled, and pass a deadline per turn.
- `RecordingGateway` in U5's tests shows how to watch budgets without changing U4.

## Open items

- PR #18 needs reviews from Aryan (`c4d8ee3`) and Sai (`7502c9a`).
- U6 wiring and the end-to-end MCP tests are U6's work.
- The live model's latency against the 60 s target is measured by U8.
