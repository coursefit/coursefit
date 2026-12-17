# U1 Platform: NFR Design Patterns

This document shows how U1 meets its approved NFR requirements (`../nfr-requirements/nfr-requirements.md`, IDs U1-NFR-…). Decisions Q1–Q10 are in `aidlc-docs/construction/plans/u1-platform-nfr-design-plan.md`. The components named here are described in [logical-components.md](logical-components.md).

Items that teammates still need to confirm (T-1 to T-4 in the plan) are marked **[confirm: …]**.

---

## 1. Connection lifecycle across Lambda freezes (D1; Q1, Q2, Q6, Q10)

**Pattern: a single connection holder with no background work, checked once per invocation.**

Each Lambda instance serves one request at a time. So U1 keeps exactly one `AsyncConnection` in a `Database` holder and **no pool** (Q1). Nothing in U1 runs in the background, so freezing the instance can't interrupt anything, and nothing fires on thaw.

```text
Platform.begin_invocation()         # U6 calls this first in every invocation, inside the running loop
  └─ Database.ensure_ready()
       1. loop = the running event loop
       2. if a connection exists but was opened on a different loop:          (Q10)
              drop it without awaiting it (its socket closes), log db_loop_changed (warning)
       3. if no connection, or it is closed:  connect()
          else: run "SELECT 1" with a 1-second client-side limit             (Q2)
                on error or timeout: drop it, connect() once
       4. connect() failure → raise; error_boundary returns internal          (U1-NFR-A3, T5)

connect()
  - credentials from SecretsProvider (read once per instance)                 (Q6)
  - TLS: sslmode=verify-full, sslrootcert = the packaged RDS bundle           (U1-NFR-S1)
  - connect_timeout = 5 s                                                     (U1-NFR-T1)
  - autocommit = on                                                          (Q4)
  - request-path limits as startup options:
        statement_timeout 2 s, lock_timeout 1 s,
        idle_in_transaction_session_timeout 5 s                               (U1-NFR-T2)
  - TCP keepalives on, so a connection broken during a long freeze is
    noticed by the operating system rather than hanging
  - authentication failure (SQLSTATE 28P01): read the secret again once,
    then retry connect once (a rotated password)                             (Q6)
```

**Rules**
- **The first connect happens on the first invocation, not at import** (Q10). It runs inside the loop that will use it. The cold-start budget (U1-NFR-P2, at most 1 s) applies to this first connect.
- **A statement is never retried once sent** (Q2). The only retry is reconnecting before any request work. If a statement fails because the connection dropped, the call fails with `internal`, and the holder marks the connection closed so the next invocation reconnects.
- The 1-second client-side limit on the check is needed because a connection broken during a freeze can hang on the network instead of failing. The server-side `statement_timeout` can't help when the server never receives the query.

## 2. The event loop (D2; Q10) **[confirmed by Uday 2026-12-15, U6 NFR Requirements Q1: one loop per instance, kept by U6's own adapter]**

U1 doesn't create or own a loop. It opens its connection on whatever loop is running at the first invocation and checks for a loop change on every invocation.

| What U6's handler does | Cost per warm invocation | Meets U1-NFR-P1 (50 ms)? |
|---|---|---|
| **One loop per instance**, reused across invocations | One `SELECT 1` (about 1 ms) | Yes |
| A new loop per invocation (for example `asyncio.run` each time) | A full reconnect with TLS on every call (up to 1 s), plus a `db_loop_changed` warning | **No** |

**What U1 needs from U6**: the handler keeps one event loop per Lambda instance and runs every invocation on it, including FastMCP's request handling, and calls `await platform.begin_invocation()` first in each one. If the FastMCP adapter Uday chooses creates a loop per invocation, the warnings make it visible in the logs, and the cost shows up in `tool_latency_ms`.

## 3. Transactions and session profiles (D3; Q3, Q4, Q5) **[confirm: Uday, T-4; Aryan, T-2]**

**Autocommit with explicit transaction blocks** (Q4). A single statement commits by itself. Every multi-statement unit runs inside `async with db.transaction():`, which commits on success and rolls back on any exception, including cancellation. A forgotten commit can't leave a transaction open.

**Read committed** (Q5). Concurrency is handled by the mechanisms in the functional design: the version check in `save`'s `WHERE` clause (BR-PL-4), insert-first row locks in a fixed order for rate limits (BR-RL-4), and a client-row lock in `create` (BR-PL-2). A deadlock (`40P01`) or serialization failure (`40001`) fails closed as `internal`, without retry.

