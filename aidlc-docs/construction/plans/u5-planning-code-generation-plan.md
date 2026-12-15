# U5 Planning: Code Generation Plan

**This plan is the single source of truth for U5 Code Generation.** Steps run in order, and each is checked off as soon as it's done.

- **Rule 2:** any design decision made while coding updates the U5 design documents first, before the next step, and is logged in `audit.md`. If an interface changes, `component-methods.md` is updated too.
- **Rule 1:** each such change is checked against `requirements.md` and `stories.md`, and any impact is raised with the user before continuing.

**Approval** (2026-12-15): Approved. "It covers every design document, keeps application code in packages/coursefit-planning/, and isolates the U0 and U4 changes as separate commits for review." Q1 A, Q2 A.

**Code approval** (2026-12-15): Continue to Next Stage. "Code generation matches the approved plan and design, CI is green on PR #18, and the design changes made while coding were documented first per Rule 2."

## Unit context

- **Unit:** U5 Planning, services S1–S4.
  - Package `packages/coursefit-planning`, distribution `coursefit-planning`, import name `coursefit_planning`.
- **Owner:** Uday Tyagi. Branch `u5-planning`; one PR to master (domain-entities.md §5).
  - Aryan Patel reviews the I-U0-1 commit, and Sai Vamsi Allada the I-U4-1 commit.
- **Project type:** greenfield uv workspace. Code goes in `packages/coursefit-planning/`. Two small commits touch other owners' packages (Steps 2 and 3). Nothing goes in `aidlc-docs/` except the code summary.
- **Depends on:**
  - U0 `coursefit-contracts`: inputs, outputs, `Plan` and the strategies.
  - U1 `coursefit-platform`: `PlanRepository`, `PostgresPlanRepository`, `InMemoryPlanRepository`, `NotFound`, `VersionConflict`, `Database` and migrations.
  - U2 `coursefit-cornell`: `RuleCatalog`/`FileRuleCatalog`, `RosterRepository`, `PostgresRosterRepository`, `InMemoryRosterRepository`.
  - U3 `coursefit-schedule`: `apply_selection`, `remove_selection`, `selection_conflicts`, `remaining_credits`, `SP27_CALENDAR`.
  - U4 `coursefit-recommend`: `InterviewEngine`, `Recommender`, `TurnBudget`, `FakeModelGateway`, `ModelUnavailable`, `UnsupportedRequirement`.
- **Consumers:**
  - U6 tools call S1–S4 through `PlanningServices.build` and register `PlanningInputError`.
  - U8 calls `PlanningServices.build` with a gateway that has fallback disabled.
- **Stories:**
  - Primary: US-1.1, US-1.3, US-2.1, US-2.3, US-3.3, US-5.1.
  - Supporting: US-2.4, 2.5, 3.1, 3.2, 4.1, 4.3, 4.5, 4.6, 5.2, 5.3, 5.4, 6.2, 6.4.
- **Database entities:** none new. Uses U1's `plans` table and C5's roster tables, so no migration is needed.
- **Design inputs**, all approved 2026-12-15, under `u5-planning/`:
  - `functional-design/`
  - `nfr-requirements/`
  - `nfr-design/`

## Layers that do not apply

- **Frontend, migrations and IaC:** not applicable. The "API layer" is U6's.
- **Deployment:** U5 is a library bundled into U6's Lambda, so it has no deployment artifact of its own.

## Files

```text
pyproject.toml                                   # dev group, uv source, mypy_path, pytest pythonpath (Step 1)
.github/workflows/ci.yml                         # mypy step adds packages/coursefit-planning (Step 1)
packages/coursefit-contracts/.../tools/outputs.py, testing/strategies.py, tests/   # I-U0-1 (Step 2, own commit)
packages/coursefit-recommend/.../recommender.py, tests/                            # I-U4-1 (Step 3, own commit)
packages/coursefit-planning/
  pyproject.toml, README.md
  src/coursefit_planning/
    __init__.py, py.typed                        # exports, SAVE_RESERVE
    errors.py                                    # PlanningInputError + 3 subclasses (FD §4)
    _shared.py                                   # load, save_if_changed, within_term, add_notes, selection_warnings, check_stored_requirement (FD §6)
    plan.py                                      # S1 PlanService
    recommendation.py                            # S3 RecommendationService
    conversation.py                              # S2 ConversationService
    selection.py                                 # S4 SelectionService
    wiring.py                                    # PlanningServices.build
  tests/
    u5_db.py, conftest.py                        # disposable Postgres 17 (NFR Design Q2)
    u5_support.py                                # builders, scripted responses, RecordingGateway, GatedGateway, scaled_courses, DB_SETTINGS
    test_planning_shared.py, test_planning_plan.py, test_planning_recommendation.py,
    test_planning_conversation.py, test_planning_selection.py,
    test_planning_scenarios.py, test_planning_concurrency.py, test_planning_deadline.py,
    test_planning_properties.py, test_planning_performance.py, test_planning_no_logging.py
```

