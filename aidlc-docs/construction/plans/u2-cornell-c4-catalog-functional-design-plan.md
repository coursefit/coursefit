# U2 Cornell (C4 Catalog Rules): Functional Design Plan

**Unit**: U2 Cornell (`packages/coursefit-cornell`), component **C4 Catalog Rules** (`catalog/`, including the offline scraper in `catalog/scraper/`)
**Owner**: Saksham Diwan (C4). C5 Roster Data (`roster/`) is Aryan Patel's and has its own plan.
**Depends on**: U0 Contracts (merged): `CourseKey`, `Course.cross_listings`, `RequirementId`, `RequirementSummary`, `Assumption`, `AssumptionOverride`, `CatalogYear`.
**Consumers**: U5 Planning (`get` to validate `requirement_id`, S4 unsupported requirement), U4 Recommend (`match`, `eligible_course_ids`, assumptions on results), U6 (`list_requirements` tool), U7 Admin CLI (`catalog scrape`, `catalog check`).
**Depth**: Standard. C4 is mostly pure logic (load, validate, match). Its only I/O is reading the rule file and, offline, fetching catalog HTML.

## Inputs
- `aidlc-docs/inception/application-design/unit-of-work.md` (U2), `components.md` (C4), `component-methods.md` (C4 signatures)
- Stories where U2 is primary and C4 is involved: US-1.2, US-4.5, US-7.2, US-7.3; supporting: US-1.3, US-4.4 (`unit-of-work-story-map.md`)
- `requirements.md`: FR-2.2, FR-2.3, FR-2.4, FR-5.2, FR-5.7, FR-7.1, FR-7.2
- U0 design: `aidlc-docs/construction/u0-contracts/functional-design/` (BR-ID-5 requirement ID format, BR-PL-5 assumption key format) and the U2 C4 note in `u0-contracts/code/code-summary.md`
- `docs/vision.md` and `docs/technical-environment.md` (catalog sections)
- Demo scenarios S4 (unsupported requirement) and S8 (double-count assumption overridden)

**Note on sources**: the catalog pages (catalog.cornell.edu) refused an automated fetch on 2026-12-13 (HTTP 403). The questions below therefore use only the examples in `docs/vision.md`. Exact course lists and condition wording are confirmed against the published pages during the verification pull request (FR-7.2).

## Plan Steps
- [x] 1. Analyze the unit context (definition, stories, C4 signatures, U0 models)
- [x] 2. Collect answers to the questions below (letter plus reason, Team Standing Rule 3)
- [x] 3. Resolve any ambiguous answers (clarification file: lists only; Q4 amended with `advisor_approval`)
- [x] 4. Write `u2-cornell/c4-catalog/functional-design/domain-entities.md`: `RuleFile`, `RequirementRule`, `CourseEntry`, `RuleCondition`, `CandidateRule`, `RuleMatch`, verification metadata, and the C4 exceptions
- [x] 5. Write `u2-cornell/c4-catalog/functional-design/business-rules.md`: file schema and validation, the verified-only rule, matching (own listing and named cross-listings; lists only), condition-to-assumption rules, override semantics, scraper determinism and merge rules
- [x] 6. Write `u2-cornell/c4-catalog/functional-design/business-logic-model.md`: each `RuleCatalog` function's algorithm, `scrape_program` and the rescrape merge, `load_rule_file`, the testable properties (PBT-01 analysis), and the example cases (S4, S8)
- [x] 7. Record any interface change in `component-methods.md` (Team Standing Rule 2), run the requirements and stories impact check (Team Standing Rule 1), then present the completion message

Frontend components: N/A.

---

# Questions

Answer each with a letter **and a reason**, for example `A: matches the published page format`.

## Question 1
What kinds of course rules should a requirement category support?

A) Two kinds. An explicit list of course keys (such as CS 1110, CS 1112), and simple patterns (a subject plus a catalog-number range, such as "any INFO course numbered 3000–4999"), each with optional excluded keys. A category may combine both. Anything else stays out of the demo set. (Recommended: covers list-style and level-style categories without a rule language.)

B) Explicit course lists only. A category that needs a pattern isn't supported until a later version.

C) Other (please describe after [Answer]: tag below)

[Answer]: B if the pages show only lists, otherwise A : The demo verifies only 2 to 3 categories per program, and Q10 already favors explicit lists. Patterns add matching code, extra tests, and a signature change that U4 (Sai) would have to follow. Take A only if you find a category that really needs one.

