# U5 Planning Non-Functional Requirements

The decisions Q1–Q6 are in `aidlc-docs/construction/plans/u5-planning-nfr-requirements-plan.md`. The functional rules (BR-…) are in `../functional-design/business-rules.md`.

## Performance and time

- **NFR-U5-P1 · U5's own work.** In one turn, U5's work outside model calls takes **at most 2 seconds** with a warm roster cache. That work is the plan load, roster reads, eligibility (assumption keys), feasibility, selection warnings, the save and building the result.
  - It is measured by a test against a full-size roster of about 4,000 courses, with `FakeModelGateway` answering immediately.
  - A cold roster cache can add up to 3 s (NFR-C5-P2), which is outside this target.
  - The 2 s fits well within the 15 s that U4's budget leaves for non-model work (NFR-U4-1). (Q1)
- **NFR-U5-P2 · The deadline and the save reserve.** U6 passes each model-backed method an absolute monotonic deadline of **request start + 55 s** (55 s since U6 NFR Requirements Q2, 2026-12-15, so the reply beats a 60 s host cut-off; NFR-1.1 still holds).
  - U5 builds the turn's single `TurnBudget` with a model deadline **3 s earlier** (`SAVE_RESERVE = 3 s`). That leaves time for the save, whose statement limit is 2 s (U1-NFR-T2), and for the reply.
  - Once the model work has returned, U5 always finishes the save and builds the reply. It doesn't check the deadline again.
  - If less than the reserve is left when a model-backed method starts, U4's budget fails fast with `ModelUnavailable` and nothing is saved (BR-TX-3). (Q2)
- **NFR-U5-P3 · No transaction held across model calls.** `PlanRepository.get` and `save` are single statements (U1). U5 never opens a transaction around model work, so the 5 s idle-in-transaction limit (U1-NFR-T2) can't be reached by a slow model.
- **NFR-U5-P4 · Bounded work per request.** Each request makes at most one plan load and one save (BR-TX-1). The one exception is S4, which saves before the refresh (BR-SEL-4).
  - Roster reads go through C5's cache: one `all_courses` per turn, plus one `get_course` per selection for warnings.
  - A plan holds at most 10 selections (U0), and notes are capped at 10 (BR-NOTE-1).

## Reliability

- **NFR-U5-R1 · Fail closed.** Any error before the save leaves the stored plan and its version unchanged: model, validation, U3 selection, timeout and database errors (BR-TX-3, NFR-3.2, U1-NFR-T5).
  - The only deliberate exception is a valid selection. It is saved before the refresh, and the refresh failure becomes an ack (BR-SEL-5, Q4 of FD).
- **NFR-U5-R2 · Concurrency.** Two requests on the same plan never both save from the same version. Exactly one wins, and the other gets `VersionConflict`, which is passed through and never retried (BR-TX-5).
- **NFR-U5-R3 · No hidden state.** U5 services hold no per-request or per-plan state between calls. Each call is safe on any Lambda instance. The roster cache belongs to C5.

## Security and privacy

- **NFR-U5-S1 · Ownership.** Every plan load goes through `plans.get(client_id, plan_id)`, so another client's plan is `NotFound` (BR-TX-2, NFR-2.4, SECURITY-08).
- **NFR-U5-S2 · No sensitive data in logs or metrics.** U5 adds **no** log lines, log fields or metrics (Q3), and needs no U1 allow-list change.
  - U6 records tool latency and errors, U1 records version conflicts, and U4 records model attempts.
  - U5 never passes student text, busy blocks or notes to a logger (NFR-2.7, SECURITY-03).
  - A selection that was saved but whose refresh failed returns a normal ack, so it isn't counted separately. U4's failed model attempts are the trace. This is to be revisited if Build and Test shows a gap.
- **NFR-U5-S3 · Model inputs.** U5 passes the plan to U4, and U4 builds the task payloads (NFR-U4-5). U5 adds no model inputs of its own, and assumption keys are computed without a model call (BR-ASM-1).
- **NFR-U5-S4 · Errors.** Messages shown to students come only from `PlanningInputError.public_message` (≤ 300 characters, with no internal detail) and the existing U1, U3 and U4 mappings. Everything else becomes `internal` at U6's error boundary (SECURITY-09, SECURITY-15).

## Testing

