# U2 Cornell, C4 Catalog Rules: Code Summary

Generated 2026-12-14 from `aidlc-docs/construction/plans/u2-cornell-c4-catalog-code-generation-plan.md`. Branch `u2_catalog`; committed after each step. No PR has been opened yet.

## Files created or changed

| Path | Purpose |
|---|---|
| `packages/coursefit-cornell/pyproject.toml` | Package `coursefit-cornell`: `pyyaml`, `beautifulsoup4`, U0, U1; `testing` extra (`coursefit-contracts[testing]`) |
| `packages/coursefit-cornell/README.md` | How U4/U5/U6 use the catalog, how to update the rule file, known limitations |
| `src/coursefit_cornell/catalog/conditions.py` | `ConditionKind` (5 fixed kinds), assumption keys, fixed statement templates (including the singular `courses_required` form) |
| `src/coursefit_cornell/catalog/errors.py` | `CatalogError`, `RuleFileError`, `NotACatalogPageError`, `CatalogYearMismatchError`, `ScrapeConflictError`. Messages hold only codes, paths and valid IDs. |
| `src/coursefit_cornell/catalog/models.py` | `RuleFile`, `Program`, `RequirementRule`, `CourseEntry`, `RuleCondition`, `Review` (+ items), `Verification`, `RuleMatch`; LD-2 to LD-7, LD-10, limits L2 to L4 |
| `src/coursefit_cornell/catalog/loader.py` | Strict, fail-closed loading: 1 MiB cap, strict UTF-8, libyaml event scan + `StrictCSafeLoader` (pure-Python `StrictSafeLoader` fallback), safe error paths |
| `src/coursefit_cornell/catalog/writer.py` | `dump_rule_file`: canonical, byte-stable YAML (`CanonicalDumper`) |
| `src/coursefit_cornell/catalog/_compiled.py` | Per-rule compiled index and `match_rule` (BR-C4-MT, AS) |
| `src/coursefit_cornell/catalog/catalog.py` | `RuleCatalog` protocol, `FileRuleCatalog` (verified only, startup and error log events) |
| `src/coursefit_cornell/catalog/scraper/` | `normalize.py`, `candidate.py` (`CandidateRule`), `extract.py` (`scrape_program`), `merge.py` (`merge_candidates`, `MergeReport`, `OrphanedReviewItem`), `run.py` (`scrape_into_file`, `read_saved_page`) |
| `src/coursefit_cornell/testing/strategies.py` | Hypothesis strategies (PBT-07) |
| `tests/c4_support.py` and `tests/test_catalog_*.py` (10 files) | Unit, example (21 FD cases), property, performance, and CI-guard tests |
| `tests/fixtures/catalog/` | The two browser-saved pages, the challenge page, README |
| `rules/2026-27.yaml` | 35 scraped rules (IS BA 29, Business minor 6), **all unverified** |
| `packages/coursefit-platform/.../observability/logs.py` + test | U1 allow-list: `verified_count`, `unverified_count`, `removed_count`, `rules_sha256` (C4-NFR-O1) |
| Root `pyproject.toml`, `uv.lock`, `.gitattributes`, `.github/workflows/ci.yml` | Workspace member, dev deps (`types-PyYAML`), mypy path and CI mypy step, pytest `pythonpath` for `c4_support`, fixtures kept byte-exact |

Size: about 2,200 lines of source and 2,250 lines of tests; 206 C4 tests.

## Verification (Step 17, Python 3.12)

| Check | Result |
|---|---|
| `uv lock` (uv 0.11.32) / `uv sync --locked --all-packages` | Lock unchanged / OK |
| `ruff check .` and `ruff format --check .` | Passed (108 files) |
| `mypy` strict on U0, U1, U2 C4, U3 (clean cache) | No issues in 107 files |
| `pytest` with `HYPOTHESIS_PROFILE=ci`, `COURSEFIT_PERF_FACTOR=2`, `CI=1` | 568 passed (whole repository) |
| `pip-audit --skip-editable` | No known vulnerabilities |
| Timings (local) | P1 real file about 40 ms (≤ 100); P2 1 MiB file about 830 ms (≤ 1 s); P3 500 matches within 5 ms |

