# U2 C5 Roster Data: Business Logic Model

## 1. Refresh flow (`RosterRefresher.refresh`, called by U6's roster-refresh job and U7's `roster snapshot`)

```text
refresh(term="SP27", deadline)
  try advisory lock                       busy -> already_running (no requests)    BR-C5-RL-2
  subjects = client.subjects(term)        fail or empty -> failed_kept_previous    BR-C5-RF-4
  for subject in subjects:                1 request/s, retries                     BR-C5-RL-1, RL-3
      raw = client.search_classes(term, subject)   failure -> subject failed
      for each class: map_class(raw)      MappingError -> skipped[reason] += 1      BR-C5-RF-3
  check thresholds (>10% subjects failed, >5% skipped, 0 courses)
      -> failed_kept_previous, nothing written                                    BR-C5-RF-4
  repo.replace_snapshot(term, courses, carry_forward_subjects=failed)   one transaction   BR-C5-SW-1
      error or timeout -> rollback -> failed_kept_previous                        BR-C5-SW-3
  release lock; return RefreshReport (counts only)                                BR-C5-RF-7
```

The real SP27 subject list has **173 subjects** (fetched 2026-12-14), so a refresh makes about 174 requests: roughly 3 minutes at 1 per second, or 5–6 minutes with retries, inside the 7-minute fetch cutoff. The job's Lambda timeout and database limits are in NFR Requirements (10 minutes and 60 s). *(Corrected in Code Generation from the first estimate of about 110 subjects.)*

## 2. Reads (request path; no Cornell calls)

| Caller | Call | Use |
|---|---|---|
| U4 retrieval and recommender | `all_courses("SP27")` | Builds the BM25 index and runs feasibility with U3 |
| U5 selection service | `get_course(term, course_id)` | Loads the course for `apply_selection`, and compares it with the selection snapshot to detect roster changes (U3 Q9) |
| C4 requirement matching (via U4) | `resolve_cross_listing(term, key)` | Joins a rule's catalog key to a roster listing (FR-5.2) |
| U4 display | `linked_listings(term, course_id)` | Deduplicates cross-listed results and picks which listing to show (FD Q8) |
| U6 monitoring, U7 | `snapshot_info(term)` | Snapshot age, carried-forward subjects, skipped count |

## 3. Testable properties (PBT-01 analysis)

| Category | Property | Rule |
|---|---|---|
| Round trip | `format_pattern(parse_pattern(p)) == p` for every canonical pattern string; `format_time(parse_time(t)) == t` for every `hh:mmAM`/`PM` | **PBT-02** |
| Round trip | A `Course` written by `replace_snapshot` and read back equals the original (in-memory repository, plus the Postgres repository in integration tests) | **PBT-02** |
| Invariant | `map_class` on any generated valid `RawClass` returns a `Course` that passes U0 validation. On generated invalid input it raises `MappingError`, never anything else. | **PBT-03** |
| Invariant | A course is never its own cross-listing. The course ID is always `crseId-crseOfferNbr`. | **PBT-03** |
| Invariant | With a fake clock, consecutive request starts are always at least 1.0 s apart, including retries | **PBT-03** |
| Invariant | After a refresh with failed subjects, those subjects' courses equal the previous snapshot's exactly. After a failed refresh, the active snapshot is unchanged. | **PBT-03** |
| Idempotence | Mapping the same raw class twice gives equal results | PBT-04 |
| Oracle | `InMemoryRosterRepository` and `PostgresRosterRepository` return the same results for the same data (integration) | PBT-05 |

**Generators (PBT-07)**: `RawClass` strategies built around the real SP27 shape (patterns, times, credits, components, TBA, AD), and plan or course strategies from `coursefit_contracts.testing`.

## 4. Example cases (from the real SP27 sample; public data, saved as test fixtures)

| Case | Source class | Expected |
|---|---|---|
| Lecture plus required lab | BIOG 1500 (LEC 001, LAB 401–422) | One group, required `("LEC", "LAB")`, 23 sections |
| Variable credit | INFO 9900 (1–15) | `credits_min` 1, `credits_max` 15 |
| Fractional credit | CS 2043 (1.5) | `Decimal("1.5")` |
| Async with a listed meeting | CS 6816 LEC 030 (AD, MW 09:30) | `is_async` true, meeting kept |
| Partial term | CS 6816 (7W2) | `session_code` `7W2`, section 03/17–05/22, meeting 03/17–05/11 |
| Weekend meetings | PE 1601 (`W`, `Su`, `SSu`) | Days `WE`; `SU`; `SA`, `SU` |
| Cross-listed | INFO 1260 ↔ CS 1340 | Different IDs; each lists the other in `cross_listings`; `resolve_cross_listing(CS 1340)` from INFO's side finds the CS listing |
| TBA | INFO 7090 LEC | `time_tba` true, no days, null times |
| Multiple enroll groups | INFO 4940 (3 credits; 1–4 credits) | Two groups with different credits |
| Bad data | A class with `timeStart: "25:00PM"` | `MappingError(bad_time)`, counted, refresh continues |
| Thresholds | 12 of 100 subjects fail | `failed_kept_previous`, nothing written |
| Carry forward | 3 of 100 subjects fail | Swapped; those 3 subjects carried forward and listed |
| Concurrent refresh | A second refresh while one is running | `already_running`, zero requests |
| Request path | `get_course` for an ID not in the snapshot | `None`, no Cornell request |
