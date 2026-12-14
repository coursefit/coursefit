# U2 C5 Roster Data: Code Summary

Generated 2026-12-14 from `aidlc-docs/construction/plans/u2-cornell-c5-roster-code-generation-plan.md`. Branch `u2-c5-roster`, based on master with `u2_catalog` (PR #10, Saksham's C4) merged in.

## Files

| Path | Purpose |
|---|---|
| `pyproject.toml` (root) | respx in the dev group. mypy excludes `packages/coursefit-cornell/tests/conftest.py`, because U1 also has a `conftest` module (see the notes below). |
| `packages/coursefit-cornell/pyproject.toml` | Runtime dependency `httpx>=0.27,<1` |
| `roster/raw.py` | `RawClass` and its parts (camelCase roster keys, unknown fields ignored); `parse_raw_class` |
| `roster/mapping.py` | `FIELD_MAP_VERSION`, `FieldMap`, `SP27_FIELD_MAP`, `SkipReason`, `MappingError`, time, pattern, date, credit and text helpers, `map_class` |
| `roster/client.py` | `RosterClient`: rate limiter (1 request/s), 2 retries on 429 and 5xx, 20 MB and 2,000-class caps, envelope checks, generic User-Agent |
| `roster/repository.py` | `RosterRepository` protocol, `SnapshotInfo`, `CourseIndex`, `InMemoryRosterRepository` |
| `roster/postgres.py` | `PostgresRosterRepository`: the single-transaction swap through `copy_rows`, carry-forward, retention of 2 snapshots, the per-instance cache keyed by snapshot ID |
| `roster/refresher.py` | `RosterRefresher`, `RefreshReport`, `RefreshOutcome`, `AdvisoryLock`, `NullLock` |
| `roster/__init__.py` | Public API |
| `testing/roster_strategies.py` | Hypothesis strategies for raw roster classes in the real SP27 shape (PBT-07) |
| U1 `db/migrations/0005_roster.sql` | `roster_snapshot`, `roster_course` (JSONB plus a GIN index on listing keys), `roster_active`, grants to `coursefit_app` |
| U1 `db/database.py` | `Database.copy_rows` (COPY FROM STDIN, quoted identifiers) |
| U1 `observability/logs.py`, `metrics.py` | C5 log fields and 7 `roster_*` metrics |
| U0 `values.py`, `testing/strategies.py`; C4 `normalize.py`, `models.py` | Subject codes are 2–8 letters (carry-back row 21) |
| `tests/fixtures/roster/` | 11 trimmed real SP27 classes, 5 search envelopes and the full subjects list (173), with a README (public data, source, date) |
| `tests/c5_support.py`, `tests/c5_db.py`, `tests/conftest.py` | Fixture loaders, fakes (clock, source), the Postgres 17 container fixtures, and `db` marking |
| `tests/test_roster_*.py` (8 files) | Mapping, examples, client, repository, refresher, Postgres, properties, speed |
| `packages/coursefit-cornell/README.md` | How U4, U5, U6 and U7 read and refresh the roster |

Size: about 1,330 lines of source (including strategies) and 920 lines of tests. C5 has 100 tests, 11 of them on Postgres. The workspace has 669.

## Verification (Python 3.12, clean caches, Docker running)

| Check | Result |
|---|---|
| `uv lock --check`, `uv sync --locked` | OK. New: httpx 0.29.0 (runtime), respx 0.23.1 (dev). |
| `ruff check .`, `ruff format --check .` | Passed |
| `mypy` on U0, U1, U2 and U3, as CI runs it (strict) | No issues in 125 files |
| `HYPOTHESIS_PROFILE=ci COURSEFIT_PERF_FACTOR=2 pytest` (whole workspace, with Postgres) | 667 passed, 2 failed (see below) |
| C5 property and mapping tests, `ci` profile, repeated 3 times after the fix | 56 of 56 passed each time |
| C5 tests, `dev` profile | 100 passed |
| `pip-audit --skip-editable` | No known vulnerabilities |

The first full run had 2 failures:
- **`test_valid_raw_classes_always_map`.** The strategy produced a title made only of control characters. That title cleans to nothing, and the class is skipped as `invalid_model`, which is the correct behaviour. The strategy now only draws titles with something printable left after cleaning. Arbitrary corrupted input is still covered by `test_corrupted_classes_raise_only_mapping_error`.
- **C4 `test_p2_file_at_the_cap_loads_within_1_second` (Saksham's).** It took 2.59 s against an allowance of 2.0 s while the whole suite was running in this container. Run alone, it passes (4 of 4 C4 speed tests). This is not caused by C5.

## Real data check

All 361 classes in the SP27 sample map with 0 skipped: 1 is asynchronous and 61 have TBA meetings. The subjects list has 173 subjects. One of them, `UNILWYL`, is 7 letters, which is why codes were widened to 8.

## Speed and memory (NFR-C5-P2, J3; about 4,000 courses, local Docker Postgres 17, best of 3)

| Measure | Target | Result |
|---|---|---|
| Swap (COPY 4,000 rows in one transaction) | well under the 60 s statement limit | 0.20 s |
| `all_courses`, cold (new instance) | ≤ 3 s | 0.66 s |
| `all_courses`, warm | ≤ 50 ms | 0.7 ms |
| `get_course`, warm | ≤ 50 ms | 0.4 ms |
| Cache memory peak during a cold load | recorded for U6 | about 75 MiB (the test fails above 256 MiB) |

The refresh job itself makes about 174 requests, at 1 per second, so it takes about 3 minutes.

## Decisions made during Code Generation (Rule 2: documented before proceeding)

1. **Raw objects plus `parse_raw_class`.** `search_classes` returns raw objects, and each one is parsed separately, so one malformed class is skipped (`bad_raw`) instead of failing its subject. `SkipReason` gained `bad_raw` and lost `too_long`, because text is truncated, not skipped. *Docs:* domain-entities.md, component-methods.md, carry-back row 20.
2. **`replace_snapshot` takes keyword-only `skipped_classes`, `subject_count` and `deadline`.** The snapshot row records the counts. *Docs:* same as above.
3. **The refresh lock is pluggable.** `AdvisoryLock` is used in production; `NullLock` is used with the in-memory repository. *Docs:* same as above.
4. **U1 additions** (each in its own commit for Saksham's review): `copy_rows`, migration `0005`, the log fields and the metrics. *Docs:* U1 domain-entities.md, component-methods.md (`Database`), carry-back row 19.
5. **Subject codes are 2–8 letters.** The user's decision: "widen subject codes to 8 letters so UNILWYL courses aren't skipped". *Docs:* U0 BR-CO-6, carry-back row 21.
6. **Test setup.** The Postgres fixtures live in `tests/c5_db.py` so strict mypy checks them. The thin `conftest.py` is excluded from mypy, because mypy refuses two top-level modules named `conftest`.

## Notes for other units

- **U6 (Uday: handler; Aditya: infrastructure).**
  - Build one `PostgresRosterRepository(db)` per instance.
  - Refresh job:
    - `RosterRefresher(client, repo, lock=AdvisoryLock(db)).refresh("SP27", deadline=remaining)`
    - Lambda timeout 10 minutes, retries 0, schedule 05:13 and 17:13 New York time
    - needs NAT egress to `classes.cornell.edu`
  - Memory: the cache peak was about 75 MiB for 4,000 courses, so 512 MB leaves plenty of room.
  - Alarms: `roster_snapshot_age_hours` > 36, or two non-swapped `roster_refresh_outcome` results in a row.
- **U4 (Sai Vamsi).** Use `all_courses`, `resolve_cross_listing` and `linked_listings`. Tests can use `InMemoryRosterRepository(courses)` or the committed SP27 fixtures (`c5_support.all_fixture_courses()` shows how they are loaded).
- **U7 (Saksham).** `roster snapshot` can call the refresher the same way U6 does, and `roster inspect-fields` can use `RosterClient` plus `parse_raw_class`.
- **Still waiting for confirmation:**
  - Saksham: the U1 additions and the C4 pattern change, asked on PR #10.
  - Aditya: the job settings above.
