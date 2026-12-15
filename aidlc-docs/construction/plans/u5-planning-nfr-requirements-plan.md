# U5 Planning NFR Requirements Plan

**Owner** Uday Tyagi

**Unit** U5 Planning, services S1–S4 (`packages/coursefit-planning`), branch `u5-planning`

## Constraints already agreed

- **Time:** the end-to-end demo target is a shortlist within 60 seconds of the student's last answer (NFR-1.1).
  - U4 gets up to 45 seconds of model work per turn, with a 15-second ranking reserve (NFR-U4-1).
  - U5 owns the request deadline and creates one `TurnBudget` per request (U4 NFR Design, logical-components.md). Time spent loading the roster or checking feasibility counts against the deadline but not against the model budget.
- **Database:** `PlanRepository.get` and `save` are single autocommit statements, so no transaction stays open during model calls.
  - The request path has a 2 s statement limit and a 1 s lock wait (U1-NFR-T2).
  - Any database timeout fails closed with `internal` (U1-NFR-T5).
- **Roster reads:** C5 keeps a per-instance cache keyed by the snapshot ID. Warm, `all_courses` takes at most 50 ms and `get_course` at most 50 ms. A cold load takes at most 3 s (NFR-C5-P2).
- **Saving and errors (FD):** fail closed, no retry on a version conflict, and save before the refresh in S4 (business-rules.md BR-TX, BR-SEL-4).
- **Logging:**
  - U1 allows only listed log fields and metric names (U1-NFR-S8).
  - U6's error boundary already emits `tool_latency_ms`, `tool_error` and `plan_version_conflict` per tool.
  - U4 emits per-attempt model events (NFR-U4-4).
- **Stack:** Python 3.12, the uv workspace, Pydantic v2, pytest with pytest-asyncio, Hypothesis with the shared profiles, Ruff and strict mypy.
  - Disposable PostgreSQL 17 through U1's test fixture (U1-NFR-Q1).
  - `FakeModelGateway` from `coursefit_recommend.testing`.
- **Extensions:** Security Baseline enabled. Property-Based Testing Partial (PBT-02, 03, 07, 08 and 09 blocking). Resiliency Baseline disabled.

## Plan

- [x] 1. Review the approved functional design and the inherited requirements (NFR-1 to NFR-5, U1, U2 C5 and U4 NFRs).
- [x] 2. Ask the questions below, recording a letter and a reason for each (Team Standing Rule 3).
- [x] 3. Resolve any ambiguity in the answers.
- [x] 4. Write `u5-planning/nfr-requirements/nfr-requirements.md` and `tech-stack-decisions.md`.
- [x] 5. Rule 1 impact check (requirements.md, stories.md), and update other docs if needed.
- [x] 6. Extension compliance check, then present the completion message.
- [x] 7. Record approval and update aidlc-state.md.

**Approval** (2026-12-15): Continue to Next Stage. The NFR requirements match the Q1–Q6 answers, and the 3-second save reserve is a good catch.

**Answers** (2026-12-15): Q1 A, Q2 A, Q3 B, Q4 A, Q5 A, Q6 A. The user gave reasons in chat. Each reason matched exactly one option, so the letters were recorded from the reasons. No ambiguity remained.

## Questions

Record a letter and a brief reason for each answer.

### Question 1: Time for U5's own work

How long may U5's own work take in one turn, not counting model calls? This covers the plan load, roster reads, eligibility, feasibility, warnings and the save.

A) At most 2 seconds with a warm roster cache, measured in a test against a full-size roster (about 4,000 courses) with `FakeModelGateway`. A cold cache adds up to 3 s (NFR-C5-P2). That stays well inside the 15 s the turn keeps for non-model work. (Recommended)

B) At most 5 seconds warm. The looser target is less likely to fail tests on a slow CI machine, but it hides slow code longer.

C) No separate U5 target: only the 60-second end-to-end target, measured by U8.

[Answer]: A — A 2-second budget for U5's own work is testable with FakeModelGateway and leaves most of the turn for model calls. A looser target hides slow code, and having no U5 target means problems only show up late in the U8 benchmark.

### Question 2: The deadline and time for the save

