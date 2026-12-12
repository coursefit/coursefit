# U1 Platform: NFR Requirements Plan

**Unit**: U1 Platform (`packages/coursefit-platform`)
**Owner**: Saksham Diwan
**Reviewers**: Aditya Mahesh Chandak (database handoff: he provisions RDS in U6 Infrastructure Design), Uday Tyagi (U5 and U6 depend on U1's latency and error behavior)
**Depth**: Standard, kept short for the Dec 16 deadline.

## Inputs
- `aidlc-docs/construction/u1-platform/functional-design/` (approved 2026-12-12): domain entities, business rules, business logic model
- `aidlc-docs/inception/requirements/requirements.md`: NFR-1.1 (60-second shortlist), NFR-2.2 (encryption), NFR-2.3 (keys and secrets), NFR-2.7 (logging), NFR-2.8 (rate limits and alerts), NFR-2.10 (supply chain), NFR-2.11 (network), NFR-3.1 (no HA or DR, single AZ, standard backups), NFR-4.x (testing); risk R3 (Lambda and Postgres pooling)
- `aidlc-docs/construction/u0-contracts/nfr-requirements/tech-stack-decisions.md` (Python 3.12, Pydantic v2, uv, pytest, Hypothesis profiles, Ruff, mypy, pip-audit, CI)
- `unit-of-work.md`, Owner Assignments: "Before the U6 Infrastructure Design stage, Saksham gives Aditya the database requirements: the Postgres version and extensions, the expected connection count and pooling approach (RDS Proxy or equivalent, R3), how and when migrations run at deploy, and the secrets the app reads."
- Extensions: Security Baseline (enabled) and Property-Based Testing in Partial mode (PBT-09 framework; PBT-08 reproducibility)

## Plan Steps
- [x] 1. Analyze the approved functional design and the inputs above
- [x] 2. Collect answers to the questions below, each as a letter plus a reason (Team Standing Rule 3)
- [x] 3. Resolve any ambiguous or contradictory answers with follow-up questions (none needed: all 15 answers are clear and consistent)
- [x] 4. Write `nfr-requirements.md`: load assumptions, the latency budget, timeouts, availability, security (encryption at rest, TLS, credentials, least-privilege database roles), reliability, and testability requirements, each traced to a requirement or Security Baseline rule
- [x] 5. Write `tech-stack-decisions.md`: the Postgres driver, migrations, logging and metrics, the test database, and the rejected alternatives
- [x] 6. Write `database-handoff.md` for Aditya (U6 Infrastructure Design): **connection pooling and connection count, the latency budget, encryption at rest, TLS**, plus the Postgres version and extensions, database roles and the secrets the app reads, how and when migrations run, backups, and network access
- [x] 7. Check whether any decision changes `requirements.md`, `stories.md`, or `component-methods.md`, and propose the edits (Team Standing Rules 1 and 2)
- [x] 8. Check the artifacts against the Security Baseline and PBT rules, then present the completion message

---

# Questions

Answer each question with a **letter plus a reason**. **(Recommended)** marks the option that best fits the design and the deadline. If none fits, choose the last option and describe your preference.

## Question 1
What load should U1 be sized for? This sets the connection count Aditya provisions for.

A) The class demo: up to 25 active clients and up to 10 concurrent tool calls. The MCP Lambda gets a reserved concurrency of 10, and each job Lambda gets 1, so at most 12 database connections are ever open. (Recommended)

B) A wider pilot: up to 200 clients and 50 concurrent calls

C) Other (please describe after [Answer]: tag below)

[Answer]: A: The demo needs at most about 25 clients and 10 concurrent calls. A cap of 12 connections is easy to provision and test.

## Question 2
How should Lambda connect to Postgres (risk R3)? Each Lambda instance handles one request at a time.

A) No RDS Proxy. Each Lambda instance opens one connection when it starts and reuses it across invocations. Reserved concurrency (Q1) caps the total below the database's connection limit. It costs nothing extra, and RDS Proxy stays the upgrade path if load grows. (Recommended)

B) RDS Proxy in front of the database, with one connection per Lambda instance to the proxy. It absorbs connection storms and reconnects after a database restart, but it costs about $20 a month or more even when idle, and it's one more piece to set up before the Dec 14 go/no-go.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: One reused connection per Lambda instance, capped by reserved concurrency, costs nothing and is one less piece to set up before the Dec 14 go/no-go. RDS Proxy stays as an upgrade if load grows.

## Question 3
What latency budget should U1 meet? The 60-second shortlist target (NFR-1.1) is dominated by model calls. U1 adds about 5 database round trips per tool call: authenticate, rate limit, ownership, load, and save.

A) U1's share of a warm tool call: p95 at most 50 ms in total. Opening the database connection on a cold start: at most 1 second, including TLS. (Recommended)