## Known limitation (decided 2026-12-14)
**Bulleted required courses are not scraped.** The scraper reads `table.sc_courselist` lists only. IS BA Interactive Technologies states its "Required Course" (CS 2110) as a bulleted list, so it isn't in `rules/2026-27.yaml`, and **no Interactive Technologies rule should be verified**. It isn't a demo category, so no bulleted-list support was added. `test_catalog_rule_file.py::test_no_interactive_technologies_rule_is_verified` enforces this.

## Shortlist for the verification PR
These are the rules a teammate other than Saksham should compare with the published pages and verify, per Code Generation Question 1 A. Each has a course list and no unmapped notes, so it can be verified. Three per program meets BR-C4-LD-9 (2–3 verified per program), which that PR adds to the CI guard.

| Rule ID | Courses in the file | Check against the page |
|---|---|---|
| `business-minor.financial-accounting` | AEM 2210, HADM 2230, NCC 5500 (choose 1) | Add `review.conditions: unique_credit` with its Overview-tab basis, if the page's prose states it |
| `business-minor.finance` | AEM 2241, AEM 5241, HADM 2250, NCC 5560 (choose 1) | |
| `business-minor.introduction-to-management` | AEM 1200, HADM 1810, ILRID 1700, NCC 5540 (choose 1) | |
| `is-ba.programming-courses` | CS 1110, CS 1112 (choose 1) | |
| `is-ba.statistics-courses` | ENGRD 2700, STSCI 2200, STSCI 3110 (choose 1) | |
| `is-ba.behavioral-science-social-data-analytics` | 9 courses (choose 1); INFO 4940 carries `advisor_approval` | |

The reviewer may shorten an ID before its first verification (BR-C4-ID-2).

**Verified 2026-12-14 by Aryan Patel (`KilroyHere`)**, checked against the live pages. IDs were kept as scraped. Review conditions from the page prose:
- **All three Business rules:** `unique_credit` (Overview, Academic Policies: 12 unique credits), `letter_grade`, and `minimum_grade: C`.
- **IS BA:** `letter_grade` on all three, plus a minimum grade:
  - Programming: `C` (a course used to declare the major).
  - Statistics: `C`. The basis notes C if used to declare the major, otherwise C-.
  - Social Data Analytics: `C-`.

`test_catalog_rule_file.py` now checks BR-C4-LD-9. Plan: `aidlc-docs/construction/plans/u2-cornell-c4-catalog-rule-verification-plan.md`.

## Findings during generation
- **P2 failed at first (3.3 s for a 1 MiB file).** The minimum-grade check and rule compilation were quadratic in the course list, and both are now linear. Pure-Python YAML alone took 2.3 s, so the loader now uses PyYAML's bundled libyaml (see "Changes from the design" below).
- **The course-code pattern read "INFO 3000-level" as INFO 3000.** A unit test found this, and the pattern was fixed. The generated file was unaffected, because that row has no code cell.
- **"asks for 1 courses".** All scraped "Select one" categories would have produced this reminder text. A fixed singular template was added (BR-C4-AS-5).
- **Edition check placement.** `CatalogYear` is `Literal["2026-27"]`, so a page from another year would have failed as an invalid candidate. `scrape_program` now raises `CatalogYearMismatchError` itself.
- **Business minor area headers carry the hours cell** ("Financial Accounting 3"). Labels are now read from the non-hours cells, and link text no longer leaves a space before punctuation.

## Changes from the design (documented before proceeding, Rule 2)