- **NFR-U5-T1 · Test layers.** (Q5)
  - **On disposable PostgreSQL 17** with U1's migrations and the same roles as production (U1-NFR-Q1 and Q2), through U5's own fixture module `tests/u5_db.py` (NFR Design Q2):
    - the ten scenarios S1–S10
    - the version-conflict tests
    - P-U5-1 to 3
    - a **concurrency test**: two `say` calls on one plan, where exactly one saves and the other gets `VersionConflict`
  - **In memory:** rule-level tests use U1's `InMemoryPlanRepository` and U2's `InMemoryRosterRepository`.
  - All model calls use `FakeModelGateway`, so no test needs live credentials.
- **NFR-U5-T2 · Required properties.** All six candidate properties are required Hypothesis tests. (Q4)

  | Property | PBT rule | Backend | Example counts |
  |---|---|---|---|
  | P-U5-1 Fail closed | PBT-03 | Postgres | U1 database profile: 25 dev, 50 ci |
  | P-U5-2 Idempotent selection | PBT-03 (idempotence) | Postgres | U1 database profile |
  | P-U5-3 Busy replace | PBT-03 | Postgres | U1 database profile |
  | P-U5-4 Term window | PBT-08 (oracle) | Pure | U0 shared profiles |
  | P-U5-5 Notes bound | PBT-03 | Pure | U0 shared profiles |
  | P-U5-6 Goal guard | PBT-03 | Pure | U0 shared profiles |

  Generators build valid plans, busy blocks and selections from U0's strategies (PBT-07). Failing seeds are reproducible through the shared profiles (PBT-09).
- **NFR-U5-T3 · Required example tests.** These are the S1–S10 scenarios and the extra examples in business-logic-model.md §7, including:
  - target met with no model call
  - an outage during refresh that keeps the selection
  - an unsupported saved requirement
  - wrong-year busy blocks
  - a goal below the selected credits
  - an identical repeat selection that doesn't create a new version
- **NFR-U5-T4 · Time test.** A test checks NFR-U5-P1 (2 s warm, full-size roster, fake model). Another checks that the `TurnBudget` deadline is 3 s before the caller's deadline (NFR-U5-P2). The time test uses a fixed tolerance so CI stays stable; NFR Design sets how.

## Maintainability

- **NFR-U5-M1 · Checks.** Ruff and strict mypy pass on `packages/coursefit-planning`. U5 imports only the packages it declares (contracts, platform, cornell, schedule, recommend; unit-of-work.md conventions).
- **NFR-U5-M2 · Interface changes.** The interface changes I-U0-1 and I-U4-1 are separate commits in the U5 PR, reviewed by Aryan and Sai Vamsi (domain-entities.md §5).

## Handoffs to other owners

- **U6 (Uday, tools and handler):** sets the deadline at request start + 55 s (55 s since U6 NFR Requirements Q2, 2026-12-15, so the reply beats a 60 s host cut-off; NFR-1.1 still holds), using the monotonic clock, and passes it to the model-backed S2, S3 and S4 methods.
- **U6 (Aditya, infrastructure):** the MCP Lambda's timeout must be above 60 s so the deadline is reached first. The exact value is set in U6 Infrastructure Design.

## Extension applicability

- **Security Baseline (enabled):**
  - Compliant:
    - SECURITY-08: ownership (S1)
    - SECURITY-03 and 14: no new logs (S2)
    - SECURITY-11: model inputs stay in U4, and keys are computed without a model call (S3)
    - SECURITY-09 and 15: errors and fail closed (S4, R1)
    - SECURITY-05: inputs already validated by U0 schemas; U5 adds the term and goal checks from FD
    - SECURITY-10: no new dependencies (tech-stack-decisions.md)
  - Not applicable to this unit: SECURITY-01, 06, 07 and 12 belong to U1 and U6 infrastructure and credentials.
- **Property-Based Testing (Partial):**
  - PBT-03 (P-U5-1, 2, 3, 5, 6), PBT-07 (U0 strategies), PBT-08 (P-U5-4) and PBT-09 (shared profiles) are required and planned.
  - PBT-02 (round trip) doesn't apply: U5 adds no serialized types. I-U0-1's new field is covered by U0's existing round-trip property.
- **Resiliency Baseline:** disabled, so skipped. The product rules for fail closed and no retry still apply.
