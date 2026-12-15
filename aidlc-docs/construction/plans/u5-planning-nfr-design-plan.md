# U5 Planning NFR Design Plan

**Owner** Uday Tyagi

**Unit** U5 Planning, services S1–S4 (`packages/coursefit-planning`), branch `u5-planning`

## Inputs and inherited decisions

- Approved [NFR requirements](../u5-planning/nfr-requirements/nfr-requirements.md):
  - 2 s for U5's own work (P1)
  - a 3 s save reserve before the caller's 60 s deadline (P2)
  - no transaction held across model calls (P3)
  - fail closed and single-winner concurrency (R1, R2)
  - no new logs or metrics (S2)
  - all six properties required (T2)
  - Postgres for the scenario, conflict and concurrency tests (T1)
  - no new dependencies
- **U4 facts that shape the design:**
  - `TurnBudget(deadline=..., clock=...)` already takes an injectable clock.
  - The real gateway fails fast with `ModelUnavailable` when no time is left.
  - `FakeModelGateway` ignores the budget and records only `(task, prompt)`.
  - `eligible_courses` is one pass over the snapshot: a set intersection, then a rule match per candidate.
- **Existing test patterns:**
  - C5 and U7 each keep their own Postgres fixture module (`c5_db.py`, `u7_db.py`), re-exported by `conftest.py`, because U1's fixtures live in U1's `tests/conftest.py` and can't be imported.
  - C5's speed test uses a cloned roster of about 4,000 courses, best of 3 runs, scaled by `COURSEFIT_PERF_FACTOR` on shared CI runners.

## Categories evaluated

- **Resilience:** fail closed, no retry on conflict, and save before the refresh were all settled in FD and NFR-R. The open item is how the reserve and concurrency are tested (Q4, Q5).
- **Scalability:** no question needed. U5 is stateless per request (NFR-U5-R3). Load is bounded by U1's reserved concurrency (10 MCP Lambdas, one connection each, U1-NFR-L2) and by U0's caps (10 selections, 10 notes).
- **Performance:** whether eligibility is computed once or twice per turn (Q1), and how the 2 s target is measured (Q3).
- **Security:** no question needed. There are no new data flows, logs or dependencies. Ownership and the error rules are carried over from FD and NFR-R. The test database uses the production roles (Q2).
- **Logical components:** no new infrastructure (no queue, cache or circuit breaker). The open choices are the test fixture module (Q2) and whether the reserve is a constant or a setting (Q6).

## Plan

- [x] 1. Review the approved NFR requirements, the U4 budget and gateway, and the existing test patterns.
- [x] 2. Ask the questions below, recording a letter and a reason for each (Team Standing Rule 3).
- [x] 3. Resolve any ambiguity.
- [x] 4. Write `u5-planning/nfr-design/nfr-design-patterns.md` and `logical-components.md`.
- [x] 5. Rule 1 impact check, update other docs if needed, and check extension compliance. Present the completion message.
- [x] 6. Record approval and update aidlc-state.md.

**Approval** (2026-12-15): Continue to Next Stage. The NFR design matches the Q1–Q6 answers, and correcting the fixture wording to U5's own u5_db.py keeps the docs accurate.

**Answers** (2026-12-15): Q1–Q6 all A. The user gave reasons in chat. Each reason matched exactly one option, so the letters were recorded from them. No ambiguity remained.

## Questions

Record a letter and a brief reason for each answer.

### Question 1: Eligibility twice per turn

In a `say` turn that ends with results, U5 runs `eligible_courses` to get the assumption keys (BR-ASM-1), and `Recommender.recommend` runs it again inside U4. How should that be handled?

A) Run it twice, and keep the code simple. It is one pass over the cached snapshot, and the 2 s speed test (Q3) shows whether it matters. Reuse would only be added later if that test fails. (Recommended)

B) Compute it once and pass it to U4. This needs a new `recommend` parameter, which is another U4 interface change for Sai to review.