## Steps

- [x] **Step 1. Skeleton.**
  - Create `packages/coursefit-planning`:
    - `pyproject.toml` with the workspace dependencies contracts, platform, cornell, schedule and recommend, plus Pydantic, and no third-party additions (NFR Q6)
    - `py.typed`
    - an empty `__init__`
  - Add the package to the root dev group, the uv sources, `mypy_path` and pytest `pythonpath`, and to the CI mypy step. Run `uv lock`.
  - Check: `uv run python -c "import coursefit_planning"`.
- [x] **Step 2. I-U0-1: `QuestionTurn.interpretation_notes`.** Own commit, Aryan reviews.
  - Move `Note` above `QuestionTurn`, then add `interpretation_notes: tuple[Note, ...] = Field(default=(), max_length=10)`.
  - Update the `QuestionTurn` strategy to generate notes.
  - Tests:
    - the old JSON without the field still validates
    - 11 notes are rejected
    - the existing round-trip property covers the new field (PBT-02)
- [x] **Step 3. I-U4-1: assumption keys without a model call.** Own commit, Sai reviews. Then push and open the **draft PR** (Q2 A). Shape (Q1 A): `async Recommender.assumption_keys(plan) -> tuple[str, ...]`.
  - Add the method or export, and update the U4 README's U5 integration section.
  - Tests:
    - the keys match those `recommend` attaches
    - no gateway call is made
    - no requirement gives `()`
    - an unsupported requirement raises `UnsupportedRequirement`
- [x] **Step 4. Errors and shared helpers** (FD §4, §6; BR-TX, BR-BUSY-3, BR-NOTE, BR-WARN).
  - `errors.py`, `SAVE_RESERVE = 3.0`, and `_shared.py`.
  - Tests:
    - message templates stay at or under 300 characters and contain no student text
    - `within_term` edge cases
    - `add_notes` order and caps
    - warnings for a clash, a changed roster and a removed course
    - `save_if_changed` skips identical plans
- [x] **Step 5. S1 `PlanService`** (US-1.1, US-1.3, US-2.1, US-2.3, US-6.2, US-6.4; BR-GOAL, BR-BUSY).
  - Tests run in memory, covering:
    - start
    - the goal guard (Q9)
    - unsupported requirement IDs
    - busy blocks replaced or rejected, with the wrong-year case (Q8)
    - list, get and end
    - another client's plan gives `NotFound` on every method
- [x] **Step 6. S3 `RecommendationService`** (US-3.3, US-4.1, US-4.3, US-4.6; BR-REC, BR-REQ).
  - `get_recommendations` (read only), `list_section_options` (passes through `FeasibleSet`), and `shortlist`.
  - Tests:
    - the US-3.3 note when nothing has been answered
    - an unknown course gives `NotFound`
    - an unsupported saved requirement gives `RequirementNotSupported` and nothing is saved
- [x] **Step 7. S2 `ConversationService.say`** (US-2.4, 2.5, 3.1, 3.2, 3.3, 4.5; BR-TURN, BR-ASM).
  - The pipeline uses one budget, with the outcome order "results asked for, then clarification, then edit-only, then decide".
  - Question turns carry notes (Q3), and the save happens after the result is built.
  - Tests:
    - each outcome branch
    - an edit-only message gives refreshed results (Q2)
    - the assumption keys passed to `interpret` (Q1)
    - a `ModelUnavailable` at each model step saves nothing
- [x] **Step 8. S4 `SelectionService`** (US-5.1 to 5.4; BR-SEL, BR-WARN).
  - Save, then refresh, with the post-save catch, the target-met ack (Q5) and the outage ack (Q4).
  - Tests:
    - an identical repeat selection keeps the version
    - remove
    - U3 errors pass through with nothing saved
    - warnings stay on and picks are never dropped (Q7)
- [x] **Step 9. Wiring and exports.**
  - `PlanningServices.build(plans, roster, catalog, gateway, *, clock=time.monotonic)`, and the package's `__all__`.
  - Test: the build wires one gateway into both U4 objects.
- [x] **Step 10. Postgres fixture and support** (NFR Design §6.1).
  - `u5_db.py` (C5 and U7 pattern, `coursefit_app` role) and `u5_support.py`.
  - Test: one smoke test that saves and loads a plan through Postgres.
