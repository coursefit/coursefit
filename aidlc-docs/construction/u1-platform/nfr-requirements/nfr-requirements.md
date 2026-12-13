# U1 Platform: NFR Requirements

Decisions Q1–Q15 are in `aidlc-docs/construction/plans/u1-platform-nfr-requirements-plan.md`. Functional rules (BR-…) are in `../functional-design/business-rules.md`. What Aditya needs for RDS is collected in [database-handoff.md](database-handoff.md).

Each requirement has an ID (U1-NFR-…) so NFR Design, Code Generation, and Build and Test can refer to it.

---

## 1. Load and scalability

| ID | Requirement | Source |
|---|---|---|
| U1-NFR-L1 | U1 is sized for the class demo: up to 25 active clients and up to 10 concurrent tool calls. | Q1 |
| U1-NFR-L2 | At most one database connection per Lambda instance. Reserved concurrency caps the instances: 10 for the MCP Lambda, 1 each for the roster-refresh, plan-cleanup, and migrate Lambdas. **The app never opens more than 13 connections**, plus 1–2 for operator commands. | Q1, Q2 |
| U1-NFR-L3 | Going past this load means raising reserved concurrency and the database connection limit together, or adding RDS Proxy (the upgrade path). No code change is needed: the app's connection settings are the same either way. | Q2 |
| U1-NFR-L4 | Table growth is bounded: at most 20 plans per client (BR-PL-2), idle plans deleted after 30 days, and rate-limit and failed-login rows deleted once their windows end (BR-RL-5, BR-AF-4). | FD |

## 2. Performance

| ID | Requirement | Source |
|---|---|---|
| U1-NFR-P1 | **Warm latency budget**: U1's total share of a tool call (authenticate, rate limit, ownership, load, save: about 5 round trips) is **at most 50 ms at p95**. | Q3, NFR-1.1 |
| U1-NFR-P2 | **Cold start budget**: opening the database connection, including the TLS handshake and certificate check, takes **at most 1 second**. Reading the database secret from Secrets Manager is outside this budget, and is done once per cold start. | Q3 |
| U1-NFR-P3 | The connection is opened on the instance's first invocation, inside the running event loop (changed from "during Lambda initialization" by NFR Design Q10), and reused by later invocations of the same instance. Before use, a connection that has been closed (for example, after the instance was frozen for a long time) is detected and reopened once. A second failure fails closed as `internal`. | Q2, SECURITY-15 |
| U1-NFR-P4 | Every statement that runs per request uses an index: `clients.key_hash`, the `plans` primary key, `(client_id, last_activity)`, and the counter primary keys (domain-entities.md, section 5). | Q3 |
| U1-NFR-P5 | `tool_latency_ms` is emitted for every tool call (BR-ERR, C11), so the budget can be checked in Build and Test and in the demo. | Q3 |

## 3. Timeouts

Database sessions come in three profiles. The 2-second statement budget belongs to the **request path** only. Jobs set their own explicit, longer limits.

| Setting | Request path (MCP Lambda, admin CLI) | Jobs (roster refresh, plan cleanup) | Migrations |
|---|---|---|---|
| Connect timeout | 5 s | 5 s | 5 s |
| Statement timeout | **2 s** | Set explicitly per job (T7, T8) | Set per migration (T6) |
| Lock wait timeout | 1 s | Set explicitly per job | Set per migration |
| Idle-in-transaction timeout | 5 s | Set explicitly per job | Set per migration |