B) A looser budget: p95 at most 200 ms warm, and 3 seconds on a cold start

C) No explicit budget for U1. Measure it only as part of the end-to-end 60 seconds.

D) Other (please describe after [Answer]: tag below)

[Answer]: A: Five small queries in one region should fit in 50 ms at p95. The model calls take most of the 60 seconds, so a tight budget for U1 keeps it from adding to that.

## Question 4
What database timeouts should U1 set, so a stuck query or a lock wait fails fast instead of holding the request until the Lambda times out?

A) Connect timeout 5 s, statement timeout 2 s, lock wait timeout 1 s (this bounds the rate-limit row locks from BR-RL-4), and idle-in-transaction timeout 5 s. Each one fails closed as `internal`. (Recommended)

B) Use the Postgres defaults (no statement or lock timeouts) and rely on the Lambda timeout

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Fail-fast timeouts stop a stuck query or lock wait from holding a request until Lambda times out. The 1-second lock wait bounds the rate-limit locks from BR-RL-4.

## Question 5
How should the connection to RDS use TLS (NFR-2.2: TLS 1.2+ on every hop, including RDS; SECURITY-01)?

A) Verify the server: `sslmode=verify-full` with the AWS RDS certificate bundle shipped in the Lambda bundle, and the RDS parameter `rds.force_ssl=1` so the database refuses unencrypted connections. (Recommended)

B) Encrypt without verifying the server's certificate (`sslmode=require`), plus `rds.force_ssl=1`

C) Other (please describe after [Answer]: tag below)

[Answer]: A: sslmode=require encrypts without checking who answered, so it doesn't stop impersonation. verify-full plus rds.force_ssl=1 meets NFR-2.2 for a small extra step in the bundle.

## Question 6
Which KMS key should encrypt RDS storage at rest (NFR-2.2, SECURITY-01)? Automated backups and snapshots use the same key.

A) The AWS-managed key for RDS (`aws/rds`). Encrypted at rest with nothing to manage. (Recommended)

B) A customer-managed KMS key, with its own key policy and rotation set by the team

C) Other (please describe after [Answer]: tag below)

[Answer]: A: The AWS-managed key encrypts storage and backups, which satisfies NFR-2.2 without a key policy to manage. The team has no need for a customer-managed key.

## Question 7
How should the app authenticate to Postgres, and with what privileges (NFR-2.3, SECURITY-06, SECURITY-12)?

A) Two database roles, each with a password in its own Secrets Manager secret. `coursefit_app` can only select, insert, update, and delete on U1's tables (and later U2's cache tables). `coursefit_migrator` owns the schema and runs migrations. The Lambdas read only the app secret, once per cold start. (Recommended)

B) IAM database authentication: no stored password, with a short-lived token generated per connection. Same two-role split.

C) One role with full rights on the database, password in Secrets Manager

D) Other (please describe after [Answer]: tag below)

[Answer]: A: Two roles limit damage if the app is compromised, because the app can't change the schema. IAM authentication is stronger but adds token handling that we don't have time to test.

## Question 8
When and how should migrations run at deploy?

A) As a separate step in the deploy: a `migrate` entry point (a one-off Lambda invocation in AWS, or a CLI command locally) applies pending migrations with the migrator credentials, before the new app code takes traffic. The app never migrates at cold start. Migrations must be backward compatible with the previous app version (add first, remove later). (Recommended)

B) The MCP Lambda applies pending migrations on cold start, guarded by a database lock

C) Other (please describe after [Answer]: tag below)

[Answer]: A: A separate migration step means the app never needs schema-changing rights, and two cold starts can't race on a migration. Backward-compatible migrations keep rollouts safe.

## Question 9
Which Postgres driver should U1 use?

A) psycopg 3, with async support, server-side parameter binding, and its `psycopg_pool` package. It also works synchronously, which suits the admin CLI (U7). (Recommended)

B) asyncpg: fast and async only. The CLI would need an async wrapper.

C) SQLAlchemy (async) on top of a driver. Adds an ORM layer the design doesn't need, since U1 writes a few hand-written, parameterized statements.

D) Other (please describe after [Answer]: tag below)

[Answer]: A: psycopg 3 binds parameters on the server (BR rule for SQL), supports async, and also works synchronously for the admin CLI.

## Question 10
Which migration tool?

A) Plain numbered SQL files (`0001_clients.sql`, ...) applied in order by a small runner in `coursefit_platform.db`, which records applied versions in a `schema_migrations` table. No new dependency. (Recommended)

B) Alembic: a common tool, but it brings in SQLAlchemy, which nothing else uses

C) yoyo-migrations: a small SQL-file tool, as an extra dependency

D) Other (please describe after [Answer]: tag below)

[Answer]: A: Plain SQL files and a small runner add no dependency, and they're easy to read in review. Alembic would pull in SQLAlchemy, which nothing else uses.

