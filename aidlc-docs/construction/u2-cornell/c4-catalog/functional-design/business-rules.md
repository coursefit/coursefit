# U2 Cornell, C4 Catalog Rules: Business Rules

The runtime part (`RuleCatalog`) is pure once loaded: no network, no clock, and no mutable state after startup. The offline part reads files that an operator saved and writes the rule file. It never fetches catalog.cornell.edu (BR-C4-SC-1).

Decisions: Q1–Q12 in `u2-cornell-c4-catalog-functional-design-plan.md`, CQ1 in its clarification file.

## Identifiers (Q11)
- **BR-C4-ID-1**: A rule ID is `{program}.{slug}`. `program` is `is-ba` or `business-minor`. `slug` is the category heading lowercased, with every run of characters outside `[a-z0-9]` replaced by one hyphen and leading or trailing hyphens removed. For example, "Financial Accounting" becomes `business-minor.financial-accounting`, and "Introductory Programming" becomes `is-ba.introductory-programming`, which a reviewer may shorten to `is-ba.intro-programming` before it is first verified (BR-C4-ID-2). The full ID must match BR-ID-5 (at most 64 characters). If it is longer, the slug is cut at a hyphen so the ID fits.
- **BR-C4-ID-2**: An ID is assigned once, when the merge first adds a rule, and is never regenerated. If the heading is later reworded, the ID stays the same (BR-C4-SC-4). A reviewer may shorten a new rule's ID before it is first verified. After that, the ID is fixed, because stored plans refer to it.
- **BR-C4-ID-3**: An ID is never reused for a different category, even after its rule is `removed_from_source`.

## Loading and validation (Q9: fail closed)
- **BR-C4-LD-1**: The file is parsed with a safe YAML loader (no custom tags or object construction) and then validated against the `RuleFile` model. File size is capped at 1 MiB.
- **BR-C4-LD-2**: Rule IDs are unique within the file. Within a program, `source_heading`s are unique. Course keys are unique within a rule. Condition kinds are unique within each list.
- **BR-C4-LD-3**: A condition `kind` outside the fixed set is an error. `minimum_grade` needs a `grade` from the fixed letter-grade list. The other kinds take no parameter.
- **BR-C4-LD-4**: Every `source_url` is `https`, on host `catalog.cornell.edu`, and every rule's URL starts with its program's `source_url`.
- **BR-C4-LD-5**: Text fields (`category`, `source_heading`, `name`, review `basis`) are 1–120 printable characters, and note texts (`unmapped_notes`, `review.dismissed_notes`) 1–500 printable characters (real footnotes reach 116; Code Generation Step 2), after NFC normalization and whitespace collapsing, with no control characters or angle brackets. Subjects are 2–6 uppercase letters, and catalog numbers are 4 digits with an optional trailing uppercase letter.
- **BR-C4-LD-6**: `verification` is present exactly when `status` is `verified`.
- **BR-C4-LD-7**: A rule with any `unmapped_notes`, or with no `courses`, can't be `verified` (an unverified range category keeps an empty list; Code Generation Step 2). The reviewer handles each note in the `review` block, never by editing scraped fields: a note that sets a condition becomes a `review.conditions` or `review.entry_conditions` item, and its text is added to `review.dismissed_notes`; a note that doesn't affect matching is only added to `review.dismissed_notes`. The merge then removes it from `unmapped_notes` (BR-C4-SC-4).
- **BR-C4-LD-10 (review block)**: Each `review.entry_conditions` key and each `review.own_listing_only` key is one of the rule's `courses` (no repeats in `own_listing_only`). Review conditions use the same fixed kinds (LD-3). Scraped and review conditions together count toward the 20-condition limit (C4-NFR-L4). A `minimum_grade` from the page and one from the review with different grades is an error, because the reviewer must decide which one holds.
- **BR-C4-LD-8**: Any violation of BR-C4-LD-1 to LD-7 or LD-10 stops loading with a `RuleFileError`, and the service doesn't start. Valid rules that aren't `verified` are dropped from the runtime catalog, and the startup log records only their count.
- **BR-C4-LD-9**: The same validation backs U7's `catalog check`, which also fails when a program has fewer than 2 or more than 3 verified rules (US-7.3, Q10). That check runs in CI, so a bad file is caught before deploy.

## Verified only (FR-2.2, FR-2.3, FR-7.2; US-1.2, US-7.3)
- **BR-C4-VF-1**: The runtime catalog holds only `verified` rules. `list_supported`, `get`, and every other runtime function see nothing else.
- **BR-C4-VF-2**: `get(id)` returns `None` for an unknown, `unverified`, or `removed_from_source` ID. The caller (U5) then says the requirement can't be checked, lists what is supported, and leaves the plan unchanged (S4, US-1.3).
- **BR-C4-VF-3**: `list_supported("2026-27")` returns one `RequirementSummary` per verified rule, sorted by program name and then category. Any other catalog year returns an empty list.
- **BR-C4-VF-4 (stored plans)**: A plan can store a requirement ID whose rule is later unverified. `get` then returns `None`, and U5 treats it as unsupported (see the note for Uday in business-logic-model.md §5).

