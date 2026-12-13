# U2 Cornell, C4 Catalog Rules: Domain Entities

Package: `packages/coursefit-cornell`, module `coursefit_cornell.catalog` (runtime) and `coursefit_cornell.catalog.scraper` (offline). C5 Roster Data is designed separately in `../../c5-roster/functional-design/` (plan Q12).

Every model is a Pydantic v2 model, **frozen**, with **`extra="forbid"`** and lists stored as **tuples**, following U0. Rule IDs such as BR-C4-LD-1 are in [business-rules.md](business-rules.md). Algorithms are in [business-logic-model.md](business-logic-model.md).

Decisions referenced: Q1–Q12 in `aidlc-docs/construction/plans/u2-cornell-c4-catalog-functional-design-plan.md`, and CQ1 in the clarification file next to it.

---

## 1. Types reused from U0 (`coursefit_contracts`)

| Type | Used for |
|---|---|
| `CourseKey` (`subject`, `catalog_number`) | Each course a rule lists, and the joins to roster `Course`s |
| `Course` (`subject`, `catalog_number`, `cross_listings`, …) | The input to `match` |
| `RequirementId` | Rule IDs (BR-ID-5: `^[a-z0-9][a-z0-9._-]{0,63}$`) |
| `CatalogYear` | `Literal["2026-27"]` |
| `RequirementSummary` | `id`, `program`, `category`, `catalog_year`, `source_url`, as returned by `list_supported` |
| `Assumption` | `key`, `statement`, `course_id`, `requirement_id`, `overridable`, as produced by `match` |
| `AssumptionOverride` | `key`, `holds`, stored on the plan. The caller turns them into the `Mapping[str, bool]` that `match` takes. |

No U0 model changes are needed.

---

## 2. Rule file models (`coursefit_cornell.catalog.models`)

The rule file is `rules/2026-27.yaml` at the repository root. It is version-controlled and reviewed in pull requests (FR-7.1, FR-7.2).

```text
RuleFile
  programs: Program (one per supported program page)
  rules: RequirementRule (one per category)
    courses: CourseEntry                (scraped)
      conditions: RuleCondition         (scraped footnotes on that course)
    conditions: RuleCondition           (scraped, apply to every course in the category)
    review: Review                      (written only by reviewers; the scraper never changes it)
      conditions: ReviewCondition       (category-wide, with where the reviewer found it)
      entry_conditions: ReviewEntryCondition (one course, with where the reviewer found it)
      dismissed_notes: str              (footnote text the reviewer decided needs no condition)
```

**Scraped fields versus the review block** (decided 2026-12-13 at the start of Code Generation; BR-C4-SC-8). Everything outside `review` is owned by the scraper and is replaced when the page changes. Reviewer additions live only in `review`, so a rescrape never erases them. For example, `unique_credit` on Business minor Financial Accounting comes from prose on the Overview tab, not from a table footnote, so the reviewer records it in `review.conditions`.

### RuleFile
| Field | Type | Notes |
|---|---|---|
| `schema_version` | `Literal[1]` | Increases only with an incompatible schema change |
| `catalog_year` | `CatalogYear` | One file per catalog year |
| `programs` | `tuple[Program, ...]` | Unique `id`s |
| `rules` | `tuple[RequirementRule, ...]` | Unique `id`s; sorted by `id` when written (BR-C4-SC-6) |

### Program
| Field | Type | Notes |
|---|---|---|
| `id` | `ProgramId` | `Literal["is-ba", "business-minor"]` for the MVP (Q11). Adding a program is a schema change reviewed in a PR. |
| `name` | `str` | Display name, for example `Information Science BA`. Becomes `RequirementSummary.program`. |
| `source_url` | `HttpsUrl` | The program page; host must be `catalog.cornell.edu` (BR-C4-LD-4) |

### RequirementRule (one requirement category)
| Field | Type | Notes |
|---|---|---|
| `id` | `RequirementId` | `{program}.{category-slug}`, for example `business-minor.financial-accounting` (Q11). Assigned once, never regenerated (BR-C4-ID-2). |
| `program` | `ProgramId` | Must name a `Program` in the file |
| `category` | `str` | Display name from the page heading, 1–120 printable characters (BR-C4-LD-5) |
| `source_heading` | `str` | The normalized heading path the scraper matched, parts joined by ` | ` (for example `Core Requirements | Financial Accounting`), 1–200 characters. The merge uses it to find the rule again (BR-C4-SC-4). |
| `source_url` | `HttpsUrl` | Page URL, optionally with a `#fragment` for the category |
| `source_hash` | `SourceHash` | `sha256:` plus 64 lowercase hex characters, from the normalized category block (BR-C4-SC-3, Q7) |
| `status` | `RuleStatus` | `verified`, `unverified`, or `removed_from_source` (Q8) |
| `verification` | `Verification \| None` | Required when `status` is `verified`, and must be absent otherwise (BR-C4-LD-6) |
| `courses_required` | `int \| None` | "Choose N" quantity, 1–20, shown as information only (Q2, BR-C4-AS-5) |
| `courses` | `tuple[CourseEntry, ...]` | Unique keys; **explicit list only** (CQ1, Q1 = B). At least one when `verified`; may be empty while unverified, for a range category such as IS BA Electives (BR-C4-LD-7). *(Changed in Code Generation Step 2, 2026-12-13, Team Standing Rule 2.)* |
| `conditions` | `tuple[RuleCondition, ...]` | Category-wide conditions; unique `kind`s |
| `unmapped_notes` | `tuple[str, ...]` | Footnote text the scraper couldn't map to a condition kind, minus any in `review.dismissed_notes`. A rule with any unmapped note can't be verified (BR-C4-LD-7). |
| `review` | `Review` | Reviewer additions (below). Defaults to empty, and is omitted from the file when empty. |

