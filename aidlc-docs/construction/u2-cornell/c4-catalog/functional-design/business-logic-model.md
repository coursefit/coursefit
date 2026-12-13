# U2 Cornell, C4 Catalog Rules: Business Logic Model

Entities are in [domain-entities.md](domain-entities.md) and rules (BR-C4-…) in [business-rules.md](business-rules.md).

## 1. Interface

```python
# runtime (coursefit_cornell.catalog)
class RuleCatalog(Protocol):
    def list_supported(self, catalog_year: str) -> list[RequirementSummary]
    def get(self, requirement_id: str) -> RequirementRule | None             # verified only
    def eligible_course_ids(self, rule: RequirementRule) -> set[CourseKey]   # explicit keys (Q6, unchanged)
    def match(self, rule: RequirementRule, course: Course,
              overrides: Mapping[str, bool]) -> RuleMatch                      # matched?, assumptions
class FileRuleCatalog(RuleCatalog):
    @classmethod
    def from_file(cls, path: Path) -> "FileRuleCatalog"                       # load_rule_file, keep verified

def load_rule_file(path: Path) -> RuleFile                                    # validates; raises RuleFileError
def dump_rule_file(rule_file: RuleFile) -> str                                # canonical YAML (BR-C4-SC-6)

# offline (coursefit_cornell.catalog.scraper)
def scrape_program(html: str, source_url: str, program: ProgramId) -> list[CandidateRule]   # pure; no network
def merge_candidates(existing: RuleFile, program: ProgramId,
                     candidates: list[CandidateRule]) -> tuple[RuleFile, MergeReport]
```

Changes from `component-methods.md` (recorded there, Team Standing Rule 2):
- `scrape_program(url)` becomes `scrape_program(html, source_url, program)`, because the catalog site blocks automated requests (BR-C4-SC-1). U7's `catalog scrape` reads the saved file and passes its text.
- Added `merge_candidates`, `dump_rule_file`, and `FileRuleCatalog.from_file`.
- `load_rule_file` returns the whole file (it no longer "drops unverified" itself). `FileRuleCatalog` keeps only verified rules (BR-C4-VF-1), and `catalog check` needs to see all of them.

## 2. Algorithms

### Startup: `FileRuleCatalog.from_file(path)`
1. `load_rule_file(path)`: read at most 1 MiB, parse with the safe loader, validate into `RuleFile` (BR-C4-LD-1 to LD-7). Any error raises `RuleFileError`, and the service stops (LD-8).
2. Keep rules with `status == verified`. Log `catalog_rules_loaded` with `verified_count`, `unverified_count`, `removed_count`, and `rules_sha256` (NFR C4-NFR-O1; on failure, `catalog_rule_file_invalid` with the exception type and frames only).
3. Build an index `id → rule` and the sorted summary list (BR-C4-VF-3). After this, the object is immutable.

### `list_supported(catalog_year)`
Return the precomputed summaries if `catalog_year == "2026-27"`, otherwise `[]`.

### `get(requirement_id)`
Look up the verified index. Return `None` if the ID is absent (BR-C4-VF-2). An ID that fails BR-ID-5 is rejected earlier, at U0's input validation.

### `match(rule, course, overrides)`
1. Own key: `CourseKey(course.subject, course.catalog_number)`. If it is in the rule's entries, `entry` is that entry and `via = False`.
2. Otherwise, the cross-listing keys of `course` that appear in the rule's entries and aren't in `review.own_listing_only`, smallest first. If there is one, use it and set `via = True` (BR-C4-MT-2).
3. No entry: return `RuleMatch(matched=False)` (MT-3).
4. Effective conditions = scraped rule conditions, `review.conditions`, scraped entry conditions, and `review.entry_conditions` for the entry (AS-1).
5. If `unique_credit` is effective and `overrides.get(key) is False` for `key = unique_credit__{entry}`: return `matched=False`, `excluded_by=key`, and the `unique_credit` assumption only (AS-4).
6. Otherwise, build the assumptions from the templates in the order of AS-6, adding `cross_listing` if `via` and `courses_required` if set. Return `matched=True`.