- [x] **Step 11. Scenarios S1–S10** (U5 "Done when"), with Postgres, `FakeModelGateway`, the fixture roster and the real rule file. Each scenario asserts:
  - the turn kinds
  - the stored plan
  - the version changes
  - the gateway call sequence
  - FD §7's extra examples are included.
- [x] **Step 12. Concurrency, deadline and no-logging tests.**
  - Concurrency (§6.4): two connections and `GatedGateway`, for `say` against `say` and for `select_course` against `say`.
  - Deadline (§6.3): `RecordingGateway`, the exact 27 s, and fail-fast with nothing saved.
  - No-logging (§5): the S1–S10 runs leave no `coursefit_planning` log records.
- [x] **Step 13. Properties P-U5-1 to 6** (§6.6).
  - Pure properties use the shared profiles. Postgres properties use `DB_SETTINGS`.
- [x] **Step 14. Speed test** (§6.5): 4,000 courses, best of 3, `2.0 × COURSEFIT_PERF_FACTOR`, for a results `say` and a 10-pick `select_course`.
- [x] **Step 15. README.**
  - `packages/coursefit-planning/README.md` covers:
    - the U6 wiring: build once per instance, deadline = `monotonic() + 60`, register `PlanningInputError`
    - U8 usage
    - how to run the tests
- [x] **Step 16. Full verification.** Results (2026-12-15): lock and sync OK with uv 0.11.32; ruff and format pass (191 files); strict mypy has no issues (187 files); pip-audit finds no known vulnerabilities; catalog check `ok`; whole-workspace pytest under the `ci` profile with Postgres: **851 passed**. Speed: results `say` about 0.01 s, tenth `select_course` about 0.03 s (limit 2 s). Details in `u5-planning/code/code-summary.md`.
  - `uv lock --check`, `uv sync --locked --all-packages`, ruff, ruff format, strict mypy (CI list plus U5), the whole-workspace `pytest` (`ci` profile, `CI=1`, Postgres) and pip-audit.
  - Record the results and the measured speed in this plan.
- [x] **Step 17. Code summary and checks.**
  - Write `aidlc-docs/construction/u5-planning/code/code-summary.md`: files, verification, decisions, notes for U6 and U8, and open items.
  - Run the Rule 1 check and propose which story criteria to tick.
  - Check extension compliance and update `aidlc-state.md`.
  - Then push and mark the draft PR ready for review (Q2 A).

## Story traceability

| Story | Steps |
|---|---|
| US-1.1 Start a plan | 5, 11 |
| US-1.3 Choose a requirement, or none | 5, 6, 11 (S4) |
| US-2.1 Send busy times | 5, 11 |
| US-2.3 Replace busy times safely | 5, 13 (P-U5-3) |
| US-3.3 Ask for results any time | 6, 7, 11 |
| US-5.1 Select a course and update my plan | 8, 11, 12 |
| Supporting (2.4, 2.5, 3.1, 3.2, 4.1, 4.3, 4.5, 4.6, 5.2–5.4, 6.2, 6.4) | 6, 7, 8, 11, 13 |

## Extension compliance to check at Step 17

- **Security Baseline:** SECURITY-03 and 14 (no logging test), 05, 08 (ownership tests), 09 and 15, 10 (lock and pip-audit), 11.
- **PBT:** PBT-02 (Step 2), PBT-03, 07, 08 and 09 (Step 13).

---

# Questions

Answer each with a letter **and a reason**.

## Question 1

What shape should I-U4-1 take, so U5 can get a plan's assumption keys without a model call?

A) Add a public method, `Recommender.assumption_keys(plan) -> tuple[str, ...]`. It uses the roster and catalog the `Recommender` already holds, returns distinct keys in first-seen order (at most 50), and keeps `eligible_courses` and `EligibleCourse` private to U4. (Recommended)

B) Export `eligible_courses` and `EligibleCourse` from `coursefit_recommend`. U5 then passes in the roster and catalog itself. This is a larger public surface that Sai has to keep stable.

[Answer]: A — One small method keeps U4's internals private and gives Sai a tiny, stable surface to review. Exporting eligible_courses would make U5 depend on U4's internal types and widen what Sai must keep stable.

## Question 2

When should the U5 PR open?

A) Open a **draft PR after Step 3**, so Aryan and Sai can review their commits while U5 is built. Push at the Step 10 and Step 16 checkpoints. Mark it ready for review after Step 17. (Recommended)

B) Open one PR after Step 17. This is simpler, but Aryan and Sai see their commits last.

[Answer]: A — A draft PR after Step 3 lets Aryan and Sai review their commits in parallel while U5 is built, so review doesn't become the bottleneck at the end. We're on a tight deadline.
