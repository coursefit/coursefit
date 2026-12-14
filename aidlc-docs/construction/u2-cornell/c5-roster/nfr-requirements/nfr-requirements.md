# U2 C5 Roster Data: NFR Requirements

C5 is the system's only client of Cornell's servers, the owner of its largest table, and a scheduled job. Decisions are in `aidlc-docs/construction/plans/u2-cornell-c5-roster-nfr-requirements-plan.md` (all A, with reasons, 2026-12-13).

## Refresh job limits (Q1; U1-NFR-T7, T9)

| ID | Setting | Value |
|---|---|---|
| NFR-C5-J1 | Roster-refresh Lambda timeout (Aditya, U6 infrastructure; replaces U1's 15-minute placeholder) | **10 minutes**; reserved concurrency 1 (U1 handoff) |
| NFR-C5-J2 | Fetch-phase cutoff: no new Cornell request starts after this point, and the refresh fails cleanly (`failed_kept_previous`) | **7 minutes** after start |
| NFR-C5-J3 | Swap transaction `JobTimeouts` (replaces U1's 120 s placeholder) | statement **60 s**, lock wait **5 s**, idle in transaction **10 s**, all inside the remaining Lambda deadline |
| NFR-C5-J4 | Expected normal run | **About 174 requests** (the real SP27 subject list has **173 subjects**, checked 2026-12-14; first estimate was about 110), **about 3 minutes**, or 5–6 minutes with retries, inside the 7-minute cutoff. The swap takes well under 10 s. *(Corrected in Code Generation.)* |

## Cornell requests (Q2; FR-7.4, SECURITY-01)
- **NFR-C5-H1**: `httpx` with **TLS verification always on**. Never disabled, not even in tests, which use respx and touch no network.
- **NFR-C5-H2**: A 10 s connect-and-read timeout per request. Up to **2 retries** with 2 s and 4 s backoff on a timeout, a 5xx response, or `status != "success"`. Every attempt counts against the **1 request per second** limit (BR-C5-RL-1).
- **NFR-C5-H3**: User-Agent `CourseFit-roster-sync (Cornell INFO 5940 course project)`. No personal names, emails, or keys.
- **NFR-C5-H4**: Only two hosts and paths: `classes.cornell.edu/api/2.0/config/subjects.json` and `.../search/classes.json`. Only public data is fetched or stored (FR-7.4).

## Read performance (Q3; NFR-1.1, NFR-1.2)
- **NFR-C5-P1**: `PostgresRosterRepository` keeps a **per-Lambda-instance cache of the parsed `Course` list, keyed by the active snapshot ID**. Every read first fetches the one-row `roster_active` pointer, and the cache reloads only when the ID changes. Snapshot rows are never modified after insert, so the cache can't go stale or mix snapshots.
- **NFR-C5-P2**: Targets on a developer laptop, with the CI speed-test factor allowed on shared runners:

  | Call | Target |
  |---|---|
  | `all_courses` warm (about 4,000 courses) | ≤ 50 ms |
  | `all_courses` cold load | ≤ 3 s |
  | `get_course`, `resolve_cross_listing`, `linked_listings` (warm) | ≤ 50 ms |
- **NFR-C5-P3**: The cache holds only public roster data. It is cleared when the snapshot ID changes, and it never holds student data.

## Reliability (FR-7.3, NFR-3.2)
- **NFR-C5-R1**: A failed refresh never changes the active snapshot (BR-C5-SW-3). The worst case is yesterday's data.
- **NFR-C5-R2**: The request path never depends on Cornell being up (BR-C5-RL-4).
- **NFR-C5-R3**: At most one refresh runs at a time, enforced by an advisory lock (BR-C5-RL-2).

## Monitoring (Q4; SECURITY-14, NFR-2.7)
- **NFR-C5-M1**: Each refresh emits counts-only metrics through U1's `emit_metric`: `roster_refresh_outcome` (by outcome), `roster_refresh_requests`, `roster_refresh_failed_subjects`, `roster_refresh_skipped_classes`, and `roster_refresh_duration_ms`.
- **NFR-C5-M2**: The read path emits `roster_snapshot_age_hours` whenever it reloads the cache, and the refresh emits it after a swap.
- **NFR-C5-M3**: Alarms, configured by Aditya in U6 infrastructure: the snapshot is **older than 36 hours**, or **two refreshes in a row** don't swap.
- **NFR-C5-M4**: Logs carry event names and counts only. They never carry course text, descriptions, or student data (U1 BR-LOG-1, BR-LOG-3).

## Security
| Rule | How C5 meets it |
|---|---|
| SECURITY-01 (encryption in transit) | TLS verified to Cornell; the database over U1's verified TLS |
| SECURITY-03 / SECURITY-14 (logging, alerts) | Counts-only events and metrics, plus the two alarms (M1 to M4) |
| SECURITY-05 (input validation) | Roster input is parsed through typed raw models and U0 validation. All SQL uses bound parameters. |
| SECURITY-10 (supply chain) | New runtime dependency `httpx` and test dependency `respx`, both locked and audited by pip-audit |
| SECURITY-11 / NFR-2.6 (untrusted content) | Roster text is stored and served as data, never interpreted. Control characters are stripped, and length limits apply. |
| SECURITY-08 (authorization) | N/A for C5: the roster is public and per-term, not per-student |

## Testability (Q5; PBT-07, PBT-08, PBT-09)
- **NFR-C5-T1**: About 12 trimmed **real SP27 class objects** from the Dec 12 sample are committed under `packages/coursefit-cornell/tests/fixtures/roster/`. They're public data, roughly 100 KB, and cover every example case in business-logic-model.md, section 4. They're served through **respx**, so no test makes a network call.
- **NFR-C5-T2**: Generated `RawClass` strategies cover the property tests (PBT-07), with the shared Hypothesis profiles (PBT-08, PBT-09). The rate-limit properties use a fake clock, so they don't sleep.
- **NFR-C5-T3**: Postgres repository tests use U1's disposable-Postgres fixture, plus the oracle comparison against `InMemoryRosterRepository` (PBT-05).
