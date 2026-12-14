# U2 C5 Roster Data: Domain Entities

C5 lives in `coursefit_cornell.roster` (package `packages/coursefit-cornell`, shared with C4). It turns the public Class Roster into U0 `Course` models, keeps a Postgres snapshot of SP27, and serves reads to U4 and U5. The decisions referenced (Q1–Q9) are in `aidlc-docs/construction/plans/u2-cornell-c5-roster-functional-design-plan.md`. The field-by-field mapping is in [field-mapping.md](field-mapping.md).

## Raw roster input (`roster/raw.py`)
These are Pydantic models with **`extra="ignore"`**. The roster sends many fields C5 doesn't use and can add more at any time, so unknown fields are dropped rather than rejected. This is the one place in the system that deliberately differs from U0's `extra="forbid"`, because it reads an external source, not CourseFit input.

| Type | Fields used |
|---|---|
| `RawMeeting` | `pattern`, `timeStart`, `timeEnd`, `startDt`, `endDt` |
| `RawSection` | `classNbr`, `ssrComponent`, `section`, `instructionMode`, `instrModeDescr`, `startDt`, `endDt`, `meetings` |
| `RawGroup` | `unitsMinimum`, `unitsMaximum`, `componentsRequired`, `componentsOptional`, `sessionCode`, `simpleCombinations`, `classSections` |
| `RawClass` | `crseId`, `crseOfferNbr`, `subject`, `catalogNbr`, `titleLong`, `titleShort`, `description`, `catalogPrereq`, `catalogCoreq`, `catalogEnrollmentPriority`, `catalogForbiddenOverlaps`, `enrollGroups` |

## Mapping
| Type | Fields | Notes |
|---|---|---|
| `FieldMap` | `version: str`, `async_modes: frozenset[str]` | `SP27_FIELD_MAP` = version `SP27-2026-12-12`, async modes `{"AD"}`. Passed to `map_class` (component-methods signature). |
| `MappingError` | `reason: SkipReason` | Raised by `map_class` for a class that can't become a valid `Course` (FD Q3) |
| `SkipReason` | enum | `bad_raw` (the class object lacks fields C5 needs), `bad_course_id`, `bad_catalog_number`, `bad_time`, `bad_pattern`, `bad_date`, `bad_credits`, `bad_component`, `invalid_model` (U0 validation failed for another reason). *Code Generation: `bad_raw` added; `too_long` removed, because over-long text is truncated (BR-C5-MP-7), not skipped.* |

## Snapshot and reporting
| Type | Fields | Notes |
|---|---|---|
| `SnapshotInfo` | `snapshot_id: int`, `term`, `created_at`, `field_map_version`, `course_count`, `subject_count`, `carried_forward_subjects: tuple[str, ...]`, `skipped_classes: int` | Describes the live snapshot. Returned by `replace_snapshot` and `snapshot_info`. |
| `RefreshOutcome` | enum | `swapped`, `failed_kept_previous`, `already_running` |
| `RefreshReport` | `outcome`, `term`, `subjects_total`, `subjects_failed: tuple[str, ...]`, `classes_fetched`, `classes_skipped`, `skipped_by_reason: Mapping[SkipReason, int]`, `requests_made`, `snapshot: SnapshotInfo \| None`, `failure: str \| None` | Counts only: no course text, no free text (NFR-2.7). The U6 job handler logs it and returns it. |

## Storage (Postgres, schema `coursefit`; migration `0005_roster.sql` in U1's folder, FD Q5)

| Table | Columns | Notes |
|---|---|---|
| `roster_snapshot` | `id bigserial PK`, `term text`, `created_at timestamptz`, `field_map_version text`, `course_count int`, `subject_count int`, `carried_forward_subjects text[]`, `skipped_classes int` | One row per completed snapshot |
| `roster_course` | `snapshot_id bigint FK`, `course_id text`, `subject text`, `catalog_number text`, `listing_keys text[]`, `data jsonb` | PK `(snapshot_id, course_id)`. `data` is the U0 `Course` JSON. `listing_keys` holds the own key and the cross-listed keys as `"SUBJ NUM"`, with a GIN index for cross-listing lookups. There's also an index on `(snapshot_id, subject)`. |
| `roster_active` | `term text PK`, `snapshot_id bigint FK`, `swapped_at timestamptz` | The live-snapshot pointer. The swap is one `UPDATE` (FD Q4). |

Retention: the active snapshot and the one before it are kept, and older snapshots are deleted after a successful swap. Grants match `0004_app_grants.sql`: `coursefit_app` gets `SELECT`, `INSERT`, `UPDATE`, and `DELETE`.

## Interfaces (`component-methods.md` C5, with the Q6 change)

```python
class RosterClient:                                         # httpx; at most 1 request/s per process (BR-C5-RL)
    async def subjects(self, roster: str) -> list[str]
    async def search_classes(self, roster: str, subject: str) -> list[Mapping[str, Any]]   # raw class objects
def parse_raw_class(obj: Mapping[str, Any]) -> RawClass     # raises MappingError(BAD_RAW); one bad class skips alone

def map_class(raw: RawClass, field_map: FieldMap = SP27_FIELD_MAP) -> Course   # raises MappingError

class RosterRepository(Protocol):
    async def all_courses(self, term: str) -> list[Course]
    async def get_course(self, term: str, course_id: CourseId) -> Course | None        # cache only (FD Q6)
    async def resolve_cross_listing(self, term: str, key: CourseKey) -> CourseId | None
    async def linked_listings(self, term: str, course_id: CourseId) -> list[Course]   # new (FD Q8)
    async def snapshot_info(self, term: str) -> SnapshotInfo | None                    # new (monitoring)
    async def replace_snapshot(self, term: str, courses: Sequence[Course],
                               carry_forward_subjects: Sequence[str] = (), *,
                               skipped_classes: int = 0, subject_count: int | None = None,
                               deadline: timedelta = ...) -> SnapshotInfo   # atomic swap

class PostgresRosterRepository(RosterRepository)    # uses U1 Database
class InMemoryRosterRepository(RosterRepository)    # stub and tests; built from a list[Course] (U0 fixtures)

class RosterRefresher:                               # RosterRefresher(client, repository, *, lock=AdvisoryLock(db))
    async def refresh(self, term: str, *, deadline: timedelta) -> RefreshReport   # advisory-locked (FD Q9)
class AdvisoryLock(db) / NullLock                    # the RefreshLock protocol: try_acquire(), release()
```

**Changes from `component-methods.md`**, recorded for the carry-back:
- `get_course` no longer has a live fallback (FD Q6, FR-7.3 changed).
- `linked_listings` and `snapshot_info` are new.
- `replace_snapshot` takes `carry_forward_subjects` (FD Q7).
- `refresh` takes a `deadline`, per U1's job-transaction rule.
- *Code Generation (2026-12-14):* `search_classes` returns raw class objects and `parse_raw_class` parses each one separately, so one malformed class can't fail its whole subject. `replace_snapshot` also takes `skipped_classes`, `subject_count`, and `deadline` (keyword-only) so the snapshot row records the refresh's counts. The refresher's lock is pluggable (`AdvisoryLock` in production, `NullLock` for the in-memory repository and tests). U1 gained the C5 log fields and seven `roster_*` metrics in its allow-list and registry (U1 domain-entities.md).