**Session profiles**:

| Profile | How it's set | Who uses it |
|---|---|---|
| Request | Startup options at connect (section 1). Nothing else to do. | MCP Lambda, admin commands |
| Fail-safe | The `coursefit_app` role's defaults: the same short values (U1-NFR-T4) | Any session that doesn't set its own |
| Job | Per transaction: `async with db.transaction(timeouts=JobTimeouts(...), deadline=remaining):` | Roster refresh (U2), plan cleanup (U1) |
| Migration | The migrator role's own settings, plus per-migration limits (U1-NFR-T6) | `run_migrations` |

**Job transactions** (Q3):
```text
db.transaction(timeouts: JobTimeouts, deadline: timedelta)
  1. JobTimeouts validation (U1-NFR-T7):
       each of statement, lock, idle_in_transaction > 0
       statement and idle_in_transaction < deadline (the Lambda's remaining time);
       lock isn't compared, because it only bounds a wait inside a statement
       otherwise raise ValueError before touching the database
  2. BEGIN
  3. SELECT set_config('statement_timeout', $1, true),
            set_config('lock_timeout', $2, true),
            set_config('idle_in_transaction_session_timeout', $3, true)      # one round trip
  4. run the body; COMMIT on success, ROLLBACK on error
```
- `set_config(..., true)` is the parameterized form of `SET LOCAL`. Plain `SET` can't take bound parameters, and U1 never builds SQL from values (U1-NFR-S6). The settings end with the transaction, so they can't leak into the job's next statement.
- The job passes `deadline` from the Lambda context's remaining time. The values for the roster refresh come from U2's NFR Requirements. The placeholders are in U1-NFR-T9. **[confirm: Aryan, T-1]**
- Plan cleanup uses statement 30 s, lock wait 5 s, and idle in transaction 30 s (U1-NFR-T8).

## 4. Latency budget per tool call (U1-NFR-P1, P4)

Round trips to the database for a warm call in the same region (about 1 ms each):

| Step | Round trips | Notes |
|---|---|---|
| Connection check | 1 | Section 1 |
| Failed-login check (only when a source address is known) | 1 | BR-AF-3, a plain read |
| `authenticate` | 1 | Indexed lookup on `key_hash` |
| `check_rate_limit` | 6 | BEGIN; delete ended windows; one multi-row `INSERT … ON CONFLICT DO NOTHING` for all buckets; one `SELECT … FOR UPDATE … ORDER BY bucket`; one `UPDATE` for all buckets; COMMIT |
| `require_plan_owner` | 1 (2 if not owned) | BR-OWN-4 |
| Service `get`, then `save` | 2 | |
| **Total** | **about 12** | About 12–15 ms, well within 50 ms at p95 |

- The rate-limit inserts list buckets in the fixed order, and the `FOR UPDATE` read sorts by bucket, so locks are always taken in the same order (BR-RL-4).
- psycopg's automatic statement preparation stays on, because the connection is direct.

## 5. Failure handling

| Failure | Detected by | Result | Plan changed? |
|---|---|---|---|
| Connection dead after a freeze | Check in `ensure_ready` | Reconnect once, then continue | No |
| Reconnect fails | `connect()` | `internal` | No |
| Password rotated | SQLSTATE `28P01` on connect | Read the secret again, retry connect once, otherwise `internal` | No |
| Connection drops mid-statement | psycopg `OperationalError` | `internal`; connection marked closed; **no retry** | No: the transaction rolls back |
| Statement timeout (`57014`) or lock timeout (`55P03`) | Postgres | `internal` (U1-NFR-T5) | No |
| Deadlock (`40P01`) or serialization failure (`40001`) | Postgres | `internal`, no retry (Q5) | No |
| Version conflict | `save` (BR-PL-5) | `invalid_input`, "please try again" | No |
| Invalid stored plan JSON | `get` (BR-PL-8) | `internal`, `stored_plan_invalid` logged | No |
| Job timeout values invalid | `JobTimeouts` | `ValueError` before any database work; the job fails | No |

All of these go through `error_boundary` (BR-ERR-1). Database errors aren't registered, so they map to `internal` with the fixed message.

**Not used**: queues, caches, and circuit breakers. The timeouts already make every database failure fast and closed. At this load (U1-NFR-L1), a circuit breaker would only hide the first failures. HA is out of scope (NFR-3.1).

