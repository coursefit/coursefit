# U1 Platform: NFR Design Plan

**Unit**: U1 Platform (`packages/coursefit-platform`)
**Owner**: Saksham Diwan
**Confirmations needed from**: Aryan Patel (U2 C5 roster refresh: U1-NFR-T9 and the job transaction API), Uday Tyagi (U5 and U6 tools and handler: the event loop and FastMCP (D2), the session-profiles API and how services get U1 objects (D3))
**Depth**: Standard, kept short for the Dec 16 deadline.

## Inputs
- `aidlc-docs/construction/u1-platform/functional-design/` (approved)
- `aidlc-docs/construction/u1-platform/nfr-requirements/` (approved): `nfr-requirements.md` (U1-NFR-…, including section 8, items D1–D3), `tech-stack-decisions.md`, `database-handoff.md`
- Extensions: Security Baseline (enabled), Property-Based Testing in Partial mode

## Category check (all five evaluated)
| Category | Applies? | Covered by |
|---|---|---|
| Resilience | Yes: dead connections after a Lambda freeze, database errors, secret rotation | Q1, Q2, Q6, Q7 |
| Scalability | Mostly settled in NFR Requirements (one connection per instance, reserved concurrency, RDS Proxy as the upgrade path). The one open design point is not tying the code to a direct connection. | Q1 (prepared statements and the proxy upgrade, noted in the design) |
| Performance | Yes: round trips per call and transaction handling | Q2, Q4, Q5 |
| Security | Yes: secrets, the certificate file, third-party library logs | Q6, Q8 |
| Logical components | Yes: how U1's parts are wired and handed to U5 and U6. **No queue, cache, or circuit breaker**: the timeouts already make the database fail fast, and a circuit breaker would only matter at much higher load (NFR-3.1 excludes HA). | Q3, Q9, Q10, and the logical-components document |

## Plan Steps
- [x] 1. Analyze the approved NFR requirements, including items D1–D3
- [x] 2. Collect answers to the questions below, each as a letter plus a reason (Team Standing Rule 3)
- [x] 3. Resolve any ambiguous or contradictory answers with follow-up questions (none needed: all 10 answers are clear and consistent)
- [x] 4. Write `nfr-design-patterns.md`: connection lifecycle across Lambda freezes (D1), the event loop (D2), session profiles and job transactions (D3), transactions and isolation, failure handling, secrets, logging and metrics, and the latency budget per call
- [x] 5. Write `logical-components.md`: every U1 component, what it owns, its interface, and how U5, U6, U2, and U7 obtain it
- [x] 6. Record the items for teammates to confirm (section below), and update `database-handoff.md` if any answer changes what Aditya provisions
- [x] 7. Check whether any decision changes `requirements.md`, `stories.md`, `component-methods.md`, or the approved U1 tech-stack decisions, and propose the edits (Team Standing Rules 1 and 2)
- [x] 8. Check the artifacts against the Security Baseline and PBT rules, then present the completion message

---

## Items for teammates to confirm

These are not answered here. They're recorded so the owners can confirm them, in a pull request comment or in person. Each confirmation is logged in `audit.md`.

> **Gate (added at NFR Design approval, 2026-12-12): T-1 to T-4 must all be confirmed and recorded in `audit.md` before U1 Code Generation starts generating code.** The code generation plan (Part 1) may be written and reviewed meanwhile; its first step checks this gate. If a confirmation changes an interface, the design documents and `component-methods.md` are updated first (Team Standing Rule 2), and the "pending confirmation" markers are removed once T-2 and T-4 are confirmed.

| # | For | Item | Status |
|---|---|---|---|
| T-1 | **Aryan** (U2 C5) | **Roster-refresh expectations (U1-NFR-T9)**: (1) all Cornell fetches finish before the write transaction opens; (2) the snapshot write is one transaction with its own explicit timeouts; (3) the swap holds its locks only briefly, because request-path roster reads wait at most 1 s. Placeholder values until U2's NFR Requirements: statement 120 s, lock wait 10 s, idle in transaction 30 s, Lambda timeout 15 minutes. | Confirmed by Aryan, 2026-12-12 |
| T-2 | **Aryan** (U2 C5) | **The job transaction API** (Q3) that the refresher uses to set those timeouts. | Confirmed by Aryan, 2026-12-12 |
| T-3 | **Uday** (U6 handler) | **Event loop and FastMCP (D2)**: how the handler runs FastMCP inside Lambda (which adapter, and whether it keeps one event loop per instance or creates one per invocation), and that U1's database is opened on that same loop (Q1, Q2, Q10). | Confirmed by Uday, 2026-12-12 |
| T-4 | **Uday** (U5 services, U6 tools) | **Session-profiles API and wiring (D3)**: how services and tools obtain the U1 objects (Q9) and the request-path session (Q3). Any interface change goes into `component-methods.md`. | Confirmed by Uday, 2026-12-12 |

---

# Questions

Answer each question with a **letter plus a reason**. **(Recommended)** marks the option that best fits the approved requirements and the deadline. If none fits, choose the last option and describe your preference.