## Matching (Q1 = B lists only, Q3 A)
- **BR-C4-MT-1**: A course is **listed** by a rule if its own `CourseKey` (`subject`, `catalog_number`) equals a `CourseEntry.key`. Comparison is exact on the normalized key (uppercase subject, catalog number as written).
- **BR-C4-MT-2 (cross-listings)**: If its own key isn't listed, a course is listed through a cross-listing if any key in `course.cross_listings` equals a `CourseEntry.key` **that isn't in `review.own_listing_only`**. So CS 3152, cross-listed with INFO 3152, doesn't match a rule whose reviewer marked INFO 3152 own-listing-only (Code Generation Step 2, from a real IS BA footnote). Only keys named in the rule can match, so with lists only every match is an explicit entry. If several cross-listings match, the smallest key in `(subject, catalog_number)` order is used, so the result is deterministic.
- **BR-C4-MT-3**: A course that isn't listed gives `matched=False`, no `matched_key`, and no assumptions.
- **BR-C4-MT-4**: A listed course gives `matched=True` unless an override excludes it (BR-C4-AS-4).
- **BR-C4-MT-5**: Matching ignores meeting times, sections, credits, and prerequisites. Prerequisite text is shown, not enforced (FR-5.8, US-4.4). Unresolved mappings and TBA meetings are handled by C5 and U3 (FR-5.2).
- **BR-C4-MT-6**: `eligible_course_ids(rule)` returns the set of `CourseEntry.key`s (Q6: signature unchanged). U4 resolves these to `CourseId`s through C5, and a listing reached only through a cross-listing still goes through `match`.

## Assumptions and overrides (FR-5.7, US-4.5, S8; Q4 amended, Q5)
- **BR-C4-AS-1**: The effective conditions for a listed course are, without duplicate kinds: the rule's scraped category-wide conditions, its `review.conditions`, the matched entry's scraped conditions, and the `review.entry_conditions` for that entry's key. Scraped and reviewer conditions are treated alike when matching.
- **BR-C4-AS-2**: Each effective condition produces one `Assumption` with a **fixed statement template** owned by C4 (never page text). `overridable` is true only for `unique_credit`. The templates:
  - `unique_credit`: "CourseFit assumes {course} won't also count toward your major or another minor. Tell me if it would double-count."
  - `letter_grade`: "{category} requires taking {course} for a letter grade."
  - `minimum_grade`: "{category} requires a grade of {grade} or better in {course}."
  - `taken_at_cornell`: "{category} requires taking {course} at Cornell."
  - `advisor_approval`: "Only advisor-approved topics of {course} count toward {category}. CourseFit can't check the topic."
- **BR-C4-AS-3 (keys)**: An assumption key is `{kind}__{subject}_{number}` for the **matched entry's** key, lowercased, with any character outside `[a-z0-9]` replaced by `_`, for example `unique_credit__aem_2210`. Keys always match U0 BR-PL-5. Because the key uses the rule entry and not the listing, an override covers every cross-listed listing of that course.
- **BR-C4-AS-4 (override effect)**: If `overrides` maps a course's `unique_credit` key to `False`, then `matched=False`, `excluded_by` is that key, and `assumptions` holds only the overridden `unique_credit` assumption, so the result can explain why the course was excluded. The override affects only that course (Q5). An override set to `True` is the same as no override. Overrides on reminder keys and unknown keys are ignored.
- **BR-C4-AS-5 (cross-listing and quantity reminders)**: A match through a cross-listing adds the reminder `cross_listing__{entry}`: "{listing} counts toward {category} through its cross-listing with {entry}." When `courses_required` is set, a match also adds the reminder `courses_required__{entry}`: "{category} asks for {n} courses. CourseFit doesn't track which ones you've taken." Both have `overridable=False`.
- **BR-C4-AS-6 (order)**: Assumptions are ordered `unique_credit` first, then the other condition kinds in the table order of domain-entities.md §2, then `cross_listing`, then `courses_required`.
- **BR-C4-AS-7**: Every assumption carries the course's `CourseId` and the rule's `RequirementId`.

