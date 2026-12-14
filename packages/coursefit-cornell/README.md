# coursefit-cornell (U2 Cornell)

Cornell data for CourseFit.

- **C4 Catalog Rules** (`coursefit_cornell.catalog`, owner Saksham Diwan): verified requirement rules from `rules/2026-27.yaml`, requirement matching with assumptions and overrides, and the offline scraper that reads browser-saved catalog pages. Design: `aidlc-docs/construction/u2-cornell/c4-catalog/`.
- **C5 Roster Data** (`coursefit_cornell.roster`, owner Aryan Patel): the SP27 Class Roster as U0 `Course` models, kept in a Postgres snapshot that swaps atomically and read from a per-instance cache. Design: `aidlc-docs/construction/u2-cornell/c5-roster/`.

## C4: using the catalog (U4, U5, U6)

```python
from coursefit_cornell.catalog import FileRuleCatalog, RuleFileError

catalog = FileRuleCatalog.from_file(Path("rules/2026-27.yaml"))  # U6, once per cold start
catalog.list_supported("2026-27")       # -> list[RequirementSummary], verified rules only
rule = catalog.get("business-minor.financial-accounting")      # None if unknown or unverified
keys = catalog.eligible_course_ids(rule)                        # listed CourseKeys (resolve via C5)
result = catalog.match(rule, course, overrides)                 # -> RuleMatch
```

- **Only verified rules exist at runtime.** `get` returns `None` for an unverified or removed rule, so a stored plan pointing at one is treated as unsupported (S4).
- **Always call `match` before ranking.** It is the only call that applies cross-listings, `own_listing_only` and overrides. Copy `RuleMatch.assumptions` into the recommendation.
- **Overrides** are the plan's `assumption_overrides` as `{key: bool}`. Only a `unique_credit__…` key set to `False` changes a result: the course stops counting (`excluded_by`). Every other condition is a reminder that can't be overridden.
- **A bad file stops startup.** `from_file` raises `RuleFileError` (log event `catalog_rule_file_invalid`). On success it logs `catalog_rules_loaded` with the verified, unverified and removed counts and the file's SHA-256. Messages never quote file contents.
- Tests use `FileRuleCatalog.from_rules([...])`. Hypothesis strategies come with the `testing` extra: `coursefit_cornell.testing.strategies`.

## C4: updating the rule file (until U7's `catalog scrape` exists)

The catalog site blocks automated requests, so the scraper only reads pages saved from a browser and never fetches anything.

1. Open the program page (`https://catalog.cornell.edu/programs/information-science-ba/` or `.../business-minor/`) in a browser. Save it with **Save Page As → Web Page, HTML Only**.
2. Merge it into the file:

   ```bash
   uv run python -c "
   from pathlib import Path
   from coursefit_cornell.catalog.scraper import scrape_into_file
   print(scrape_into_file(Path('saved.html'), 'is-ba', Path('rules/2026-27.yaml')))"
   ```

   The scraper reads only the page's Curriculum tab. The merge matches categories by `source_heading`:
   - an unchanged category keeps its review and verification;
   - a changed category goes back to `unverified` but keeps its `review` block;
   - a missing category becomes `removed_from_source`.

   The printed `MergeReport` lists each case, plus any review items dropped because their course left the list.
3. Review in a PR. Compare each rule with the published page. Then:
   - add conditions the page states in prose to `review` (with a `basis`);
   - list the footnotes you've handled in `review.dismissed_notes`;
   - set `status: verified` with `verification`.

   Edit only `review`, `status`, `verification`, an unverified rule's `id`, and `source_heading` (BR-C4-SC-8). Keep the file's exact formatting: `test_catalog_rule_file.py` fails the build if it isn't the writer's output.

## C5: reading the roster (U4, U5, U6)

```python
from coursefit_cornell.roster import PostgresRosterRepository, InMemoryRosterRepository

roster = PostgresRosterRepository(db)                   # U6, one per Lambda instance (holds the cache)
courses = await roster.all_courses("SP27")             # every course in the active snapshot
course = await roster.get_course("SP27", "358546-1")    # None if not in the snapshot
course_id = await roster.resolve_cross_listing("SP27", key)   # any listing key -> course ID
others = await roster.linked_listings("SP27", course_id)      # the other listings of that course
info = await roster.snapshot_info("SP27")               # id, created_at, counts; None before the first refresh
```

- **Reads never call Cornell.** If a course isn't in the snapshot, it isn't offered.
- **Each read checks which snapshot is active** with one primary-key lookup. The cache reloads when that changes. On a new instance the first read loads about 4,000 courses (about 0.7 s locally); later reads take under a millisecond.
- **Tests use `InMemoryRosterRepository(courses)`.** It follows the same rules with no database. The trimmed real SP27 fixtures are in `tests/fixtures/roster/` (see its README). Strategies for raw roster classes are in `coursefit_cornell.testing.roster_strategies`.

## C5: refreshing the snapshot (U6 job, U7 CLI)

```python
from datetime import timedelta
from coursefit_cornell.roster import AdvisoryLock, RosterClient, RosterRefresher

client = RosterClient()                                 # ≤1 request/s, generic User-Agent
try:
    report = await RosterRefresher(client, PostgresRosterRepository(db), lock=AdvisoryLock(db)).refresh(
        "SP27", deadline=timedelta(minutes=9)           # the job's remaining time
    )
finally:
    await client.aclose()
report.outcome   # swapped | failed_kept_previous | already_running; counts only, no course data
```

- **A refresh reads about 174 pages** (subjects plus one search per subject) and takes about 3 minutes.
- **A subject that fails keeps its previous courses** (carry forward), and the next refresh retries it.
- **The refresh keeps the previous snapshot** if more than 10% of subjects fail, more than 5% of classes can't be mapped, or no courses come back.
- **Only one refresh runs at a time** (Postgres advisory lock). A second one returns `already_running`.
- **Logs and metrics are counts only:** `roster_refresh_finished`, `roster_refresh_outcome` and related metrics. Course data is never logged.
- **The field mapping is recorded** in `aidlc-docs/construction/u2-cornell/c5-roster/functional-design/field-mapping.md` (`FIELD_MAP_VERSION`). If Cornell changes the format, the skipped-class threshold stops the swap.

## Known limitations

- **Bulleted required courses are not scraped.** The scraper reads course-list tables only. IS BA Interactive Technologies lists its "Required Course" (CS 2110) as a bulleted list, so it is missing from the file. **No Interactive Technologies rule should be verified.** The CI guard test enforces this.
- **No ranges.** A category stated as a range, like Approved Electives ("INFO 3000-level or higher"), keeps the range as an unmapped note and can't be verified (lists only, FD CQ1).
- **"Choose N" is a reminder.** CourseFit has no academic history, so `courses_required` produces a reminder and isn't enforced.
- **Only one catalog year:** 2026-27.
- **C5 only knows SP27.** `Term` is `"SP27"` in U0, and the field mapping is recorded for that roster.

Test fixtures for the scraper are in `tests/fixtures/catalog/` (see its README).