| ID | Requirement | Source |
|---|---|---|
| U1-NFR-T1 | Connect timeout: 5 s for every session. | Q4 |
| U1-NFR-T2 | **Request path**: when the MCP Lambda (or the admin CLI) opens its connection, the session sets statement 2 s, lock wait 1 s, and idle in transaction 5 s. The request path never changes them. | Q4, change request 2026-12-12 |
| U1-NFR-T3 | The lock wait timeout of 1 s bounds the rate-limit row locks (BR-RL-4) and the per-client lock in `create` (BR-PL-2). | Q4 |
| U1-NFR-T4 | **Fail-safe default**: the `coursefit_app` role's defaults are the same short values as the request path. A session that forgets to set its profile gets the short limits, never unlimited ones. | Q4, change request |
| U1-NFR-T5 | Any timeout fails closed: the transaction rolls back and nothing is saved. On the request path the caller gets `internal`. A job reports failure, and the roster refresh keeps the previous snapshot (US-7.4). | Q4, NFR-3.2 |
| U1-NFR-T6 | The migrator role is exempt from the request-path limits. Each migration sets its own timeout. | Q4, Q8 |
| U1-NFR-T7 | **Job sessions** open through U1's job profile, which **requires** explicit statement, lock wait, and idle-in-transaction timeouts. It refuses zero (unlimited), and refuses any value at or above the job Lambda's own timeout, so the database gives up before Lambda kills the job mid-transaction. | change request |
| U1-NFR-T8 | **Plan cleanup** (U1's own job): statement 30 s, lock wait 5 s, idle in transaction 30 s. At most 500 plans exist (25 clients × 20), so a single delete is far below this. | change request, L1 |
| U1-NFR-T9 | **Roster refresh** (U2 C5, Aryan): the values are set in U2's NFR Requirements, because U2 has no Construction design yet. The only existing design is services.md S5: fetch at 1 request per second, map, then swap the snapshot atomically. U1 expects three things from U2. (1) **All Cornell fetches finish before the write transaction opens.** A transaction held open across 1-per-second fetches would sit idle for minutes, holding locks. (2) The snapshot write is one transaction with its own statement timeout. (3) The swap itself holds its locks only briefly, because request-path reads of the roster cache wait at most 1 s for a lock (T2). **Placeholder** until U2 decides: statement 120 s, lock wait 10 s, idle in transaction 30 s, in a Lambda with a 15-minute timeout (which also covers about 2 minutes of fetching per 100 subjects at 1 request per second). | change request, FR-7.3, FR-7.4 |

## 4. Availability and reliability

| ID | Requirement | Source |
|---|---|---|
| U1-NFR-A1 | Single-AZ RDS. No high availability or disaster recovery (the Resiliency Baseline is not enabled). | NFR-3.1 |
| U1-NFR-A2 | RDS automated backups are kept for **7 days**. **A deleted plan (by `end_plan` or the idle cleanup) can remain in backups for up to 7 days.** It can't be reached through CourseFit during that time. This qualifies US-6.4's "deleted immediately" (see the plan file, step 7). | Q15, NFR-3.1 |
| U1-NFR-A3 | If the database can't be reached, every tool fails closed with `internal`. Nothing is cached or written elsewhere. | SECURITY-15 |
| U1-NFR-A4 | A failure in logging or metrics never fails a request (BR-MET-1). | FD |

## 5. Security

| ID | Requirement | Source |
|---|---|---|
| U1-NFR-S1 | **TLS to RDS**: `sslmode=verify-full` with the AWS RDS certificate bundle shipped inside the Lambda bundle, and TLS 1.2 or later. RDS sets `rds.force_ssl=1`, so unencrypted connections are refused. | Q5, NFR-2.2, SECURITY-01 |
| U1-NFR-S2 | The RDS certificate bundle is pinned in the repository with its SHA-256 checksum, and the build checks it. | SECURITY-13 |
| U1-NFR-S3 | **Encryption at rest**: RDS storage, automated backups, and snapshots are encrypted with the AWS-managed KMS key `aws/rds`. | Q6, NFR-2.2, SECURITY-01 |
| U1-NFR-S4 | **Two database roles**. `coursefit_app` has only `SELECT`, `INSERT`, `UPDATE`, and `DELETE` on the tables it uses, and can't create, alter, or drop anything. `coursefit_migrator` owns the schema and runs migrations. Neither is the RDS master user, which is used only to create these roles. | Q7, SECURITY-06 |
| U1-NFR-S5 | Each role's password is in its own Secrets Manager secret. The MCP and job Lambdas can read only the app secret, and only the migrate Lambda can read the migrator secret. No password appears in code, IaC, environment variables, or logs. | Q7, NFR-2.3, SECURITY-12 |
| U1-NFR-S6 | Every SQL statement uses server-side parameter binding. No SQL text is built from input. | Q9, NFR-2.5, SECURITY-05 |
| U1-NFR-S7 | API keys are generated from the operating system's random source and hashed with SHA-256 (BR-KEY-1, BR-KEY-2). Nothing about keys is logged (BR-LOG-3). | FD, NFR-2.3 |
| U1-NFR-S8 | Logs and metrics never contain keys, key hashes, labels, source addresses, request bodies, busy blocks, or student text (BR-LOG-1 to BR-LOG-4). Metric lines carry only allow-listed names and dimensions (BR-MET-1). | NFR-2.7, SECURITY-03 |
| U1-NFR-S9 | The `auth_failure` and `authz_denied` metrics are emitted so U6 can alarm on them. Log retention of at least 90 days is set in U6. | NFR-2.8, SECURITY-14 |
| U1-NFR-S10 | New runtime dependencies (psycopg and boto3; `psycopg_pool` was dropped in NFR Design Q1) are pinned through `uv.lock` and scanned by pip-audit in CI. | SECURITY-10 |

## 6. Migrations

| ID | Requirement | Source |
|---|---|---|
| U1-NFR-M1 | Migrations run as their own deploy step, through a `migrate` entry point with the migrator credentials, **before** the new app code takes traffic. The app never migrates at cold start. | Q8 |
| U1-NFR-M2 | Every migration is backward compatible with the app version currently running: add first, remove in a later release. | Q8 |
| U1-NFR-M3 | Applying migrations is idempotent: running `migrate` again with nothing pending changes nothing. Each migration runs in its own transaction and is recorded in `schema_migrations`. | Q10 |
| U1-NFR-M4 | The first migration also grants `coursefit_app` its table rights (U1-NFR-S4). | Q7 |

## 7. Testability

| ID | Requirement | Source |
|---|---|---|
| U1-NFR-Q1 | Database tests run against a real, disposable PostgreSQL 17 (testcontainers), the same major version as RDS, locally and in CI. Every migration is applied from empty at the start of the test session (unit-of-work.md: "migrations apply to a disposable Postgres"). | Q11, Q13 |
| U1-NFR-Q2 | The test database uses the same two roles as production, so a test fails if the app needs a right it shouldn't have. | Q7 |
| U1-NFR-Q3 | Hypothesis (PBT-09). Database-backed properties (P1, P2, P5, P6, P7) run 25 examples in `dev` and 50 in `ci`. The concurrent property P2c runs 10. Pure properties (P3, P4, P8, and the pure parts of P1 and P2) use U0's profile counts. | Q14 |
| U1-NFR-Q4 | Failing seeds are printed and replayable, as in U0 (PBT-08). | Q14 |
| U1-NFR-Q5 | `InMemoryPlanRepository` passes the same ownership and versioning tests as the Postgres repository (P5, P6), so other units' tests that use it can be trusted. | FD |

## 8. Items for NFR Design

| ID | Item | Source |
|---|---|---|
| U1-NFR-D1 | **The async pool across Lambda freezes.** Between invocations Lambda freezes the instance. Its connection can be closed by the server or the network while frozen, and the pool's background tasks (health checks, reconnect timers) don't run. NFR Design decides how the pool is configured so that nothing depends on background work while frozen (for example, no background maintenance and a check on checkout), and how a dead connection is detected and replaced on the next invocation (U1-NFR-P3). **Resolved in NFR Design**: no pool; a single connection holder checked once per invocation (Q1, Q2). | user request 2026-12-12 |
| U1-NFR-D2 | **The event loop.** The Lambda handler is synchronous and the MCP server and U1 interfaces are async. NFR Design decides whether one event loop is created per instance and reused across invocations (so the pool and its connection stay bound to the same loop), or one per invocation (which would force a new connection each time and break the cold-start budget). It also decides how this fits with how U6 runs FastMCP inside the handler, agreed with Uday. **Resolved in NFR Design**: U1 opens lazily on the running loop and reconnects if the loop changes (Q10); one loop per instance is to be confirmed by Uday (T-3). | user request 2026-12-12 |
| U1-NFR-D3 | **The session profiles API** (T2, T4, T7): how a caller opens a request, job, or migration session, used by U2's refresher and U6's job entry points. Any new interface goes into `component-methods.md` (Team Standing Rule 2). | change request |

