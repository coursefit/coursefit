# U2 C5 Roster Data: Logical Components

```mermaid
flowchart LR
    EB["EventBridge schedule 05:13 and 17:13 ET"] --> JOB["U6 roster-refresh handler"]
    CLI["U7 roster snapshot"] --> REF
    JOB --> REF["RosterRefresher"]
    REF --> LOCK["Advisory lock (Postgres)"]
    REF --> CLIENT["RosterClient + RateLimiter"]
    CLIENT --> CORNELL["classes.cornell.edu (public)"]
    REF --> MAP["map_class + SP27_FIELD_MAP"]
    REF --> REPO["PostgresRosterRepository"]
    REPO --> DB["U1 Database (roster tables)"]
    U4["U4 / U5 / C4 via U4"] --> REPO
    REPO --> CACHE["Per-instance cache keyed by snapshot ID"]
```

Text alternative: the schedule (through U6's handler) and U7's CLI both call `RosterRefresher`. The refresher takes the advisory lock, fetches through `RosterClient` (rate-limited, public Cornell API), maps each class with `map_class`, and swaps the snapshot through `PostgresRosterRepository`, which uses U1's `Database`. U4 and U5 read through the same repository, which serves from a per-instance cache keyed by the active snapshot ID.

| Component | Owns | Interface | Used by |
|---|---|---|---|
| `RateLimiter` | At most one request start per second; injectable clock and sleeper | `async with limiter.slot(): ...` | `RosterClient` |
| `RosterClient` | HTTP to Cornell: TLS, timeouts, retries, 20 MB streaming cap, envelope check | `subjects(roster)`, `search_classes(roster, subject)` | `RosterRefresher`, U7 `roster inspect-fields` |
| `map_class`, `SP27_FIELD_MAP` | The recorded SP27 mapping (field-mapping.md) | `map_class(raw, field_map) -> Course`, raises `MappingError` | `RosterRefresher`, U7 `roster inspect-fields` |
| `PostgresRosterRepository` | Roster tables, the swap transaction, the per-instance cache | The `RosterRepository` protocol (domain-entities.md) | U4, U5, U6, U7, `RosterRefresher` |
| `InMemoryRosterRepository` | The same protocol over a list, for stubs and tests | Built from `list[Course]` (U0 fixtures or the committed SP27 fixtures) | U4 and U5 tests, C5 tests (oracle) |
| `RosterRefresher` | Lock, fetch, thresholds, early stop, cutoff, swap, report, metrics | `refresh(term, *, deadline) -> RefreshReport` | U6 job handler, U7 `roster snapshot` |
| Migration `0005_roster.sql` | `roster_snapshot`, `roster_course` (with a GIN index on `listing_keys`), `roster_active`, grants | Applied by U1's migrate Lambda | All of the above |

## Wiring (for Uday, U6)
- **At startup**, once per instance:
  - `roster_repo = PostgresRosterRepository(platform.db, metrics=...)`. This is lazy: it loads nothing until the first read (Q3).
  - U4 and U5 services receive `roster_repo`.
- **Refresh handler:** `RosterRefresher(RosterClient(), roster_repo).refresh("SP27", deadline=remaining_time)`. It returns the counts-only report.
- **Tests and stubs:** `InMemoryRosterRepository(fixtures.COURSES)`.

## Items for teammates to confirm
| Who | Item |
|---|---|
| Aditya (U6 infrastructure) | Refresh Lambda: **10-minute timeout**, reserved concurrency 1, **asynchronous retries 0**; EventBridge **05:13 and 17:13 America/New_York**; **NAT egress** to `classes.cornell.edu` for the refresh Lambda only; Lambda memory sized from the cache measurement in Code Generation; alarms: `roster_snapshot_age_hours > 36` and two non-`swapped` outcomes in a row |
| Saksham (U1) | Review `0005_roster.sql`. **Add `Database.copy_rows(table, columns, rows)`**, or confirm the batched-insert fallback. Confirm the session advisory lock through `fetch_one` on the job connection is acceptable. |
| Uday (U6 tools and handler) | The wiring above: one repository per instance, lazy, and the refresh handler passes `deadline` |
| Sai Vamsi (U4) | `all_courses` is cached and cheap after the first read; use `linked_listings` to deduplicate cross-listed results |
