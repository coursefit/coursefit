# U5 Planning NFR Design Patterns

Decisions Q1–Q6 are in `aidlc-docs/construction/plans/u5-planning-nfr-design-plan.md`. The requirements (NFR-U5-…) are in `../nfr-requirements/nfr-requirements.md`.

## 1. Deadline and save reserve (NFR-U5-P2)

- U6 computes `deadline = time.monotonic() + 55.0` when the tool call starts (55 s since U6 NFR Requirements Q2, 2026-12-15, so the reply beats a 60 s host cut-off; NFR-1.1 still holds). It passes the result to `say`, `get_recommendations`, `select_course` and `remove_course`.
- Each of these methods builds **one** budget per request: `TurnBudget(deadline=deadline - SAVE_RESERVE, clock=self._clock)`. `SAVE_RESERVE = 3.0` is a module constant in `coursefit_planning`, not a setting (Q6).
  - U8 controls time only through the deadline it passes.
  - The same budget goes to `interpret`, `decide_next`, `follow_up` and `recommend` in that request (BR-TURN-5).
- U4 enforces the budget:
  - It fails fast with `ModelUnavailable` when the remaining time is gone.
  - It clamps each attempt to the model deadline.
- U5 doesn't add its own timers or `asyncio.wait_for`.
- After the model work returns, U5 doesn't look at the clock again. It builds the result and saves.
  - The save is one statement with the 2 s request-path limit (U1-NFR-T2).
  - The reserve covers that limit plus building the reply.
- `clock` defaults to `time.monotonic`. Tests pass a fixed clock (Q4).

```text
request start            model deadline            caller deadline
     |---- U5 own work + U4 model work ----|-- 3 s: save + reply --|
     0 s                                  57 s                    60 s
```

Text alternative: the request starts at 0 s. U5's own work and U4's model work must end by the model deadline at 57 s. The last 3 s, up to the caller's deadline at 60 s, are kept for the save and the reply.

## 2. Load, compute, save (NFR-U5-P3, P4, R1)

- **No open transaction while the model works.** The plan is loaded with one `plans.get` statement, which autocommits. U4 work and U3 checks run in memory on the frozen plan. Then the plan is written with one `plans.save(plan, expected_version)` statement.
- **Fail closed through ordinary control flow.** Any exception before `save` propagates and nothing is written. There is no `try/except` that swallows an error before a save.
  - The single deliberate catch is in S4's refresh (BR-SEL-5). It runs *after* the save and turns `ModelUnavailable` and `UnsupportedRequirement` into the "saved, but couldn't refresh" ack.
- **Save only real changes.** U5 compares `new.model_dump()` with the loaded plan's `model_dump()` (BR-TX-4). If nothing changed, U5 doesn't call `save`.
- **Cancellation.** If the host cancels the request, the cancellation propagates:
  - Before `save`, nothing is written.
  - During `save`, the database either commits the single statement or doesn't. The version check keeps the plan consistent either way.
  - In S4, after the save, the selection stays saved, as for an outage.

## 3. Optimistic concurrency (NFR-U5-R2)

- `save` checks `version = expected_version` in its `WHERE` clause (U1). When two requests loaded the same version, exactly one update matches.
- The other request gets `VersionConflict`. U5 passes it through and never reloads or retries (BR-TX-5). U6 maps it to `invalid_input` with the "try again" message.
- U5 holds no per-plan state between calls (NFR-U5-R3), so two Lambda instances never disagree about anything except the stored version.

## 4. Performance (NFR-U5-P1)

- **Roster:** one `all_courses(plan.term)` per turn through C5's cache (≤ 50 ms warm), plus one `get_course` per pick for warnings (≤ 10 picks).
- **Eligibility runs twice in a results turn (Q1).** U5 runs it once for the assumption keys, and `Recommender.recommend` runs it again inside U4.
  - Each run is one pass over the cached snapshot: a set intersection, then a rule match per candidate.
  - U5 doesn't cache it or pass it into U4.
  - If the speed test (§6) fails, the first fix is to compute it once and pass it to U4. That would be an interface change agreed with Sai, and the docs are updated first (Rule 2).
- **No extra caches in U5.** All caching stays in C5, keyed by the snapshot ID.

## 5. Security (NFR-U5-S1 to S4)

- **Ownership:** every load goes through `plans.get(client_id, plan_id)`, and `None` raises `NotFound` (BR-TX-2).
- **No logging in U5:**
  - `coursefit_planning` doesn't create a logger or call `emit_metric`.
  - A test checks that no `coursefit_planning` logger emits a record in the S1–S10 scenarios.
  - Tool latency and errors come from U6's boundary, version conflicts from U1, and model attempts from U4.
- **Errors:** `PlanningInputError.public_message` is built from fixed templates plus IDs and numbers only (requirement IDs, credit totals, block counts). It never includes student text or busy-block times, and it is checked to be at most 300 characters.

## 6. Test design (NFR-U5-T1 to T4)

### 6.1 Fixtures (Q2)