## 6. Secrets (Q6, Q7)

- `SecretsProvider` reads the secret named by `COURSEFIT_DB_SECRET_ARN` (the migrate Lambda: `COURSEFIT_MIGRATOR_SECRET_ARN`) with **boto3**, which is pinned in `uv.lock` and bundled (Q7).
- The secret is read once per instance, at the first connect, and kept in memory. It's read once more only after an authentication failure (Q6).
- The password is held in a masked type, so it can't appear in `repr`, logs, or exception text. Connection errors are logged by type and SQLSTATE only (BR-LOG-4).
- The boto3 client is created once per instance and reused.

## 7. Logging and metrics (Q8)

- **`configure_logging()`** runs once per instance. It **removes any handler already on the root logger**, because the Lambda Python runtime installs its own and that one would write unfiltered lines. It then installs one handler with U1's JSON formatter and the allow-list filter (BR-LOG-1, BR-LOG-2).
- Because the filter is on the root handler, **every library's log lines pass through it** (Q8). A third-party line keeps only the allowed fields: `timestamp`, `level`, `component` (the logger name, if it's a plain dotted identifier up to 64 characters), `event` = `library_log`, and `dropped_fields`. Its message is always dropped.
- The loggers `psycopg`, `boto3`, `botocore`, `urllib3`, `s3transfer`, `httpx`, `httpcore`, and `testcontainers` are set to `WARNING`.
- **Log lines go to standard error, and standard output carries only EMF metric lines** *(Code Generation, 2026-12-12)*. Both reach CloudWatch Logs in Lambda; keeping them apart means a test can check that standard output holds nothing but metrics.
- **Metrics** are written by `emit_metric` straight to standard output as EMF JSON lines, not through the logging system. The allow-list filter therefore doesn't strip EMF's `_aws` block. Each metric line is built only from the fixed metric names and dimensions (BR-MET-1), and that's what keeps it safe.

## 8. Security patterns (summary)

| Concern | Pattern | Requirement |
|---|---|---|
| TLS to RDS | `verify-full` with the packaged bundle, located through `importlib.resources`. A CI test checks the bundle's SHA-256 against the pinned value. | U1-NFR-S1, S2 |
| SQL injection | Server-side binding for every value, including the job timeouts through `set_config`. The request-path startup options are built only from constants. | U1-NFR-S6 |
| Least privilege | Tests connect as `coursefit_app` after migrating as `coursefit_migrator`, so a missing grant fails the tests | U1-NFR-S4, Q2 |
| Secrets | Read once, masked, never logged | U1-NFR-S5 |
| Logs | Root-level allow-list; library messages dropped | U1-NFR-S8 |
| Fail closed | Section 5 | U1-NFR-T5, A3 |

## 9. Scalability path

The design matches U1-NFR-L2 (at most one connection per instance). If load grows past U1-NFR-L1:
- Raise reserved concurrency and the database's connection limit together. No code change.
- **Or add RDS Proxy.** Two things to review then: turn off psycopg's automatic preparation (`prepare_threshold=None`), because prepared statements pin proxy connections; and rely on the role defaults (U1-NFR-T4) instead of startup options, which the proxy may not pass through. The job `set_config(..., true)` calls stay inside a transaction, so they work with the proxy.

## 10. Tests for these patterns

| Test | What it proves |
|---|---|
| Kill the session from the server side (`pg_terminate_backend`), then run an invocation | The check notices the dead connection, reconnects once, and the call succeeds (D1) |
| Run two invocations with `asyncio.run` (two loops) | The second reconnects and logs `db_loop_changed`, and both succeed (D2, Q10) |
| Run a job transaction, then read `statement_timeout` in the next statement | The value is back to 2 s, so `SET LOCAL` didn't leak (Q3) |
| **P9 (Hypothesis, pure)**: for any timeout values and deadline, `JobTimeouts` accepts exactly those with every value positive and the statement and idle limits below the deadline | The T7 refusal rules hold (PBT-03) |
| A statement longer than 2 s on the request path | Fails with `internal`, and nothing is saved (U1-NFR-T5) |
| A `psycopg` logger writes a message containing a password-shaped string | The output line has no message and no password (Q8) |
| Wrong password, then the right one in the secret | One re-read and a successful retry (Q6) |
| Migrate as `coursefit_migrator`, then run the U1 test suite as `coursefit_app` | The grants are sufficient and no more (U1-NFR-Q2) |
