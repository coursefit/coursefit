# coursefit-cornell (U2 Cornell)

Cornell data for CourseFit.

- **C4 Catalog Rules** (`coursefit_cornell.catalog`, owner Saksham Diwan): verified requirement rules from `rules/2026-27.yaml`, requirement matching with assumptions and overrides, and the offline scraper that reads browser-saved catalog pages. Design: `aidlc-docs/construction/u2-cornell/c4-catalog/`.
- **C5 Roster Data** (`coursefit_cornell.roster`, owner Aryan Patel): to be added.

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

## Known limitations

- **Bulleted required courses are not scraped.** The scraper reads course-list tables only. IS BA Interactive Technologies lists its "Required Course" (CS 2110) as a bulleted list, so it is missing from the file. **No Interactive Technologies rule should be verified.** The CI guard test enforces this.
- **No ranges.** A category stated as a range, like Approved Electives ("INFO 3000-level or higher"), keeps the range as an unmapped note and can't be verified (lists only, FD CQ1).
- **"Choose N" is a reminder.** CourseFit has no academic history, so `courses_required` produces a reminder and isn't enforced.
- **Only one catalog year:** 2026-27.

Test fixtures for the scraper are in `tests/fixtures/catalog/` (see its README).