- `packages/coursefit-planning/tests/u5_db.py` is re-exported by `conftest.py`, the same pattern as C5's `c5_db.py` and U7's `u7_db.py`.
- It provides a session-scoped disposable PostgreSQL 17 through testcontainers, and applies U1's bootstrap and migrations.
- It connects as `coursefit_app`, the production app role, so a missing privilege fails a test (U1-NFR-Q2).
- Each test gets clean `plans` and roster tables.
- Without Docker, database tests are skipped locally and fail in CI (where `CI` is set).
- `u5_support.py` holds the shared builders:
  - the fixture roster loaded into `InMemoryRosterRepository` or `PostgresRosterRepository`
  - the rule catalog from `rules/2026-27.yaml`
  - scripted `FakeModelGateway` responses for each scenario

### 6.2 Where each test runs (NFR-U5-T1)

| Test group | Plans | Roster | Model |
|---|---|---|---|
| S1–S10 scenarios, version conflict, concurrency, P-U5-1 to 3, speed | Postgres (`PostgresPlanRepository`) | Postgres (`PostgresRosterRepository`) | `FakeModelGateway` |
| Rule-level examples (BR-…), P-U5-4 to 6 | `InMemoryPlanRepository` | `InMemoryRosterRepository` | `FakeModelGateway` |

### 6.3 The save reserve test (Q4)

- `RecordingGateway` is a test-only wrapper in `u5_support.py`. It delegates to `FakeModelGateway` and appends each `budget` it receives to `.budgets`.
- The test builds the services with a fixed clock (`now = 1000.0`) and calls `say` with `deadline = 1030.0`. That is short enough that the caller's deadline, not U4's 45 s model allowance, sets the limit. It then asserts:
  - every recorded budget is the same object
  - `budget.remaining(ranking=True)` is exactly `27.0` (`1030 − 3 − 1000`)
  - with the clock moved to `1027.0`, `remaining(ranking=True)` is `0`
- A second test covers U4's fail-fast path. With `deadline = 1002.0` and the clock at `1000.0`, the model deadline (999) has already passed, so the budget has no time left. The real U4 gateway then raises `ModelUnavailable`, so a `RecordingGateway` raises it whenever `budget.remaining()` is 0. The stored plan must be unchanged.
- U4 is not changed.

### 6.4 The concurrency test (Q5)

1. Create one plan at version N.
2. Open two `Database` connections, each with its own `PostgresPlanRepository` and `PlanningServices`, as two Lambda instances would have.
3. Give each a `GatedGateway`, a test-only wrapper that awaits a shared `asyncio.Event` before returning its scripted `interpret` reply.
4. Start both `say` calls with `asyncio.gather(..., return_exceptions=True)`. Wait until both gateways have been called, which means both have loaded version N, then set the event.
5. Assert:
   - exactly one result is a `TurnResult` and the other is `VersionConflict`
   - the stored version is N + 1
   - the stored plan equals the winner's plan
6. Run the same test for `select_course` against `say`.

### 6.5 The speed test (Q3)

- A `scaled_courses()` helper clones the roster fixtures under new IDs and subjects until it has 4,000 courses (the C5 approach, copied into `u5_support.py`). The courses are loaded into Postgres through C5's `replace_snapshot`, and the cache is warmed with one `all_courses` call.
- Two cases are timed with `time.perf_counter`, best of 3. Each must be under `2.0 × COURSEFIT_PERF_FACTOR` seconds.
  - **A `say` turn that ends with results** on a plan with a requirement. The fake gateway answers immediately, and the plan is reset to the same version before each run.
  - **A `select_course`** on a plan that already has 9 picks, so warnings check 10 courses, followed by the refresh.
- The tests are marked `db`, so they run with the database suite in CI.

### 6.6 Properties (NFR-U5-T2)

- **Shared Hypothesis profiles:**
  - Pure properties (P-U5-4 to 6) use the shared `dev` and `ci` profiles registered in the root `conftest.py` and selected by `HYPOTHESIS_PROFILE`.
  - Postgres properties (P-U5-1 to 3) use a `DB_SETTINGS` in `u5_support.py` that mirrors U1's `u1_support.DB_SETTINGS`:
    - 25 examples in `dev` and 50 in `ci`
    - no deadline
    - the `function_scoped_fixture` and `too_slow` health checks suppressed
    - tables reset inside each example
- **Generators (PBT-07):** U0 strategies for `BusyBlock`, `WeeklyBlock` and `Selection`, with plans built through U3's `apply_selection` so every generated plan is valid. For P-U5-1, the fake gateway is scripted to fail at a generated step.
- **Oracle (PBT-08):** P-U5-4 compares `within_term` with a brute-force day-by-day expansion of each block over Jan 25 to May 22, 2027.
- **Seeds (PBT-09):** failures print the reproduction blob through the shared profiles.

## 7. Requirements traceability

| Requirement | Pattern | Test |
|---|---|---|
| NFR-U5-P1 | §4 | §6.5 |
| NFR-U5-P2 | §1 | §6.3 |
| NFR-U5-P3, R1 | §2 | P-U5-1, S1–S10 failure examples |
| NFR-U5-R2 | §3 | §6.4 |
| NFR-U5-S1 to S4 | §5 | ownership example on every method, no-logging test, message length test |
| NFR-U5-T1 to T4 | §6 | as listed |