## Question 11
Which Postgres version should RDS and the test database use? The test database must match production.

A) PostgreSQL 17, the newest major version on RDS, with the longest support window (SECURITY-09, current versions). No extensions are needed: UUIDs are generated in the app. (Recommended)

B) PostgreSQL 16

C) Other (please describe after [Answer]: tag below)

[Answer]: A: PostgreSQL 17 is current, with the longest support window, and the test database matches production.

## Question 12
How should logs and metrics be written (C11)?

A) The standard `logging` module with U1's own JSON formatter and allow-list filter, and metrics written as CloudWatch Embedded Metric Format (EMF) lines in the same log stream. No new dependency, no CloudWatch API calls, and no IAM permission or VPC endpoint for metrics. (Recommended)

B) AWS Lambda Powertools (Logger and Metrics), with U1's allow-list filter added on top. Ready-made EMF support, but a larger dependency, and its default fields would need to be checked against the allow-list.

C) structlog for logging, plus the CloudWatch `PutMetricData` API for metrics (needs IAM and a VPC endpoint or NAT)

D) Other (please describe after [Answer]: tag below)

[Answer]: A: EMF lines in the same log stream need no CloudWatch API calls, no IAM permission and no VPC endpoint, and there's no new dependency.

## Question 13
What should the disposable test database be (unit-of-work.md: "migrations apply to a disposable Postgres")?

A) testcontainers-python, starting a `postgres:17` container once per test session, both locally and in GitHub Actions (which has Docker). Each test runs in a fresh schema or truncated tables. (Recommended)

B) A `docker compose` Postgres service that developers start by hand, and a service container in CI

C) Other (please describe after [Answer]: tag below)

[Answer]: A: testcontainers gives every test run a real, disposable Postgres of the same version as production, locally and in CI.

## Question 14
How many Hypothesis examples should the database-backed properties run (P1, P2, P2c, P5, P6, P7)? The pure properties use U0's `dev` and `ci` profiles.

A) Database-backed properties use a smaller example count (25 in `dev`, 50 in `ci`), and the concurrent property P2c uses 10, because each example hits Postgres. Pure properties keep U0's profile counts. Seeds are printed and replayable as in U0 (PBT-08). (Recommended)

B) The same example counts everywhere

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Each database-backed example hits Postgres, so a smaller count keeps tests fast. Seeds stay replayable, as in U0.

## Question 15
How long should RDS keep automated backups? A deleted plan (`end_plan` or the idle cleanup) stays in backups until they expire. HA and DR are out of scope (NFR-3.1).

A) 7 days, the RDS default ("standard RDS automated backups" in NFR-3.1). The design documents state that deleted plans can remain in backups for up to 7 days. (Recommended)

B) 1 day: deleted plans linger for at most a day, with less room to recover from a mistake

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Seven days is the standard setting that NFR-3.1 describes. The documents must say deleted plans can remain in backups for up to 7 days, which qualifies US-6.4's "immediately".

---

# Step 7: Impact on Inception documents (Team Standing Rules 1 and 2)

**Status (Q16 answered A)**: I-11 applied to `component-methods.md` and `components.md` (C12); I-10 added to `inception-carry-back-plan.md` as row 15.

| # | Decision | Document and proposed edit |
|---|---|---|
| I-10 | Deleted plans can remain in automated backups for up to 7 days (Q15, U1-NFR-A2) | **`requirements.md` FR-1.4**: add "Deleted sessions are no longer reachable at once, but can remain in encrypted automated backups for up to 7 days." **`stories.md` US-6.4**: add the same note under the criterion. |
| I-11 | Migrations run as their own Lambda entry point before new code takes traffic (Q8, U1-NFR-M1) | **`component-methods.md` C12**: add `def migrate_handler(event, context) -> dict  # applies pending migrations; {"applied": [versions]}`. **`components.md` C12**: add "Apply database migrations at deploy" to its responsibilities. |
| — | Encryption, TLS, roles, and secrets (Q5–Q7) | `requirements.md` NFR-2.2, 2.3, 2.11: consistent, no change |

## Question 16
How should these edits be applied?

A) The same way as Question 18 in the U1 Functional Design plan: apply the interface edit (I-11) to `component-methods.md` and `components.md` now, because Uday writes the job entry points and Aditya wires the deploy. Add the requirement and story edit (I-10) to `inception-carry-back-plan.md`. (Recommended)

B) Apply both now

C) Add both to `inception-carry-back-plan.md`

D) Other (please describe after [Answer]: tag below)

[Answer]: A: apply the interface edit (I-11, the migrate_handler entry in component-methods.md and components.md) now, because Uday writes the job entry points and Aditya wires the deploy around it. Put the requirement and story note (I-10, deleted plans remaining in backups up to 7 days) into the carry-back plan, to be reviewed with the other changes.