`match` costs a set lookup per key, with no I/O. U4 calls it for every candidate on each turn, so filtering 500 candidates takes well under 1 ms of the NFR budget.

### Offline: `catalog scrape` (U7) → `scrape_program` → `merge_candidates`
1. The operator opens the program page in a browser and saves it (HTML only). U7 reads the file as UTF-8.
2. `scrape_program` parses it with Beautiful Soup, reads the edition and normalizes it to `2026-27` (`CatalogYearMismatchError` if it is missing or different), takes only the Curriculum tab, finds its requirement-list blocks (`NotACatalogPageError` if there are none), and extracts each candidate (BR-C4-SC-2) with its normalized-text hash (SC-3).
3. `merge_candidates` applies SC-4 per program and returns the new file and the report.
4. U7 writes `dump_rule_file(new)` to `rules/2026-27.yaml` and prints the report. The operator opens a PR. A reviewer compares each changed rule with the published page, records any condition the scraper can't see (or a mapped footnote) in the rule's `review` block with its `basis`, lists handled footnotes in `review.dismissed_notes`, and sets `status: verified` with `verified_by` and `verified_on` (FR-7.2, BR-C4-SC-8).

## 3. Example cases (required tests)

| Case | Input | Expected |
|---|---|---|
| S4, unsupported requirement | `get("is-ba.approved-electives")` (not in the file, or present but `unverified`) | `None`. `list_supported` doesn't contain it. |
| S8, assumption stated | Rule `business-minor.financial-accounting` with `unique_credit`. Course AEM 2210, no overrides. | `matched=True`. One assumption, key `unique_credit__aem_2210`, `overridable=True`. |
| S8, override | Same, with overrides `{"unique_credit__aem_2210": False}` | `matched=False`, `excluded_by="unique_credit__aem_2210"`. HADM 2230 in the same rule is still matched. |
| Override true | Overrides `{"unique_credit__aem_2210": True}` | Same as no override |
| Advisor reminder | IS BA concentration rule listing INFO 4940 with entry condition `advisor_approval` | `matched=True`, reminder `advisor_approval__info_4940`, `overridable=False`. Other listed courses have no such reminder. |
| Cross-listing (synthetic data) | Rule lists AEM 2210. A test listing XYZ 2210 with `cross_listings=(AEM 2210,)`. | `matched=True`, `via_cross_listing=True`, `matched_key=AEM 2210`, reminder `cross_listing__aem_2210`. The override key is still `unique_credit__aem_2210`. |
| Not listed | Course CS 2110 against Introductory Programming | `matched=False`, no assumptions |
| Own listing only | Rule lists INFO 3152 with `review.own_listing_only: [INFO 3152]`. Course CS 3152 with `cross_listings=(INFO 3152,)`; course INFO 3152. | CS 3152: `matched=False`. INFO 3152: `matched=True`. |
| Choose N | Rule with `courses_required: 2` | The match includes reminder `courses_required__…` |
| Fail closed | A file with an unknown condition kind, a duplicate ID, a verified rule without `verification`, an `http://` URL, or a verified rule with `unmapped_notes` | `RuleFileError` naming the rule and field |
| Unverified dropped | A valid file with 3 verified and 2 unverified rules | 3 summaries. The log reports 2 dropped. |
| Rescrape unchanged | Scrape the same saved HTML twice and merge | Byte-identical file. The report lists all rules as unchanged. |
| Rescrape changed | Saved HTML with one course added to a verified category | That rule becomes `unverified`, its verification is cleared, and its ID is kept |
| Category removed | Saved HTML without a category that is in the file | That rule becomes `removed_from_source`, and `get` returns `None` |
| Challenge page | HTML of the bot-challenge response (empty body or no list tables) | `NotACatalogPageError` |
| Range category | IS BA Approved Electives block (9 listed courses, plus "INFO 3000-level or higher" and "Except for INFO 4910, INFO 4997, and INFO 4998.") | A candidate with the listed courses and both texts as unmapped notes. It can't be verified (BR-C4-LD-7). *(Code Generation Step 13: the saved page lists courses as well as the range.)* |
| Review condition survives a rescrape | Verified Financial Accounting with `review.conditions: unique_credit` (basis "Overview tab, unique credit paragraph"); saved HTML adds a course to the table | Rule `unverified`, new course list, `review` unchanged; `match` on AEM 2210 still gives the `unique_credit` assumption |
| Orphaned review entry condition | `review.entry_conditions` on a course that the changed page no longer lists | That item is dropped and listed in `MergeReport.orphaned_review_conditions`; the rest of `review` is kept |
| Dismissed note | `review.dismissed_notes` holds a footnote's text; rescrape of a changed page | The footnote isn't in the new `unmapped_notes` |
| Curriculum tab only | The IS BA fixture | No candidate comes from the Overview tab's affiliation tables; every candidate's block is inside `#curriculumtextcontainer` |
| Catalog year | The fixtures ("2026-2027 Edition") | Candidates carry `2026-27`. The same HTML with "2027-2028 Edition" raises `CatalogYearMismatchError`. |

