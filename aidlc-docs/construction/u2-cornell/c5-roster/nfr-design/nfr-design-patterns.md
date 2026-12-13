# U2 C5 Roster Data: NFR Design Patterns

Decisions are in `aidlc-docs/construction/plans/u2-cornell-c5-roster-nfr-design-plan.md` (all A, with reasons, 2026-12-13). Requirement IDs (NFR-C5-…) are from `../nfr-requirements/nfr-requirements.md`; rule IDs (BR-C5-…) are from `../functional-design/business-rules.md`.

## 1. Resilience

### 1.1 Request retries, within the rate limit (NFR-C5-H2, BR-C5-RL-1, RL-3)
- `RosterClient` sends every attempt through one `RateLimiter`, an async lock plus a monotonic timestamp. Each attempt waits until at least 1.0 s has passed since the previous attempt started.
- It retries up to 2 more times, with 2 s and 4 s backoff, on a timeout, a connection error, a 5xx response, or `status != "success"`. A 4xx response, other than 429, fails at once: retrying won't fix a bad request. A 429 is treated like a 5xx.
- The backoff sleep and the rate-limit wait overlap. The next attempt starts at whichever is later.

### 1.2 Early stop when Cornell is down (Q1)
- The refresher counts **consecutive** failed subjects. At **5 in a row** it stops starting requests, records `failure="cornell_unavailable"`, and ends as `failed_kept_previous` without writing anything.
- One success resets the count, so scattered failures still go through the 10% rule (BR-C5-RF-4) and carry forward (BR-C5-RF-5).