| Change | Step | Where documented |
|---|---|---|
| `review.own_listing_only` (from the "INFO version only" footnotes) | 2 | BR-C4-MT-2, LD-10, domain-entities |
| Unverified rules may have empty `courses`; note texts up to 500 characters | 2 | LD-5, LD-7 |
| Loader error context limited to `path` and `rule_id` | 3 | NFR design §5 |
| `source_heading` is a heading path ("Section \| Heading"), 1–200 characters (`HeadingText`) | 8 | LD-5, domain-entities |
| Block detection, quantity, comment-row, and whole-sentence footnote rules | 8 | BR-C4-SC-2 |
| Source hash also covers the footnote texts a block references | 8 | BR-C4-SC-3 |
| `CandidateRule` lives in `scraper/candidate.py`, not `merge.py` (both `extract` and `merge` use it) | 8 | this summary |
| `own_listing_only` keys of a course that left the list are dropped and reported (`OrphanedReviewItem.kind = "own_listing_only"`) | 9 | SC-4, domain-entities, business-logic-model §4 |
| Newly dismissed notes are applied even when the page is unchanged; a reappearing removed rule comes back `unverified` | 9 | SC-4 |
| Programs sorted by ID; `scrape_into_file` writes atomically; `scrape_into_file` listed | 9 | SC-6, component-methods.md |
| Example rows use the real Electives ID and the page's 9 listed courses | 13 | business-logic-model §3 |
| Singular `courses_required` statement | 13 | BR-C4-AS-5 |
| **libyaml parsing with a pure-Python fallback, instead of pure-Python only** | 15 | NFR design §3 and SECURITY-10 row, logical-components, tech-stack-decisions |

The last row reverses an approved NFR Design choice ("pure-Python, so behavior is the same on every machine"). The other option was to lower C4-NFR-P2, which would have changed a requirement. The original intent is kept by a parity test: both parsers must give identical data, or the identical error code, line and column, for every hostile input and for the real rule file.

## Requirements and stories check (Rule 1)
No change during Code Generation affects `requirements.md` or `stories.md`. FR-7.1 and US-7.2 already say "saved copies" (approved 2026-12-13). Every performance target is unchanged, and no user-facing reminder text is quoted in the stories.

## Rule coverage

| Rule | Where | Tests |
|---|---|---|
| BR-C4-LD-1 to LD-8, LD-10 | `loader.py`, `models.py` | `test_catalog_loader`, `test_catalog_models`, `test_catalog_rule_file` |
| BR-C4-LD-9 | Verification PR (Question 1 A) | `test_catalog_rule_file.py::test_ld9_each_program_has_two_to_three_verified_rules` |
| BR-C4-VF, MT, AS | `catalog.py`, `_compiled.py`, `conditions.py` | `test_catalog_catalog`, `test_catalog_examples`, properties (oracle, overrides, keys) |
| BR-C4-SC-1 to SC-8, ID-1 to ID-3 | `scraper/` | `test_catalog_scraper`, `test_catalog_merge`, `test_catalog_examples`, properties (idempotence, commutativity, merge safety, review preserved, hash) |
| SECURITY-03, 15 (no values in messages or logs; fail closed) | `errors.py`, `loader.py`, `catalog.py` | Marker-value tests, error-log test |
| SECURITY-05, 13 (strict input, verified only) | `loader.py`, `models.py`, `extract.py` (untrusted HTML: text only, scripts ignored) | Hostile YAML and HTML tests |
| SECURITY-10 | Pinned deps, pip-audit | CI |
| PBT-02, 03, 07, 08, 09 | `testing/strategies.py`, root profiles | `test_catalog_properties` |
| C4-NFR-P1 to P4, L1 to L4, O1 | `loader.py`, `catalog.py`, U1 allow-list | `test_catalog_performance`, loader cap tests, log tests |

## Notes for other units
- **U4 (Sai):** `eligible_course_ids` returns `CourseKey`s; resolve them through C5. Call `match` on every candidate, because only `match` applies cross-listings, `own_listing_only` and overrides. Copy `RuleMatch.assumptions` into the recommendation.
- **U5 (Uday):** if `get` returns `None` for a stored plan's requirement, treat it as unsupported (S4) and keep the plan.
- **U6 (Uday, Aditya):** build `FileRuleCatalog.from_file` once at cold start, after `configure_logging()`. Ship `rules/2026-27.yaml` in the image. A `RuleFileError` should fail the init.
- **U7 (Saksham):** `catalog scrape` wraps `scrape_into_file` and prints the `MergeReport`; `catalog check` adds LD-9 on top of `load_rule_file`.
