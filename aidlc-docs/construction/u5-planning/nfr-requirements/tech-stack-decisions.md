# U5 Planning Technology Decisions

| Area | Choice | Rationale |
|---|---|---|
| Runtime and packaging | Python 3.12, uv workspace member `packages/coursefit-planning` | Shares the lock file, CI and checks with the other units. |
| Dependencies | Workspace packages only: `coursefit-contracts`, `coursefit-platform`, `coursefit-cornell`, `coursefit-schedule`, `coursefit-recommend`, plus Pydantic v2 | Q6: nothing new to review, pin or scan (SECURITY-10). |
| Concurrency model | `async` service methods on the caller's event loop | Matches U1's and U4's async interfaces. U5 starts no background tasks. |
| Time | `time.monotonic()` deadlines, with an injectable clock through U4's `TurnBudget` | Matches U4's budget. Tests control the clock (NFR-U5-P2, T4). |
| Persistence | U1 `PlanRepository` (Postgres in production, `InMemoryPlanRepository` in rule tests) | Optimistic versioning with no open transaction across model calls (NFR-U5-P3). |
| Roster | U2 C5 `RosterRepository` (Postgres with an instance cache; `InMemoryRosterRepository` in tests) | Warm reads stay within 50 ms (NFR-C5-P2). |
| Model access | U4 `Recommender` and `InterviewEngine`; `FakeModelGateway` in all automated tests | No live credentials in tests. U8 uses the real gateway. |
| Logging and metrics | None added (Q3) | U6, U1 and U4 already cover tool, conflict and model events. |
| Tests | pytest, pytest-asyncio, Hypothesis (shared U0 and U1 profiles), a disposable PostgreSQL 17 fixture (U5's own `u5_db.py`, the C5 and U7 pattern) | Q4 and Q5: real Postgres where saving and conflicts matter, in memory elsewhere. |
| Checks | Ruff and strict mypy | Same as the rest of the workspace. |