## Question 1
How should U1 hold its one database connection per Lambda instance, given that Lambda freezes the instance between invocations (D1)? While frozen, the database or the network can close the connection, and background tasks don't run. When the instance thaws, any timers that came due fire at once, possibly during a request.

A) **No pool.** A small `Database` holder keeps one `AsyncConnection` per instance and has no background tasks, so freezing can't interrupt anything. At the start of each invocation it checks the connection (Q2) and reconnects once if needed. This drops `psycopg_pool` from the approved tech stack, because a pool of size 1 adds background workers (lifetime and idle timers) that are exactly the freeze problem, and gives nothing back when each instance serves one request at a time. (Recommended)

B) **Keep `psycopg_pool`** as approved, with `min_size = max_size = 1`, the pool's check on checkout, and its idle and lifetime timers turned off so no background work is scheduled. One less piece of hand-written code, but the pool's internals still have to be checked against the freeze behavior.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Each instance handles one request at a time, so a pool of size 1 adds nothing, and its background timers are the freeze problem. A plain connection holder with no background tasks can't be interrupted by Lambda freezing it.

## Question 2
How should a dead connection be detected after a freeze?

A) **Check once per invocation.** At the start of each invocation, before any request work, run a trivial query (about 1 ms inside the VPC). If it fails, reconnect once; if that also fails, the call fails closed with `internal`. Statements are **never** retried after they've been sent, because a statement that failed mid-flight may already have run. (Recommended)

B) **No check.** Send the first statement directly, and reconnect only when it fails, without retrying it. That saves 1 ms per call, but the first call after a long freeze fails with `internal` and the host has to retry.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: One trivial check per invocation (about 1 ms) catches a dead connection before any request work. Statements are never retried after sending, because a failed statement may already have run.

## Question 3
What should the session-profiles API look like (D3, U1-NFR-T2, T4, T7)? Request-path limits are set when the connection opens. Jobs need longer, explicit limits.

A) **Per-transaction limits for jobs.** The request path uses the session defaults set at connect and needs no extra code. A job wraps each long transaction in `async with db.transaction(timeouts=JobTimeouts(statement=..., lock=..., idle_in_transaction=...), deadline=lambda_remaining_time)`. That issues `SET LOCAL` for the three limits, which end automatically with the transaction, so they can't leak into later work. `JobTimeouts` refuses zero and refuses any value not below the Lambda's remaining time (T7). Everything else a job runs keeps the short fail-safe limits. (Recommended)

B) **Per-process profile.** Each Lambda chooses a profile once at startup (`db.open(profile=Request())` or `db.open(profile=Job(...))`), and every statement in that process uses it. Simpler, but the roster refresh's short reads would also get the long limits.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: SET LOCAL limits end with each transaction, so they can't leak into later work. Short reads in a job keep the fail-safe limits, and JobTimeouts enforces the refusal rules from T7.

## Question 4
Should connections run in autocommit mode? By default psycopg opens a transaction on the first statement and keeps it open until `commit`, so a code path that forgets to commit leaves a transaction idle (and the idle-in-transaction limit then ends it).

A) **Autocommit on.** A single statement commits by itself. Every multi-statement unit (rate limit, `create`, failed-login counter) uses an explicit `async with conn.transaction():` block, which commits on success and rolls back on any exception. (Recommended)

B) **Autocommit off** (the psycopg default), with explicit `commit` and `rollback` calls

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Single statements commit on their own, and each multi-statement unit uses an explicit transaction block. A forgotten commit can't leave a transaction open.

## Question 5
Which transaction isolation level?

A) **Read committed** (the Postgres default). The functional design already handles concurrency with explicit mechanisms: the version check in `save`'s `WHERE` clause, insert-first row locks in a fixed order for rate limits, and a client-row lock in `create`. A deadlock or serialization error fails closed as `internal`, with no retry. (Recommended)

B) **Serializable** for every transaction, with an automatic retry on serialization failures. Safer against designs that miss a race, but it adds retries, which the design otherwise avoids.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Read committed is the default. The functional design already handles races with the version check, insert-first locks in a fixed order, and a client-row lock, so serializable retries would add complexity we avoid elsewhere.

## Question 6
How should database credentials be read and refreshed?

A) Read the secret from Secrets Manager once per instance, at the first connect, and keep it in memory. If a reconnect later fails with an authentication error (for example, after the password was rotated), read the secret again once and retry the connect. The password is never logged, and the connection settings are never logged with it. (Recommended)

B) Read the secret on every connect. Always fresh, but it adds a Secrets Manager call to every reconnect.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Reading the secret once per instance saves a Secrets Manager call on every reconnect. One re-read after an authentication failure covers a rotated password.

## Question 7
Should the AWS SDK (boto3), which reads the secret, be a pinned dependency?

A) Yes. Pin `boto3` in `uv.lock` and bundle it, rather than relying on the copy the Lambda runtime happens to include. The version is then known, scanned by pip-audit, and the same locally and in AWS (SECURITY-10). (Recommended)

