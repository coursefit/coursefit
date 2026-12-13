# U2 Cornell, C5 Roster Data: Functional Design Plan

**Unit**: U2 Cornell (`packages/coursefit-cornell`), component **C5 Roster Data**, module `coursefit_cornell.roster`
**Owner**: Aryan Patel. C4 Catalog Rules (`coursefit_cornell.catalog`) is Saksham Diwan's, designed in `../u2-cornell/c4-catalog/`. The two components share the package and its `pyproject.toml` and review each other's pull requests.
**Layout (U2 plan Q12 B, separate subfolders)**: C5 artifacts go in `aidlc-docs/construction/u2-cornell/c5-roster/`, and its plans in `aidlc-docs/construction/plans/u2-cornell-c5-roster-*.md`.
**Depends on**: U0 (models), U1 (`Database`, `JobTimeouts`, logging; PR #8 merged)
**Consumers**: U4 and U5 (`RosterRepository`), U6 (the roster-refresh job handler), U7 (`roster inspect-fields`, `roster snapshot`), and C4 (reads `Course.cross_listings`)

## Inputs
- `unit-of-work.md` (U2 responsibilities for C5) and `component-methods.md` (C5: `RosterClient`, `map_class`, `RosterRepository`, `RosterRefresher`)
- `requirements.md`: FR-5.2, FR-5.4, FR-7.3, FR-7.4, FR-7.5, NFR-1.2, NFR-2.6
- U2 stories where C5 contributes: US-1.2, 4.4, 4.5, 7.2, 7.3, 7.4 (`unit-of-work-story-map.md`)
- **Roster check of 2026-12-12**: 361 real SP27 classes (INFO, CS, PE, BIOG, STSCI). Findings are in the U0 code generation plan (Step 1) and `u0-contracts/code/code-summary.md`.
- U1's database handoff, section 11 (the refresh contract) and `logical-components.md` (the `Database` and `JobTimeouts` interface)
- U0 models: `Course`, `SectionGroup`, `Section`, `Meeting`, `CourseKey`

## Plan Steps
- [x] 1. Analyze the context (C5 responsibilities, roster check, U1 database interface and refresh contract, C4's use of cross-listings)
- [x] 2. Collect answers (letter plus reason, Team Standing Rule 3)
- [x] 3. Resolve any ambiguous answers
- [x] 4. Write `field-mapping.md`: the SP27 roster field mapping (FR-7.5), field by field, with every rule for parsing values (times, day patterns, dates, credits, TBA, async, cross-listings, text fields)
- [x] 5. Write `domain-entities.md`: `RawClass`, `FieldMap`, `SnapshotInfo`, `RefreshReport`, the storage model, and the interfaces
- [x] 6. Write `business-rules.md`: mapping, validation and skip rules, rate limit, refresh and swap rules, cross-listing resolution, repository reads
- [x] 7. Write `business-logic-model.md`: refresh flow, swap, reads, testable properties (PBT-01), example cases
- [x] 8. Check requirements and stories impact (Rule 1) and PBT-01, then present the completion message

---

# Questions

Answer each with a letter **plus a reason** (Team Standing Rule 3).

## Question 1
Which SP27 subjects should the snapshot hold?

A) **Every SP27 subject**, which is about 100 or more and takes 2–3 minutes per refresh at 1 request per second. Courses with no requirement selected search all offerings (FR-2.4), so a partial snapshot would silently miss courses. (Recommended)

B) Only the subjects the demo requirements and scenarios touch, such as INFO, CS, STSCI, and the business-minor subjects. This is faster, but searches without a requirement miss everything else.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: no-requirement searches cover all offerings (FR-2.4); a partial snapshot would miss courses

## Question 2
Which classes go into the snapshot?

A) **All undergraduate and graduate classes**, including independent study and research sections, which are mostly TBA and so never feasible in U3. The student decides what's appropriate, and graduate courses are often open to seniors. (Recommended)

B) Undergraduate only (`acadCareer = "UG"`)

C) Exclude independent study and research (`IND`, `RSC`) sections as well

D) Other (please describe after [Answer]: tag below)

[Answer]: A: seniors take grad courses; U3 already excludes TBA sections

## Question 3
What happens to a roster class that doesn't fit the U0 models, such as an unexpected catalog number format or a meeting time that can't be parsed?

A) **Skip that one class**, count it in the `RefreshReport` with a reason code (no free text and no course data in logs), and keep going. **Fail the whole refresh** (keep the previous snapshot) if more than 5% of classes are skipped or no classes come back at all. (Recommended)