### Review (reviewer-owned; BR-C4-SC-8)
| Field | Type | Notes |
|---|---|---|
| `conditions` | `tuple[ReviewCondition, ...]` | Category-wide conditions the scraper can't see, for example `unique_credit` from Overview prose |
| `entry_conditions` | `tuple[ReviewEntryCondition, ...]` | Conditions on one listed course |
| `dismissed_notes` | `tuple[str, ...]` | Exact normalized footnote texts the reviewer decided don't affect matching. The merge removes them from `unmapped_notes`, so the decision survives a rescrape. |
| `own_listing_only` | `tuple[CourseKey, ...]` | Listed courses that count **only under their own listing**, never through a cross-listing. Example: the IS BA footnote "Students must take the INFO version of INFO 3152. CS 3152 does not count towards the major." Each key must be one of the rule's `courses` (BR-C4-LD-10, MT-2). *(Changed in Code Generation Step 2, 2026-12-13, Team Standing Rule 2.)* |

`ReviewCondition`: `condition: RuleCondition`, `basis: str`. `ReviewEntryCondition`: `key: CourseKey`, `condition: RuleCondition`, `basis: str`. `basis` says where on the published page the reviewer found the condition, for example `Overview tab, unique credit paragraph` (1–120 printable characters, BR-C4-LD-5). It is for reviewers only and is never shown to students. An entry condition's `key` must be one of the rule's `courses` (BR-C4-LD-10).

### CourseEntry
| Field | Type | Notes |
|---|---|---|
| `key` | `CourseKey` | Written in YAML as `"AEM 2210"` (subject, one space, catalog number) |
| `conditions` | `tuple[RuleCondition, ...]` | Footnotes on this course only, for example `advisor_approval` on INFO 4940 |

### RuleCondition (Q4, amended)
A closed set. Any other `kind` fails validation (BR-C4-LD-3).

| `kind` | Parameter | Overridable | Meaning |
|---|---|---|---|
| `unique_credit` | none | **Yes** | The course must not also count toward the student's major or another minor (no double counting) |
| `letter_grade` | none | No | Must be taken for a letter grade |
| `minimum_grade` | `grade`: one of `A+` … `D-` | No | Must be passed with at least this grade |
| `taken_at_cornell` | none | No | Must be taken at Cornell, not transferred |
| `advisor_approval` | none | No | Only advisor-approved topics count, for example INFO 4940 Special Topics |

Only `unique_credit` can be overridden. The other kinds are **reminders**: they become `Assumption`s with `overridable=False` (BR-C4-AS-2).

### Verification (Q7)
| Field | Type | Notes |
|---|---|---|
| `verified_by` | `str` | Reviewer's GitHub handle, `^[A-Za-z0-9-]{1,39}$` |
| `verified_on` | `date` | The review date |

The verified content is pinned by the rule's own `source_hash`. Verification is valid only for that hash (BR-C4-SC-5).

---

## 3. Runtime result (`coursefit_cornell.catalog`)

### RuleMatch
| Field | Type | Notes |
|---|---|---|
| `matched` | `bool` | Whether the course counts toward the category after overrides |
| `matched_key` | `CourseKey \| None` | The rule entry that matched. It is the course's own key or one of its cross-listings (BR-C4-MT-2). It is set even when an override excludes the course. |
| `via_cross_listing` | `bool` | True if `matched_key` is not the course's own key |
| `excluded_by` | `str \| None` | The override key that made a listed course not count, for example `unique_credit__aem_2210` |
| `assumptions` | `tuple[Assumption, ...]` | Stated assumptions and reminders, in a fixed order (BR-C4-AS-6). Empty when the course isn't listed. |

---

## 4. Offline scraper models (`coursefit_cornell.catalog.scraper`)

### CandidateRule
What `scrape_program` extracts for one category before the merge. It has the scraped content fields of `RequirementRule` (`program`, `category`, `source_heading`, `source_url`, `source_hash`, `courses_required`, `courses`, `conditions`, `unmapped_notes`), plus `catalog_year` (normalized from the page, BR-C4-SC-2). It has no `id`, `status`, `verification`, or `review`. The merge assigns or keeps those (BR-C4-SC-4).

### MergeReport
What a rescrape changed, printed by U7's `catalog scrape`: `added`, `unchanged`, `reset_to_unverified`, `removed_from_source` (each a tuple of `RequirementId`, sorted), and `orphaned_review_conditions`: an `OrphanedReviewItem` `(rule_id, key, kind)` for each review entry condition or `own_listing_only` key dropped because its course left the list. `kind` is the condition kind, or `own_listing_only` (BR-C4-SC-4; Code Generation Step 9).

---

## 5. Exceptions

| Exception | Raised by | Meaning |
|---|---|---|
| `RuleFileError` | `load_rule_file` | The file can't be read or fails validation. The message holds only the rule ID (when known), the field path, and the error type, never a value from the file (NFR Design Q4, `nfr-design-patterns.md` §5). The service doesn't start (Q9). |
| `NotACatalogPageError` | `scrape_program` | The HTML has no Curriculum tab or no requirement-list tables in it, for example a saved bot-challenge page or the wrong page (BR-C4-SC-1, SC-2) |
| `CatalogYearMismatchError` | `scrape_program`, `merge_candidates` | The page's edition isn't the rule file's catalog year (for example a saved 2027-2028 page merged into `2026-27`), or the edition text is missing (BR-C4-SC-2) |
| `ScrapeConflictError` | `merge_candidates` | Two candidates in one program would get the same ID or the same `source_heading`. The reviewer resolves it by hand. |

`get` and `match` raise nothing for normal input: an unknown or unverified ID gives `None`, and an unlisted course gives `matched=False`.