B) No. Use the Lambda runtime's built-in boto3 and keep the bundle smaller.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Pinning boto3 in uv.lock means pip-audit scans the exact version and local and AWS behavior match (SECURITY-10). The larger bundle is acceptable.

## Question 8
Third-party libraries (psycopg, boto3, httpx in other units) write their own logs, which could include connection details or URLs. How should U1's allow-list (BR-LOG-1) cover them?

A) Attach the allow-list filter to the **root** log handler, so every log line from any library passes through it. Set third-party loggers to `WARNING`. A library's free-text message can't pass the allow-list, so its line is reduced to the allowed fields: level, logger name as `component`, and `dropped_fields`. (Recommended)

B) Filter only CourseFit's own loggers, and turn third-party logging off entirely

C) Other (please describe after [Answer]: tag below)

[Answer]: A: A root-level filter means no library can write free text to the logs. Third-party loggers at WARNING keep the noise down.

## Question 9
How should U5 services and U6 tools obtain U1's objects (D3)? The functional design lists free functions (`authenticate`, `require_plan_owner`, and so on), but each needs the database.

A) **One explicit object, built once per instance.** `Platform.create(settings)` returns an object holding the database, `access` (the C2 functions as methods), `plans` (a `PlanRepository`), and the metrics emitter. U6 builds it at startup and passes it to services. Tests build one with `InMemoryPlanRepository` and a fake access layer. The C2 signatures stay the same apart from becoming methods (`platform.access.authenticate(...)`), which goes into `component-methods.md`. (Recommended)

B) **A module-level singleton.** `init_platform(settings)` stores it, and the free functions read it. The signatures stay unchanged, but tests must reset global state, and two tests can't use different databases at once.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: One explicit Platform object, built per instance, makes dependencies visible and lets tests build one with InMemoryPlanRepository. A global singleton makes tests share state.

## Question 10
How should U1 handle the event loop (D2)? The Lambda handler is synchronous, while U1 and the MCP server are async. An async connection belongs to the event loop it was opened on. If the handler (U6, Uday) creates a new loop for each invocation, a connection opened on an earlier loop can't be used.

A) **Lazy open on the running loop, with a loop check.** U1 opens its connection on the first invocation, inside whatever loop is running, and remembers that loop. If a later invocation runs on a different loop, U1 discards the old connection, opens a new one, and logs a `db_loop_changed` warning. This works with whatever U6 chooses, but it is only fast if U6 keeps **one loop per instance**, which U1 asks Uday to confirm (T-3). (Recommended)

B) **U1 owns the loop.** U1 creates a module-level loop at import and opens the connection on it. U6's handler must then run every invocation on `platform.loop`. Strict, but it ties U6's FastMCP adapter to a loop U1 created.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: It works with whatever loop Uday's handler uses and still recovers if the loop changes. It's only fast if U6 keeps one loop per instance, and that's the confirmation item T-3.

---

# Step 7: Impact on other documents (Team Standing Rules 1 and 2)

**Already updated** (U1's own approved NFR documents, as a direct result of the answers above):
- `nfr-requirements.md`: U1-NFR-P3 now says the connection opens on the first invocation (Q10). S10 lists boto3 and drops `psycopg_pool` (Q1, Q7). D1 and D2 note how they were resolved.
- `tech-stack-decisions.md`: the connection-holder row is replaced (Q1), a boto3 row is added (Q7), and both are added to the rejected alternatives.
- `database-handoff.md`: the connection opens on the first invocation, and boto3 is bundled. Nothing changes in what Aditya provisions.

**Proposed, not yet edited**:

| # | Decision | Document and proposed edit |
|---|---|---|
| I-12 | U1's objects come from one `Platform` per instance (Q9) | **`component-methods.md` C2**: the same signatures, called as methods of `platform.access`. **C3**: available as `platform.plans`; add `InMemoryPlanRepository`. Add a short **Platform** section: `Platform.create(settings)`, `await platform.begin_invocation()`, `Platform.for_tests(...)`, and `FakeAccess`. |
| I-13 | Shared database plumbing (D3, Q3, Q4) | **`component-methods.md`**: add a **Shared database (`coursefit_platform.db`)** section: `Database.transaction(timeouts=None, deadline=None)`, `JobTimeouts(statement, lock, idle_in_transaction)`, `execute`, `fetch_one`, `fetch_all`, and `run_migrations(db)`. |
| — | `requirements.md`, `stories.md` | Not affected: these are implementation patterns behind the existing requirements |

## Question 11
When should I-12 and I-13 go into `component-methods.md`? Both are interfaces Uday (T-4) and Aryan (T-2) still have to confirm.

A) Apply them now, marked "pending confirmation (T-2, T-4)", so Uday and Aryan review the actual text, and remove the marker once they confirm. Same approach as Questions 16 and 18. (Recommended)

B) Wait until Uday and Aryan confirm, then apply them

C) Other (please describe after [Answer]: tag below)

[Answer]: A: apply them now, marked "pending confirmation (T-2, T-4)", so Uday and Aryan review the actual text, and remove the marker once they confirm. Nobody is coding against U1 yet, so a marked interface in the document is low risk.