B) Fail the whole refresh on any skipped class

C) Store it anyway with the bad fields cleared

D) Other (please describe after [Answer]: tag below)

[Answer]: A: one odd class shouldn't block the refresh; widespread failures mean a broken mapping

## Question 4
How should the snapshot be stored in Postgres?

A) **One row per course holding its U0 `Course` JSON** (`JSONB`), plus a few indexed columns (term, course ID, subject, catalog number) and a snapshot ID. A `roster_active` row points at the live snapshot, so the swap is one short `UPDATE` (U1 section 11), and the previous snapshot is kept for rollback. Reads validate through U0, so a bad row can't reach U3 or U4. (Recommended)

B) Normalized tables (courses, groups, sections, meetings): more SQL and more joins, with no current need for it

C) Other (please describe after [Answer]: tag below)

[Answer]: A: one short UPDATE swap meets U1's lock rule; U0 validates reads; previous snapshot kept

## Question 5
Who owns the migration that creates the roster tables?

A) **A new `0005_roster.sql` in U1's migrations folder**, so there is one ordered `schema_migrations` history and one migrate Lambda. Saksham reviews it as the U1 owner. Grants follow `0004_app_grants.sql`. (Recommended)

B) A separate migrations folder for U2, which needs a second runner and a second ordering

C) Other (please describe after [Answer]: tag below)

[Answer]: A: one ordered migration history and runner; Saksham reviews as U1 owner

## Question 6
FR-7.3 says "Live lookups fill gaps". How should C5 fill a gap?

A) **The request path never calls Cornell.** Gaps (subjects that failed in the last refresh) are carried forward from the previous snapshot and retried by the next refresh. Reasons: the roster API searches by subject, so a course ID alone can't be looked up live; up to 10 MCP Lambdas plus the job couldn't share the 1-request-per-second limit (FR-7.4); and a live fetch would eat into the 60-second budget. **This changes FR-7.3's wording, so under Rule 1 the requirement edit is proposed for your approval.** (Recommended)

B) Allow a request-path live fetch of one subject when that subject is missing from the snapshot, behind a database-coordinated 1-request-per-second limiter and a 5-second budget

C) Other (please describe after [Answer]: tag below)

[Answer]: A: the API can't look up by course ID and Lambdas can't share 1 req/s; approve the FR-7.3 wording change

## Question 7
When some subjects fail during a refresh, what goes live?

A) **Per subject.** Subjects fetched successfully get new data, and failed subjects carry their previous rows forward. The refresh fails entirely (previous snapshot kept) if more than 10% of subjects fail or the subject list itself can't be fetched. The report lists the failed subjects. (Recommended; it stays fresh without losing courses.)

B) All or nothing: any failed subject keeps the whole previous snapshot

C) Other (please describe after [Answer]: tag below)

[Answer]: A: stays fresh without losing courses; a widespread failure still keeps the previous snapshot

## Question 8
How should cross-listings be handled? The roster gives each listing its own course ID, links them through `simpleCombinations`, and also uses those links for 4xxx/6xxx co-meeting pairs.

A) **C5 stores each listing as its own `Course`**, with links in `cross_listings` (as U0 decided), and provides `resolve_cross_listing(term, key)` plus `linked_listings(term, course_id)` for the whole group. C5 never merges listings. U4 picks which listing to show; C4 already matches a rule through any linked key. Co-meeting pairs are treated the same, because they share meetings. (Recommended)

B) C5 merges each group into one `Course`, which conflicts with U0's one-ID-per-listing decision

C) Other (please describe after [Answer]: tag below)

[Answer]: A: matches U0's one-ID-per-listing decision; C4 already matches through linked listings

## Question 9
How do we stop two refreshes from running at once, for example the scheduled job and `coursefit-admin roster snapshot` from U7?

A) **A Postgres advisory lock** taken at the start of a refresh. A second refresh exits right away with "already running". This keeps the 1-request-per-second limit global across the Lambda and the CLI. (Recommended)

B) Rely on reserved concurrency of 1 for the job Lambda, which doesn't cover the CLI

C) Other (please describe after [Answer]: tag below)

[Answer]: A: only option that also covers the admin CLI, so 1 req/s holds everywhere

## Approval
**Functional Design approved 2026-12-13**: A: the field mapping comes from 361 real SP27 classes, and every answer is reflected in the design.
