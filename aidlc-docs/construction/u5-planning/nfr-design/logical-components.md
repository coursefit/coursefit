# U5 Planning Logical Components

U5 adds no infrastructure: no queue, cache, circuit breaker or background job. It runs inside the MCP Lambda's request path, built once per instance by U6.

| Component | Responsibility | NFRs |
|---|---|---|
| `PlanningServices.build(plans, roster, catalog, gateway, *, clock=time.monotonic)` | Builds S1–S4 and U4's `InterviewEngine` and `Recommender` around one gateway. Called once per Lambda instance by U6, and once per run by U8. Holds no per-request state. | R3 |
| S1 `PlanService` | Plan lifecycle, goal guard and busy blocks. No model calls, so no deadline. | R1, S1 |
| S2 `ConversationService.say` | One `TurnBudget(deadline − SAVE_RESERVE)` per call. Load, interpret, decide, build the turn, then save once. | P1–P4, R1, R2 |
| S3 `RecommendationService` | `get_recommendations` (own budget, read only), `list_section_options` (no model), and `shortlist` (uses the caller's budget, no load or save). | P1, P2 |
| S4 `SelectionService` | Load, apply the U3 selection, save, then refresh with a new budget. The only post-save catch (BR-SEL-5). | P2, R1, R2 |
| `SAVE_RESERVE = 3.0` | Module constant (Q6). | P2 |
| `PlanningInputError` and its subclasses | Safe `public_message`, at most 300 characters, from fixed templates. U6 registers the mapping to `invalid_input`. | S4 |

## Dependencies used at run time

| Dependency | Owner | How U5 uses it |
|---|---|---|
| `PlanRepository` (Postgres) | U1 | `get` and `save` are single autocommit statements; `save` checks the version. |
| `RosterRepository` (Postgres plus instance cache) | U2 C5 | Gives warm reads in at most 50 ms, and cache invalidation by snapshot ID. |
| `RuleCatalog` | U2 C4 | Supported requirements, and the rules behind eligibility. |
| `apply_selection`, `remove_selection`, `selection_conflicts`, `remaining_credits` | U3 | Pure functions. |
| `InterviewEngine`, `Recommender` (including `assumption_keys`, I-U4-1), `TurnBudget` | U4 | Model work within the budget; deterministic eligibility. |
| U6 error boundary and metrics | U6 and U1 | Tool latency and errors, and the version-conflict metric. U5 emits nothing itself. |

## Test-only components (in `packages/coursefit-planning/tests/`)

| Component | Purpose |
|---|---|
| `u5_db.py` | Disposable PostgreSQL 17 with U1's bootstrap, migrations and roles (Q2). |
| `u5_support.py` | Fixture roster and catalog builders, `scaled_courses()` (about 4,000 courses), scripted scenario responses. |
| `RecordingGateway` | Wraps `FakeModelGateway` and records each `budget`. Raises `ModelUnavailable` when `remaining()` is 0, like the real gateway (Q4). |
| `GatedGateway` | Wraps `FakeModelGateway` and waits on an `asyncio.Event`, so two requests overlap in the concurrency test (Q5). |

## Handoffs

- **U6 (Uday, tools and handler):**
  - Build `PlanningServices` once per Lambda instance.
  - Pass `deadline = time.monotonic() + 55.0` taken at tool-call start (55 s since U6 NFR Requirements Q2, 2026-12-15, so the reply beats a 60 s host cut-off; NFR-1.1 still holds).
  - Register `PlanningInputError`.
- **U6 (Aditya, infrastructure):** keep the MCP Lambda's timeout above 60 s. The exact value is set in U6 Infrastructure Design.
- **U8:** call `PlanningServices.build` with a fallback-disabled gateway, and pass its own deadline per turn.