## Question 2
How should "choose N" categories (for example, "two courses from this list") be handled? CourseFit has no academic history, so it can't know how many the student has already taken.

A) Matching only decides whether a course **counts toward** the category. The quantity is stored and shown as information ("this category asks for 2 courses"), but never tracked or enforced. (Recommended: consistent with not knowing the student's history.)

B) Track the quantity against the plan's own selections, so after N matching selections the category is treated as satisfied

C) Other (please describe after [Answer]: tag below)

[Answer]: A: CourseFit has no academic history, so it can show "asks for 2 courses" as information but can't enforce it.

## Question 3
How should a cross-listed roster listing match a rule? U0 notes that `cross_listings` comes from the roster's `simpleCombinations`, which also includes some co-meeting pairs that aren't true cross-listings (for example BIOG 4150/6150).

A) A listing matches if its own key matches the rule, or if one of its `cross_listings` keys matches **and** that key is named explicitly in the rule's course list (patterns never match through a cross-listing). The match records which key it went through, and a match through a cross-listing adds a stated assumption ("counts as INFO 2950 through its cross-listing"). (Recommended: honors FR-5.2's "verified cross-listings" while blocking accidental pattern matches through co-meeting pairs.)

B) Match on the listing's own key only. Reviewers add every cross-listed alias to the rule explicitly.

C) Match on the own key or any cross-listing key, for lists and patterns alike

D) Other (please describe after [Answer]: tag below)

[Answer]: A: A cross-listing counts only when its key is named in the rule, which blocks accidental matches through co-meeting pairs like BIOG 4150/6150. The stated assumption tells the student what happened. (If you chose B for Q1, the pattern part of this answer is moot.)

## Question 4
Which rule conditions become assumptions on a result (FR-5.7)?

A) Every non-course condition in a rule is stored as a named condition from a fixed set: `unique_credit` (no double counting with a major or other minor), `letter_grade`, `minimum_grade`, `taken_at_cornell`. Each produces an assumption on matching results. Only conditions that could make a course **not count** (`unique_credit`) are overridable; the others are stated as reminders and are not overridable. A condition outside the fixed set fails validation. (Recommended: a closed set keeps assumption text reviewed and consistent.)

B) Only `unique_credit` / double counting becomes an assumption. Other conditions are ignored.

C) Free-text conditions copied from the page, each shown as an overridable assumption

D) Other (please describe after [Answer]: tag below)

[Answer]: A: A fixed set of conditions keeps the assumption wording reviewed and consistent. Only unique_credit can make a course stop counting, so only it is overridable.

**Amendment (2026-12-13, after the browser check)**: add `advisor_approval` to the fixed set as a reminder-type condition that is not overridable. Most IS BA concentration lists include INFO 4940 Special Topics with the footnote "specific topics approved by advisor", so those courses keep a stated caveat.

## Question 5
What scope should an assumption override have? U0 stores overrides as `AssumptionOverride(key, holds)` with keys matching `^[a-z][a-z0-9_]{0,63}$`, and S8 has the student say one specific course double-counts.

A) Per course. The key is the condition plus the course, for example `unique_credit__aem_2210`. `holds=false` makes **that course** stop counting toward the category; other matching courses are unaffected. (Recommended: matches S8 and US-4.5, and fits U0's key format without a model change.)

B) Per condition. `unique_credit` with `holds=false` stops **every** course with that condition from counting.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Per-course overrides match scenario S8 ("this course double-counts") and U0's key format without a model change.

## Question 6
`eligible_course_ids(rule) -> set[CourseKey]` can't list pattern matches without the roster (if patterns are allowed in Question 1). What should it return?

A) Change it to `eligible_course_ids(rule, courses: Iterable[Course], overrides) -> set[CourseId]`: filter the given roster courses through `match`, so U4 can pass the result straight to `Retriever.search(restrict_to=...)`. The change is recorded in `component-methods.md` for U4. (Recommended: one matching path, and U4 gets the type it needs.)

B) Keep the signature. Return the explicit keys only, and add a separate `matches_pattern(rule, key)` for U4 to call per course

C) Other (please describe after [Answer]: tag below)

[Answer]: A if Q1 is A. If Q1 is B: Other, "keep the signature as is, since there are no patterns" : Without patterns, eligible_course_ids(rule) can return the explicit keys and nothing needs to change for U4.