[Answer]: A — One extra pass over the cached roster is cheap, and the 2-second speed test will tell us if it matters. Passing results into U4 would need another interface change for Sai, so we keep the code simple and optimize only if the test fails.

### Question 2: U5's Postgres test fixture

U1's database fixtures are in U1's own `tests/conftest.py`, which other packages can't import.

A) U5 keeps its own fixture module, `packages/coursefit-planning/tests/u5_db.py`, re-exported by `conftest.py`, the same pattern as C5's `c5_db.py` and U7's `u7_db.py`. It provides a disposable PostgreSQL 17 with U1's bootstrap, migrations and production roles. Without Docker, the database tests are skipped locally and fail in CI. (Recommended)

B) Move the fixtures into a shared helper module that U1, C5, U7 and U5 all import. This removes duplication, but it changes other owners' tests, needs their reviews, and one break affects every unit.

[Answer]: A — Following the same fixture pattern as C5 and U7 keeps U5 self-contained and needs no changes to other owners' tests. A shared helper would remove some duplication but risks breaking every unit at once this late in the project.

### Question 3: Measuring the 2 s target

How does the speed test for NFR-U5-P1 stay reliable on CI?

A) Follow C5's pattern:
   - A roster of about 4,000 courses, cloned from the fixtures, loaded into Postgres.
   - The cache is warmed first.
   - One `say` turn that ends with results is timed with `FakeModelGateway`, best of 3 runs.
   - The limit is 2 s × `COURSEFIT_PERF_FACTOR`.
   - A `select_course` with 10 picks and warnings is timed the same way. (Recommended)

B) Time each step separately (load, eligibility, feasibility, save) with smaller limits. This pinpoints a slow step but needs more tests and more numbers to keep current.

C) Record the times without failing the build.

[Answer]: A — C5's pattern already works reliably on our CI runners. Timing whole turns at realistic roster size, best of 3 with the perf factor, tests what students actually feel without maintaining many fragile per-step limits.

### Question 4: Testing the 3 s save reserve

`FakeModelGateway` doesn't record the budget it receives, so a test can't see the deadline U5 gave U4.

A) A small test-only wrapper in U5's tests, around `FakeModelGateway`, records each budget it receives. With a fixed clock passed through the services, the test asserts that the model deadline is exactly the caller's deadline minus 3 s. No U4 change is needed. (Recommended)

B) Ask Sai to add budget recording to `FakeModelGateway`, as one more U4 commit in the U5 PR. This helps U8 too, but adds to the U4 change set.

[Answer]: A — A small wrapper inside U5's tests proves the 3-second reserve without touching U4. Changing FakeModelGateway would add to Sai's review load for a feature only this test needs right now.

### Question 5: The concurrency test

How should the test force two `say` calls on one plan to overlap?

A) Two separate `Database` connections and plan repositories, as two Lambda instances would have.
   - Each request has a gated fake gateway that waits on an `asyncio.Event` until both have loaded version N.
   - The test releases them, then asserts that exactly one save succeeds and the other raises `VersionConflict`.
   - The stored plan must match the winner. (Recommended)

B) One connection shared by both requests. Simpler, but the connection serializes statements, so it doesn't model two instances.

[Answer]: A — Two separate connections reproduce what actually happens with two Lambda instances. A shared connection serializes statements, so the test would pass without proving that version conflicts are detected.

### Question 6: Constant or setting

Should the 3 s save reserve be a fixed constant or a setting?

A) A module constant, `SAVE_RESERVE = 3.0` in `coursefit_planning`. NFR-U5-P2 fixes it, and U8 controls time through the deadline it passes, so no setting is needed. Tests use the constant. (Recommended)

B) A constructor argument with a 3 s default, so U8 or tests can change it. More flexible, but one more value that can drift from the NFR.

[Answer]: A — The NFR fixes the reserve at 3 seconds, and U8 already controls time through the deadline it passes. A setting would just be one more value that can drift from the documented requirement.