## Scraper and merge (FR-7.1; US-7.2; Q7, Q8; CQ1 finding)
- **BR-C4-SC-1 (no fetching)**: catalog.cornell.edu answers automated requests with a bot challenge, so the scraper reads **HTML files saved from a browser** by the operator. `scrape_program` takes the HTML text and its `source_url`. It never makes a network request, and the design adds no way to get past the challenge. A file with no requirement-list tables (for example a saved challenge page) raises `NotACatalogPageError`.
- **BR-C4-SC-2 (extraction)**: The scraper reads **only the Curriculum tab** (`#curriculumtextcontainer` in both saved pages). The IS BA Overview tab repeats the affiliation tables with different lists, so it must never be read. The Business minor Overview tab has no requirement tables. A page without a Curriculum tab, or with no list tables in it, raises `NotACatalogPageError`. The scraper also reads the page's edition text ("2026-2027 Edition") and normalizes `YYYY-YYYY` to the catalog year form `YYYY-YY` ("2026-27"). The second year must be the first plus one. A missing edition, or one that differs from the rule file's `catalog_year`, raises `CatalogYearMismatchError`. For each category block in the Curriculum tab, the scraper extracts the heading, the listed course keys in page order, a "choose N" quantity if the block states one, and the footnotes attached to the block or to a course. A footnote is mapped to a condition kind by a fixed phrase table (for example "approved by advisor" becomes `advisor_approval`, "unique credit" or "double count" becomes `unique_credit`). Unmapped footnotes go to `unmapped_notes`. A block with a range rule (for example "INFO 3000-level or higher") has no course list, so it is written as an unverified candidate with an empty course list and an unmapped note. It stays in the file but can never be verified (BR-C4-LD-7; lists only, CQ1). *(Changed in Code Generation Step 2: an invalid candidate would have broken every rescrape.)* The HTML selectors are fixed in Code Generation from the saved pages, which are committed as test fixtures.
- **BR-C4-SC-3 (source hash)**: `source_hash` is the SHA-256 of the category block's **normalized text**: the heading and each row's visible text, NFC-normalized, whitespace collapsed, one row per line. Markup, attributes, scripts, and anything a browser adds when saving don't affect it.
- **BR-C4-SC-4 (merge by heading)**: The merge matches each candidate to an existing rule of the same program by `source_heading`.
  - **New heading**: added as `unverified` with an ID from BR-C4-ID-1. A clash with an existing ID raises `ScrapeConflictError`.
  - **Same heading, same `source_hash`**: the existing rule is kept **unchanged**, including reviewer edits and verification.
  - **Same heading, different `source_hash`**: the rule's **scraped** fields are replaced with the candidate's, its ID kept, its status set to `unverified`, and its verification cleared. Its **`review` block is kept**, except that `review.entry_conditions` for a course no longer listed are dropped and reported in `MergeReport.orphaned_review_conditions`, and the reviewer re-checks the rest while re-verifying. Notes in `review.dismissed_notes` are removed from the new `unmapped_notes`.
  - **Existing rule with no candidate**: status set to `removed_from_source`, verification cleared, content kept.
  - **Reworded heading**: appears as one new rule plus one removed rule. To keep the old ID, the reviewer sets the old rule's `source_heading` to the new heading and reruns.
- **BR-C4-SC-5**: A verified rule is never left verified after its `source_hash` changes (consequence of SC-4).
- **BR-C4-SC-6 (determinism, US-7.2)**: The file is written canonically: rules sorted by ID, keys in a fixed order, course entries in page order, conditions in table order, UTF-8, LF line endings, and no timestamps. Scraping the same saved HTML and merging into the same file produces a byte-identical file.
- **BR-C4-SC-8 (reviewer edits)**: Reviewers change only `review`, `status` and `verification`, an unverified rule's `id` (BR-C4-ID-2), and `source_heading` (the reworded-heading case in SC-4). Every other field belongs to the scraper and is replaced when the page changes. Reviewer additions therefore survive every rescrape, and a changed page still forces a fresh review (SC-5). `review.own_listing_only` is reviewer-owned like the rest of `review`: the scraper doesn't try to read "must take the INFO version" footnotes, which stay unmapped notes until the reviewer handles them.
- **BR-C4-SC-7**: The scraper only writes `rules/2026-27.yaml` (and prints the `MergeReport`). It never verifies anything: only a reviewer sets `verified` in a PR (FR-7.2).

## Security baseline mapping
| Rule | Where |
|---|---|
| SECURITY-05: input validation and format allowlists | BR-C4-LD-2 to LD-5, BR-C4-AS-3 (assumption keys), BR-ID-5 for requirement IDs from tool input |
| SECURITY-13: data integrity | BR-C4-LD-1 (safe YAML), BR-C4-VF-1 (only reviewed rules reach students), BR-C4-SC-3 to SC-5 (hash pins the reviewed content) |
| SECURITY-15: fail-safe defaults | BR-C4-LD-8 (fail closed), BR-C4-VF-2 (unknown means unsupported) |
| SECURITY-03: logging | BR-C4-LD-8 logs counts only; `RuleFileError` names fields, not contents |
| Untrusted text (NFR-2.6) | Assumption statements are fixed templates (BR-C4-AS-2). Page text reaches students only through reviewed `category` names. |
