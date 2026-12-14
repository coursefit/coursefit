# U2 C5 Roster Data: Business Rules

## Mapping (field-mapping.md; FR-7.5)
- **BR-C5-MP-1**: `map_class` is a pure function. The same `RawClass` and `FieldMap` always give the same `Course` or the same `MappingError`.
- **BR-C5-MP-2**: The course ID is `"{crseId}-{crseOfferNbr}"`. Each listing is a separate `Course`, and listings are never merged (FD Q8, U0 Q1).
- **BR-C5-MP-3**: `cross_listings` holds every unique `(subject, catalogNbr)` from all groups' `simpleCombinations`, minus the course's own key, sorted.
- **BR-C5-MP-4 (time)**: `hh:mmAM`/`PM` becomes 24-hour local time, with 12:xxAM as 00:xx and 12:xxPM as 12:xx. Anything else is a `bad_time` skip.
- **BR-C5-MP-5 (pattern)**: Tokens are read left to right. `Su` is Sunday, `S` is Saturday, and `M`, `T`, `W`, `R`, `F` are Monday to Friday. An unknown character is a `bad_pattern` skip. An empty pattern or empty time makes the meeting TBA (`time_tba`, no days, null times).
- **BR-C5-MP-6 (async)**: `is_async` is true when `instructionMode` is in `FieldMap.async_modes` (`{"AD"}`). Listed meetings are still mapped (U0 BR-CO-7).
- **BR-C5-MP-7 (text)**: Text fields are trimmed, control characters other than newline and tab are removed, and the text is cut to U0's limits (title 300, description 5,000, prerequisite and restriction 2,000) with a trailing "…". Roster text is untrusted (NFR-2.6). It's stored as data and never interpreted.
- **BR-C5-MP-8 (credits)**: Credits are `Decimal(str(float))`. A value that isn't a multiple of 0.25, or is outside 0–30, is a `bad_credits` skip.
- **BR-C5-MP-9 (validation)**: The mapped `Course` must pass U0 validation. Otherwise the class is skipped with the matching reason, or `invalid_model` (FD Q3).

## Rate limit and requests (FR-7.4; FD Q9)
- **BR-C5-RL-1**: A `RosterClient` starts at most one request per second. Each request start waits until at least 1.0 s after the previous one, measured on a monotonic clock, and retries count too.
- **BR-C5-RL-2**: Only one refresh runs at a time across every process (the job Lambda and the U7 CLI). It holds a Postgres session advisory lock for its whole run. A second refresh returns `already_running` at once and makes no requests. Together, these keep the global rate at 1 per second.
- **BR-C5-RL-3**: Each request has a timeout (set in NFR Requirements). A timeout, a 5xx response, or `status != "success"` is retried up to 2 more times with backoff. After that the subject has failed.
- **BR-C5-RL-4**: The request path (MCP tools, U4, U5) **never calls Cornell**. Only the refresher and U7's commands do (FD Q6, FR-7.3 as changed 2026-12-13).

## Refresh (FR-7.3; FD Q1, Q3, Q7; U1 handoff section 11)
- **BR-C5-RF-1 (scope)**: Every subject that `subjects(SP27)` returns is fetched. Graduate and undergraduate classes are both kept, including IND and RSC sections (FD Q1, Q2).
- **BR-C5-RF-2 (fetch first)**: All Cornell requests finish **before** the write transaction opens (U1 handoff). Nothing is written while fetching.
- **BR-C5-RF-3 (skip classes)**: A class that fails mapping is skipped and counted by reason (FD Q3).
- **BR-C5-RF-4 (fail the whole refresh)**: The previous snapshot is kept and nothing is written if any of these holds:
  - the subject list can't be fetched or is empty
  - more than 10% of subjects fail (FD Q7)
  - more than 5% of fetched classes are skipped (FD Q3)
  - zero courses are mapped
- **BR-C5-RF-5 (carry forward, FD Q7)**: Otherwise, each subject that failed keeps its rows from the active snapshot, and the report lists it. If there's no active snapshot yet (the first refresh), a failed subject is simply missing and is listed.
- **BR-C5-RF-6 (deduplication)**: If the same course ID comes back from two subjects' searches, the first one is kept.
- **BR-C5-RF-7 (report)**: `RefreshReport` holds counts, reason codes, and subject codes only. No course text, descriptions, or student data appear in it or in logs (NFR-2.7).

## Snapshot swap (FD Q4; U1 handoff section 11)
- **BR-C5-SW-1**: One write transaction, with an explicit job statement timeout and the caller's deadline (U1 `JobTimeouts`; values set in NFR Requirements), does all of this:
  1. inserts the new `roster_snapshot` row
  2. bulk-inserts its `roster_course` rows
  3. copies forward the rows of failed subjects from the previous active snapshot
  4. updates `roster_active` to the new ID
  5. deletes snapshots older than the previous one
- **BR-C5-SW-2**: Readers only ever see the snapshot that `roster_active` points to. The new rows aren't visible until the pointer update commits, so a reader gets either the whole old snapshot or the whole new one, never a mix. The pointer update is the only write that touches a row readers lock, and it's a single-row `UPDATE`, so the lock is held only briefly (U1: request-path reads wait at most 1 s).
- **BR-C5-SW-3**: If the transaction fails or times out, it rolls back. The previous snapshot stays active, and the outcome is `failed_kept_previous` (FR-7.3, US-7.4).

## Reads (`PostgresRosterRepository`)
- **BR-C5-RD-1**: Every read uses the active snapshot for the term. With no active snapshot, reads return empty results or `None`, and `snapshot_info` returns `None`.
- **BR-C5-RD-2**: Rows are parsed through U0 `Course.model_validate`, so stored data that's invalid can't reach U3 or U4. An invalid row is skipped and counted in a metric, never served.
- **BR-C5-RD-3 (`resolve_cross_listing`)**: First look for a listing whose own key equals `key`. If there isn't one, look for a listing whose `listing_keys` contains it, choosing the lowest course ID for determinism. Return `None` if nothing matches. All parameters are bound (SECURITY-05).
- **BR-C5-RD-4 (`linked_listings`)**: Returns the course plus every course in the snapshot that it links to or that links to it, one level deep, sorted by course ID.
- **BR-C5-RD-5**: `InMemoryRosterRepository` follows BR-C5-RD-1 to RD-4 on an in-memory list, so U4 and U5 can test against U0 fixtures with no database.