## 4. Testable properties (PBT-01 analysis)

| Category | Property | Rule |
|---|---|---|
| Round-trip | `load(dump(f)) == f` for every valid `RuleFile` | **PBT-02** |
| Idempotence | `merge(merge(f, c), c) == merge(f, c)`. `dump` of the result is byte-identical. | PBT-04 (advisory, included) |
| Commutativity | Shuffling the candidate list doesn't change the merge result | Commutativity (advisory, included) |
| Invariant (verified only) | Every ID in `list_supported` has `get(id) is not None`, and that rule is verified in the file. No unverified ID is ever returned. | **PBT-03** |
| Invariant (merge safety) | After a merge, no rule is `verified` if its `source_hash` differs from its value before the merge. IDs that existed before still exist. | **PBT-03** |
| Invariant (review preserved) | After any merge, every rule's `review` equals its value before the merge, minus only entry conditions and `own_listing_only` keys whose course left the list, and those are exactly the ones reported as orphaned | **PBT-03** |
| Oracle | `match(r, c, {}).matched == (own key ∈ keys(r) or any(x ∈ keys(r) − own_listing_only(r) for x in c.cross_listings))`, against a one-line reference | PBT-05 (advisory, included) |
| Metamorphic | Adding overrides never turns `matched` from False to True. Only `unique_credit` keys set to False change the result. | **PBT-03** |
| Invariant (keys) | Every produced assumption key matches U0 BR-PL-5, and the keys of one result are unique | **PBT-03** |
| Invariant (hash) | `source_hash` is unchanged by whitespace, attribute, or script changes to the block, and changes when any course key changes | **PBT-03** |

`scrape_program`'s HTML parsing is checked by example tests on the committed saved pages, not by generated HTML: generated HTML would test the generator rather than the real page structure (PBT-10).

**Generators (PBT-07)**: strategies for `CourseKey`s, `RuleCondition`s, `RequirementRule`s (verified and not), and whole `RuleFile`s honoring BR-C4-LD-2 to LD-7. Courses reuse `coursefit_contracts.testing.strategies`, with cross-listings drawn from the rule's keys about half the time so matches are common. Hypothesis profiles and seeds follow U0 (PBT-08, PBT-09).

## 5. Notes for other units
- **U4 (Sai)**: `eligible_course_ids` keeps its signature (Q6). Resolve the keys to `CourseId`s through C5, and run `match` on every candidate before ranking, because only `match` applies overrides and cross-listings. Copy `RuleMatch.assumptions` into `Recommendation.assumptions`. For S8, the plan's `assumption_overrides` become the `Mapping[str, bool]` passed to `match`.
- **U5 (Uday)**: `get` returning `None` for a stored plan's `requirement_id` means the rule was unverified after the plan was made. Treat it as unsupported (S4 handling) and keep the plan.
- **U7 (Saksham)**: `catalog scrape --program is-ba --html <saved file>` and `catalog check` (BR-C4-LD-9).
- **C5 (Aryan)**: no runtime dependency. C4 relies on `Course.cross_listings` being filled from `simpleCombinations` as U0 describes.