### 1.3 Fetch cutoff and deadline (NFR-C5-J2, J3)
- The refresher gets `deadline` (the Lambda's remaining time) and records its start time. It starts no new request after **7 minutes**, and an unfinished fetch then fails the refresh cleanly.
- Before opening the swap transaction, it checks that the remaining deadline covers the swap's 60 s statement limit plus a margin, using U1's `JobTimeouts.check_deadline`. If not, it fails without writing.

### 1.4 Schedule and job retries (Q2; for Aditya, U6 infrastructure)
- An EventBridge schedule runs the refresh at **05:13 and 17:13 America/New_York**, off the hour.
- Lambda's **asynchronous retries are off** (maximum retry attempts 0) and the maximum event age is short, so a failed run is retried only by the next scheduled run, 12 hours later, inside the 36-hour alarm (NFR-C5-M3).

### 1.5 Fail closed
- A failed refresh writes nothing (BR-C5-RF-4). A failed swap rolls back (BR-C5-SW-3). In both cases the previous snapshot stays live.
- A database error on the request path surfaces as U1's generic error. It never falls back to Cornell (BR-C5-RL-4).

## 2. Performance

### 2.1 Per-instance read cache (NFR-C5-P1, P2; Q3)
- `PostgresRosterRepository` holds one entry per term: `(snapshot_id, courses: tuple[Course, ...], indexes)`.
- **On every read**, it runs `SELECT snapshot_id FROM roster_active WHERE term = %s`, a single-row primary-key lookup. If the ID matches the cache, it serves from memory.
- **On a miss, it loads lazily** (Q3), on the first read on a new instance: it runs `SELECT data FROM roster_course WHERE snapshot_id = %s`, validates every row through U0 `Course` (BR-C5-RD-2), and builds the in-memory indexes:
  - by course ID
  - by own listing key
  - by linked listing key, for `resolve_cross_listing` and `linked_listings`
- After a load, only the pointer query remains: warm reads take ≤ 50 ms, and single lookups are dictionary lookups.
- **Request-path budget**: the cold load runs under U1's 2 s statement timeout for the request profile. The query is one scan of about 4,000 rows. If a cold load measures close to 2 s in Code Generation, the fallback is to load in pages by subject. This is recorded for Code Generation to verify.
- No module-level state: the cache belongs to the repository instance, which U6 builds once per Lambda instance. Snapshot rows never change, so a cached snapshot can't go stale. A new snapshot ID replaces the entry.

### 2.2 Bulk write with COPY (Q4; NFR-C5-J3)
- New rows go in with `COPY roster_course (snapshot_id, course_id, subject, catalog_number, listing_keys, data) FROM STDIN`, as a single statement.
- **This needs a small new U1 method**: `await db.copy_rows(table: str, columns: Sequence[str], rows: Iterable[Sequence[object]]) -> int`. It runs inside the current transaction, uses identifiers quoted by `psycopg.sql`, and keeps row values as data. **Saksham to confirm (U1 owner).** If the method isn't accepted, the fallback is `executemany` in batches of 500 inside the same transaction, which is slower but still within 60 s for about 4,000 rows.
- Carried-forward subjects use one `INSERT INTO roster_course SELECT %(new)s, course_id, ... FROM roster_course WHERE snapshot_id = %(prev)s AND subject = ANY(%(failed)s)`.
- The swap order inside the one transaction:
  1. `INSERT roster_snapshot`
  2. `COPY` the new rows
  3. `INSERT ... SELECT` the carried-forward rows
  4. `UPDATE roster_active` (the only write readers contend with)
  5. `DELETE` snapshots older than the previous one

## 3. Security

### 3.1 Response limits (Q5; SECURITY-05, SECURITY-11)
- Responses are read as a stream and aborted past **20 MB** (`subject_failed: too_large`). A subject with more than **2,000 classes** fails as `too_many_classes`.
- Only the fields the raw models declare are kept (`extra="ignore"`). Text is cleaned and length-capped (BR-C5-MP-7). Roster text is never evaluated, rendered, or used to build SQL.

### 3.2 Transport and identity (NFR-C5-H1, H3, H4)
- TLS verification is always on. Requests go to one host and two paths only. The User-Agent is generic, with no credentials (the API needs none).
- **Egress (for Aditya)**: the refresh Lambda sits in the VPC to reach RDS, so it needs NAT egress to `classes.cornell.edu` (risk R3). The MCP Lambda never calls Cornell and needs no Cornell egress.

### 3.3 SQL and logs
- All SQL uses bound parameters. `copy_rows` quotes identifiers with `psycopg.sql` and sends values as COPY data (SECURITY-05).
- Logs and metrics carry event names, counts, subject codes, and reason codes only (NFR-C5-M4, U1 BR-LOG-1 and BR-LOG-3).

## 4. Concurrency: the one-refresh lock (Q6; BR-C5-RL-2)
- At the start: `SELECT pg_try_advisory_lock(hashtext('coursefit.roster_refresh'))`, a session-level lock on the job's single U1 connection. `false` returns `already_running` at once, with no requests and no writes.
- The lock is held **outside** any transaction while fetching, so U1's idle-in-transaction limit doesn't apply. The swap transaction runs while the session still holds the lock.
- At the end, in a `finally`: `SELECT pg_advisory_unlock(...)`. If the Lambda dies, the connection closes and Postgres releases the lock, so there is never a stale lock.
- U7's `roster snapshot` takes the same lock, so the job and the CLI can't run together.

## 5. Observability (NFR-C5-M1 to M3)
| Metric | When | Dimensions |
|---|---|---|
| `roster_refresh_outcome` (1) | End of each refresh | `outcome` = swapped, failed_kept_previous, already_running; `term` |
| `roster_refresh_requests`, `roster_refresh_failed_subjects`, `roster_refresh_skipped_classes`, `roster_refresh_duration_ms` | End of each refresh | `term` |
| `roster_snapshot_age_hours` | After a swap, and on each cache load | `term` |
| `roster_cache_load_ms` | On each cache load | `term` |

Alarms (Aditya): `roster_snapshot_age_hours > 36`, and two consecutive `roster_refresh_outcome` results that aren't `swapped`.

## 6. Testing patterns (NFR-C5-T1 to T3)
- `RosterClient` takes an injectable clock and sleeper, so the rate-limit and backoff properties run instantly with a fake clock.
- respx serves the committed real SP27 fixtures, plus failure scripts (timeouts, 5xx, oversized bodies, five subjects in a row failing).
- Repository tests run against U1's disposable Postgres, and are compared with `InMemoryRosterRepository` (PBT-05).
- Speed tests (cache warm and cold, the COPY swap) use the shared best-of-3 timing and `COURSEFIT_PERF_FACTOR`.