U6 gives U5 an absolute monotonic deadline. If U4 can use all of it, the save and the reply may have no time left. How should the time be split?

A) U6 sets the deadline at request start plus 60 s. U5 hands U4 a model deadline 3 s earlier, which leaves time for the save (2 s statement limit) and the reply. Once the model work finishes, U5 always completes the save and the reply. (Recommended)

B) U5 passes U6's deadline to U4 unchanged and relies on U4's own 15 s reserve. This is simpler, but a slow final ranking can leave no time for the save.

C) Other (describe).

[Answer]: A — Giving U4 a deadline 3 seconds earlier guarantees time to save the plan and reply once the model work finishes. Passing the deadline through unchanged risks a slow ranking using all the time, leaving a correct answer unsaved.

### Question 3: What U5 logs and measures

U6 already records latency and errors per tool, and U4 records each model attempt. What should U5 add?

A) Two counts-only metrics:
   - `planning_turn_outcome`, by tool and turn kind (question, results, conflict or ack).
   - `planning_refresh_failed`, by tool, for a selection that was saved but whose refresh failed (BR-SEL-5).

   Adding them needs a small U1 allow-list change, made as its own commit in the U5 PR with Saksham as reviewer, the same way as I-U0-1 and I-U4-1. No new log fields, and no student text. (Recommended)

B) Nothing new. U6 and U4 metrics are enough. A selection that was saved but whose refresh failed returns a normal ack, so it is counted nowhere. U4's failed model attempts are the only trace.

C) Metrics plus one structured log line per service call (operation, outcome, duration, model-call count, saved or not). Needs more U1 allow-list fields.

[Answer]: B — U6 already records latency and errors per tool, and U4 records every model attempt, which is enough for our MVP and demo. Adding metrics needs another U1 change and another reviewer for little benefit. We'd rather keep U5's scope tight and revisit if Build and Test shows gaps.

### Question 4: Which properties are required

The functional design lists six candidate properties (business-logic-model.md section 8):
- P-U5-1 fail closed
- P-U5-2 idempotent selection
- P-U5-3 busy replace
- P-U5-4 term window oracle
- P-U5-5 notes bound
- P-U5-6 goal guard

Which become required Hypothesis tests?

A) All six. P-U5-1 to 3 use Postgres and run on U1's database-backed profile counts (25 examples in dev, 50 in CI). P-U5-4 to 6 are pure and use U0's profile counts. They map to PBT-03 (invariants) and PBT-08 (oracle), with domain generators under PBT-07. (Recommended)

B) Only the pure ones (P-U5-4 to 6) as properties. P-U5-1 to 3 become example tests, which run faster but cover fewer cases.

C) None as properties. Example tests only.

[Answer]: A — All six protect rules students depend on: nothing saved on failure, no double-counted selections, and wrong-year rejection. Property tests catch edge cases examples miss, and the AI writes them, so the cost is small. Postgres-backed ones use the smaller example counts to keep CI fast.

### Question 5: Test layers

How should U5's tests use the database?

A) The ten scenarios S1–S10, the version-conflict tests and P-U5-1 to 3 run against the disposable Postgres. A concurrency test runs two `say` calls on one plan and asserts that exactly one saves and the other gets `VersionConflict`. Rule-level tests use U1's `InMemoryPlanRepository` and U2's `InMemoryRosterRepository` for speed. (Recommended)

B) Everything runs on Postgres. One test style, but a slower suite.

C) Everything runs in memory, except S1–S10.

[Answer]: A — The scenarios and concurrency test need real Postgres to prove saving and version conflicts actually work. Rule-level tests don't touch the database, so running them in memory keeps the suite fast without losing coverage.

### Question 6: New dependencies

U5 depends only on workspace packages (contracts, platform, cornell, schedule, recommend) and Pydantic. Development uses pytest, pytest-asyncio and Hypothesis, plus U1's Postgres test fixture.

A) No new third-party runtime or development dependencies. (Recommended)

B) Add a dependency (name it and give the reason).

[Answer]: A — Everything U5 needs already exists in the workspace packages and our standard test tools. No new dependencies means nothing new to review, secure or lock.