## Question 7
What must a rule record to count as verified (FR-7.2)?

A) `status: verified`, `verified_by` (reviewer's GitHub handle), `verified_on` (date), `source_url` (https, on catalog.cornell.edu), and `source_hash`: the SHA-256 of the normalized category HTML that the reviewer checked. A verified rule must have every field. (Recommended: the hash lets a rescrape detect that the page changed after review.)

B) `status: verified` and `source_url` only. The pull request history is the audit trail.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: The reviewer, the date and the hash of the checked HTML let a rescrape detect that the page changed after review.

## Question 8
What should the scraper do when it reruns over an existing rule file (US-7.2)?

A) Merge by requirement ID. If the scraped content and `source_hash` are unchanged, keep the rule and its verification as they are. If they changed, update the rule and reset it to `unverified` (clearing the verification fields). If a category no longer appears on the page, keep it but mark it `removed_from_source`, which the service treats as unverified. Output is sorted and has no timestamps, so unchanged pages produce a byte-identical file. (Recommended: keeps reviewers' work, never lets a changed rule stay verified.)

B) Overwrite the file with fresh `unverified` candidates every run; reviewers re-verify everything

C) Write candidates to a separate file and let reviewers copy rules across by hand

D) Other (please describe after [Answer]: tag below)

[Answer]: A: Merging by requirement ID keeps reviewers' verified work and resets a rule to unverified when the source changed. Sorted output with no timestamps makes unchanged pages produce identical files.

## Question 9
What should happen when `load_rule_file` finds a problem in `rules/2026-27.yaml` at service start?

A) Fail closed. Any schema error, duplicate requirement ID, invalid ID or key format, unknown condition, or a verified rule missing verification fields stops loading with a clear error, and the service doesn't start. Rules that are valid but not verified are dropped and counted in the startup log. `catalog check` (U7) runs the same validation in CI, so a bad file is caught before deploy. (Recommended: students never see a partially loaded catalog.)

B) Skip invalid rules and start with the valid verified ones, logging a warning

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Failing closed on a bad rule file means students never see a half-loaded catalog, and catalog check in CI catches it before deploy.

## Question 10
Which demo categories should be verified (2–3 per program, US-1.2)? `docs/vision.md` names two examples. The final choice is confirmed against the published pages in the verification pull request.

A) Information Science BA: introductory programming (CS 1110 / CS 1112) plus 1–2 core categories that are explicit course lists. Business minor: financial accounting (includes AEM 2210, has a unique-credit condition, which S8 needs) plus 1–2 more list categories. Chosen at verification time, favoring categories offered in SP27. (Recommended: guarantees S8 coverage and an explicit-list majority.)

B) Pick exact categories now, before the pages are checked (please list them after [Answer]:)

C) Other (please describe after [Answer]: tag below)

[Answer]: A: The Business minor's financial accounting category covers S8, because AEM 2210 has the unique-credit condition. Explicit-list categories keep matching simple.

## Question 11
How should requirement IDs be formed? They must match `^[a-z0-9][a-z0-9._-]{0,63}$` (BR-ID-5).

A) `{program}.{category-slug}`, with fixed program prefixes `is-ba` and `business-minor`, and the category slug taken from the page heading (lowercase, hyphens). For example `is-ba.intro-programming`, `business-minor.financial-accounting`. Once verified, an ID never changes, even if the heading is reworded. (Recommended: readable and stable for stored plans.)

B) Opaque IDs (for example a hash of program and heading)

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Readable, stable IDs like is-ba.intro-programming don't break stored plans if a heading is reworded.

## Question 12
U2 has two owners. How should the U2 Functional Design artifacts be arranged in `aidlc-docs/construction/u2-cornell/functional-design/`?

A) One set of the three standard files (`domain-entities.md`, `business-rules.md`, `business-logic-model.md`), each with a "C4 Catalog Rules" part and a "C5 Roster Data" part. Rule IDs are prefixed by component (`BR-C4-…`, `BR-C5-…`). I write the C4 parts; Aryan writes the C5 parts. (Recommended: follows the workflow's file names; separate parts keep merges simple.)

B) Separate subfolders: `u2-cornell/c4-catalog/functional-design/` and `u2-cornell/c5-roster/functional-design/`

C) Other (please describe after [Answer]: tag below)

[Answer]: B: separate subfolders to allow working in parallel
