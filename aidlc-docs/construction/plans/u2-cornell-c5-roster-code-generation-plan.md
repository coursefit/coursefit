# U2 Cornell (C5 Roster Data): Code Generation Plan

**This plan is the single source of truth for C5 Code Generation.** Steps run in order and are checked off as soon as each is done. Team Standing Rule 2 applies: any design decision made while coding updates the C5 design documents first, plus `component-methods.md` and the carry-back plan if an interface changes. Rule 1: each such change is checked against requirements and stories.

## Unit context
- **Component**: C5 Roster Data, module `coursefit_cornell.roster`, in the shared package `packages/coursefit-cornell`. Saksham created the package with C4 (PR #10, open). This branch, `u2-c5-roster`, has **PR #10 merged in** and builds on it.
- **Owner**: Aryan Patel. Saksham reviews changes to the shared `pyproject.toml`, the U1 migration, and `Database.copy_rows`.
- **Depends on**: U0 (models, fixtures, strategies), U1 (`Database`, `JobTimeouts`, `get_logger`, `emit_metric`, migrations)
- **Consumers**: U4 and U5 (`RosterRepository`), U6 (refresh handler, Uday; infrastructure, Aditya), U7 (`roster inspect-fields`, `roster snapshot`), C4 (reads `Course.cross_listings`)
- **Stories**: US-7.4 (primary for C5: field mapping, snapshot job, daily refresh, cache-only requests, 1 request per second, failed refresh keeps the previous snapshot). C5 contributes to US-4.1 (unresolved mappings), US-4.4 and US-4.5 (cross-listing joins, through C4 and U4).
- **Database entities**: `roster_snapshot`, `roster_course`, `roster_active` (migration `0005_roster.sql` in U1's folder)
- **Design inputs**: `aidlc-docs/construction/u2-cornell/c5-roster/` (functional design, NFR requirements, NFR design; all approved 2026-12-13)

## Conventions (following Saksham's C4 layout)
- Test files are `tests/test_roster_*.py`. Fixtures go in `tests/fixtures/roster/`. Helpers go in `tests/c5_support.py`.
- Hypothesis strategies go in a separate module, `coursefit_cornell/testing/roster_strategies.py`, so C4's `strategies.py` isn't touched.
- The only shared files C5 edits are `pyproject.toml` (adds `httpx`) and the package README (adds a C5 section).

## Files

```text
pyproject.toml (root)                                  # dev group: respx
packages/coursefit-cornell/pyproject.toml              # + httpx (runtime)
packages/coursefit-cornell/README.md                   # + C5 section
packages/coursefit-platform/src/coursefit_platform/db/database.py      # + Database.copy_rows (for Saksham's review)
packages/coursefit-platform/src/coursefit_platform/db/migrations/0005_roster.sql
packages/coursefit-cornell/src/coursefit_cornell/roster/
  __init__.py          # public API, __all__
  raw.py               # RawMeeting, RawSection, RawGroup, RawClass (extra="ignore")
  mapping.py           # FieldMap, SP27_FIELD_MAP, SkipReason, MappingError, parse_time, parse_pattern, map_class
  client.py            # RateLimiter, RosterClient (httpx, TLS, retries, 20 MB cap, User-Agent)
  repository.py        # RosterRepository protocol, SnapshotInfo, InMemoryRosterRepository, shared index helpers
  postgres.py          # PostgresRosterRepository (per-instance cache, COPY swap, carry-forward, retention)
  refresher.py         # RefreshOutcome, RefreshReport, RosterRefresher (lock, early stop, cutoff, thresholds, metrics)
packages/coursefit-cornell/src/coursefit_cornell/testing/roster_strategies.py
packages/coursefit-cornell/tests/
  conftest.py          # disposable Postgres (testcontainers, same pattern as U1) + migrations; skipped without Docker locally
  c5_support.py
  fixtures/roster/     # ~12 trimmed real SP27 class objects + subjects list + README (source, date, public data)
  test_roster_mapping.py, test_roster_client.py, test_roster_repository.py, test_roster_postgres.py,
  test_roster_refresher.py, test_roster_examples.py, test_roster_properties.py, test_roster_performance.py
aidlc-docs/construction/u2-cornell/c5-roster/code/code-summary.md
```

## Steps
- [x] **Step 1: Dependencies.**
  - Add `httpx` to the package's runtime dependencies and `respx` to the root dev group.
  - Run `uv lock`.
  - Check whether `testcontainers` is already in the dev group (U1 uses it).
- [x] **Step 2: Migration `0005_roster.sql`** in U1's folder:
  - the three tables, the GIN index on `listing_keys`, and the `(snapshot_id, subject)` index
  - grants that match `0004_app_grants.sql`
  - idempotent, like U1's migrations
- [x] **Step 3: `Database.copy_rows`** (U1, for Saksham's review). It runs `COPY ... FROM STDIN` in the current transaction, with identifiers quoted by `psycopg.sql`. It's a separate commit, so it's easy to review or revert. If Saksham declines it, `postgres.py` switches to the documented batched-insert fallback.
- [x] **Step 4: Raw models and mapping.** Write `raw.py` and `mapping.py`, covering BR-C5-MP-1 to MP-9 and every rule in `field-mapping.md`.
- [x] **Step 5: Client.** Write `client.py`: `RateLimiter` with an injectable clock and sleeper, plus retries, backoff, the streaming 20 MB cap, the envelope check, and the User-Agent (BR-C5-RL-1, RL-3; NFR-C5-H1 to H4; NFR Design 1.1, 3.1).
- [x] **Step 6: Repository protocol and in-memory repository.** Write `repository.py`, covering BR-C5-RD-1 to RD-5 and the index helpers shared with Postgres.
- [x] **Step 7: Postgres repository.** Write `postgres.py`:
  - the per-instance cache keyed by snapshot ID, loaded lazily on the first read
  - the swap transaction (in the NFR Design 2.2 order), carry-forward, and retention
  - BR-C5-SW-1 to SW-3, and the `roster_snapshot_age_hours` and `roster_cache_load_ms` metrics
- [x] **Step 8: Refresher.** Write `refresher.py`:
  - the advisory lock, subjects, per-subject fetch, mapping and skip counting
  - early stop after 5 subjects in a row fail, the 7-minute cutoff, and the deadline check
  - the thresholds, the swap, the counts-only report, and metrics
  - BR-C5-RF-1 to RF-7; NFR Design 1.2, 1.3, 4, 5
- [x] **Step 9: Public API.** Write `roster/__init__.py` with `__all__`.
- [x] **Step 10: Fixtures.** Trim about 12 real SP27 classes (the example cases in business-logic-model.md, section 4) and a subjects list into `tests/fixtures/roster/`, with a README giving the source URL, date, and the note that it's public data.
- [x] **Step 11: Strategies.** Write `testing/roster_strategies.py`: `RawClass` generators in the real SP27 shape (PBT-07).
- [x] **Step 12: Unit and example tests.**
  - mapping: every field rule and each skip reason
  - client: respx, rate limit with a fake clock, retries, 4xx, 429, size cap
  - in-memory repository
  - refresher: thresholds, early stop, cutoff, carry forward, `already_running`
  - every example case from the real fixtures
- [x] **Step 13: Postgres tests.** A container plus migrations:
  - a swap round trip and atomicity (a reader sees old or new, never a mix)
  - a failed swap keeps the previous snapshot
  - carry-forward and retention
  - the advisory lock
  - the cache reloading on a new snapshot ID
  - the oracle comparison with the in-memory repository (PBT-05)
- [x] **Step 14: Property tests.** The pattern and time round trips (PBT-02); `map_class` always valid or `MappingError` (PBT-03); a course is never its own cross-listing; rate-limit spacing; carry-forward equality (PBT-03); mapping idempotence (PBT-04).
- [x] **Step 15: Speed tests** (`COURSEFIT_PERF_FACTOR`, best of 3): `all_courses` warm ≤ 50 ms and cold ≤ 3 s for about 4,000 courses; the COPY swap for about 4,000 rows well under 60 s. Record the cache memory, for Aditya's Lambda memory setting. *(Done: swap 0.2 s, cold 0.66 s, warm 0.7 ms, cache peak about 75 MiB for 4,000 courses.)*
- [x] **Step 16: Verify.**
  - `uv lock --check` and `uv sync --locked`
  - ruff and format
  - strict mypy on U0, U1, U2, and U3 (clean cache)
  - pytest in both profiles, including the Postgres tests through Docker
  - pip-audit
- [x] **Step 17: Documentation.** Add the C5 section to the package README. Write `code-summary.md` (files, verification, findings, notes for other units). Apply Rule 2: put any design change into the design docs and carry-back, and update `component-methods.md` C5 if needed.
- [x] **Step 18: Push and present.** Update the shared U2 line in `aidlc-state.md` (C5 progress), commit, push, and present the completion message. Ask before opening a pull request.

## Story and rule traceability
| Item | Steps |
|---|---|
| US-7.4: field mapping recorded (FR-7.5) | 4, 10, 12 (and `field-mapping.md`) |
| US-7.4: snapshot loaded and refreshed (FR-7.3) | 2, 7, 8, 13 |
| US-7.4: requests never call Cornell (FR-7.3 as changed) | 6, 7 (no client on the read path), 12 |
| US-7.4: at most 1 request per second (FR-7.4) | 5, 8, 14 |
| US-7.4: a failed refresh keeps the previous snapshot | 7, 8, 12, 13 |
| US-4.1, 4.4, 4.5: cross-listing joins | 6, 7, 12, 13 |
| SECURITY-01, 05, 10, 11, 14 | 1, 2, 3, 5, 7, 8 |
| PBT-02, 03, 04, 05, 07, 08 | 11, 13, 14, 16 |
| NFR-C5-P2, J3 speed targets | 15 |

## Estimated scope
18 steps, about 8 source modules, 1 migration, 1 U1 method, 9 test files plus fixtures. Roughly 1,200–1,500 lines of source, plus tests.

## Approval
[Answer]: Continue to Next Stage: "approve C5 code, all steps done and tests pass" (2026-12-14). Reason: all 18 steps are done and the tests pass.
