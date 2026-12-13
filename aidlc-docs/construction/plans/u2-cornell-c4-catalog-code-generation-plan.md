# U2 Cornell (C4 Catalog Rules): Code Generation Plan

**This plan is the single source of truth for C4 Code Generation.** Steps run in order, and each is checked off as soon as it's done. Under Team Standing Rule 2, any design decision made while coding updates the C4 design documents (and `component-methods.md` if an interface changes) before the next step. Under Rule 1, each such change is checked against `requirements.md` and `stories.md`, and any impact is raised with Saksham before continuing.

## Unit context
- **Unit**: U2 Cornell, component C4 Catalog Rules. Package `packages/coursefit-cornell`, import name `coursefit_cornell`, C4 code in `coursefit_cornell.catalog`.
- **Owner**: Saksham Diwan. Branch `u2_catalog` (from master after PR #8). C5 Roster Data (Aryan Patel) goes into the same package under `coursefit_cornell.roster`. This plan creates the package skeleton. Aryan adds C5's own dependencies (httpx, respx) on his branch.
- **Project type**: greenfield modular monolith (uv workspace). Code goes in `packages/` and `rules/`, never in `aidlc-docs/`.
- **Depends on**: U0 `coursefit-contracts` (models), U1 `coursefit-platform` (logging only: `get_logger`), PyYAML, Beautiful Soup 4.
- **Consumers**: U4 (`eligible_course_ids`, `match`), U5 and U6 (`FileRuleCatalog.from_file`, `get`, `list_supported`), U7 (`load_rule_file`, scraper, merge, writer).
- **Stories (primary)**: US-1.2, US-4.5, US-7.2, US-7.3; supporting US-1.3, US-4.4. **Demo scenarios**: S4, S8.
- **Database entities**: none.
- **Design inputs** (all approved 2026-12-13): `aidlc-docs/construction/u2-cornell/c4-catalog/functional-design/`, `.../nfr-requirements/`, `.../nfr-design/`. The FD was updated at the start of this stage with the `review` block (BR-C4-SC-8), Curriculum-tab-only reading, and catalog-year normalization (BR-C4-SC-2).

## Layers that do not apply
API, repository, frontend, migrations, and deployment are N/A. C4 is a library plus an offline tool. U6 wires it in, and U7 adds the CLI.

## Gates
- **Scraper fixture gate (NFR Design Q6)**: met when the saved pages and their README are **committed together with the package skeleton in Step 1** (user, 2026-12-13). Step 8 checks that the commit exists.
- **Teammate confirmations (NFR Design Q7 C)**: no gate. T-1 to T-3 are recorded in `audit.md` as they arrive.

## Files

```text
pyproject.toml                              # dev group + workspace source for coursefit-cornell; mypy_path; types-PyYAML
.github/workflows/ci.yml                    # mypy step covers U2
rules/2026-27.yaml                          # generated in Step 10 from the fixtures (all unverified)
packages/coursefit-cornell/
  pyproject.toml                            # coursefit-contracts, coursefit-platform, pyyaml, beautifulsoup4; `testing` extra
  README.md
  src/coursefit_cornell/
    __init__.py
    py.typed
    catalog/
      __init__.py                           # public API with __all__
      models.py                             # RuleFile, Program, RequirementRule, CourseEntry, RuleCondition, Review, ReviewCondition, ReviewEntryCondition, Verification, RuleMatch, limits
      conditions.py                         # fixed condition kinds, overridability, statement templates, key slugs (BR-C4-AS-2, AS-3)
      errors.py                             # RuleFileError, NotACatalogPageError, CatalogYearMismatchError, ScrapeConflictError
      loader.py                             # StrictSafeLoader, load_rule_file, safe error messages
      writer.py                             # CanonicalDumper, dump_rule_file
      _compiled.py                          # CompiledRule, CompiledEntry, compile_rule
      catalog.py                            # RuleCatalog protocol, FileRuleCatalog (from_file, from_rules), match
      scraper/
        __init__.py
        normalize.py                        # text normalization, source hash, catalog-year normalization, slugs
        extract.py                          # scrape_program (Curriculum tab only), phrase table
        merge.py                            # merge_candidates, MergeReport, CandidateRule
        run.py                              # scrape_into_file(html_path, program, rules_path) -> MergeReport, for U7 to wrap
    testing/
      __init__.py
      strategies.py                         # Hypothesis strategies for rule files, rules, courses with cross-listings (PBT-07)
  tests/
    fixtures/catalog/                       # already saved; committed in Step 1
    test_catalog_models.py
    test_catalog_loader.py
    test_catalog_writer.py
    test_catalog_match.py
    test_catalog_scraper.py
    test_catalog_merge.py
    test_catalog_examples.py                # the 21 example cases (FD business-logic-model §3)
    test_catalog_properties.py              # FD §4 properties
    test_catalog_performance.py             # C4-NFR-P1 to P3
    test_catalog_rule_file.py               # CI guard on rules/2026-27.yaml (C4-NFR-R2)
packages/coursefit-platform/
  src/coursefit_platform/observability/logs.py   # +4 allow-listed fields (C4-NFR-O1)
  tests/…                                         # U1 test for the 4 fields
aidlc-docs/construction/u1-platform/functional-design/domain-entities.md   # LogEvent table +4 fields
aidlc-docs/construction/u2-cornell/c4-catalog/code/code-summary.md
```

## Steps
- [x] **Step 1: Package skeleton, workspace wiring, and fixture commit.** *(Done 2026-12-13: Commit A `0feb9f9` (docs since `3a6a645`, which Saksham had already committed), Commit B `67eb472` (skeleton, wiring, uv.lock, fixtures, `.gitattributes`). Fixture check: no pre-commit config exists; CI runs only ruff (Python files only), mypy, pytest and pip-audit, so nothing reformats the HTML. Added `.gitattributes` with `-text` on the saved pages so git never converts their line endings.)*
  - Create `packages/coursefit-cornell/pyproject.toml` (name `coursefit-cornell`; deps `coursefit-contracts`, `coursefit-platform`, `pyyaml`, `beautifulsoup4`; `testing` extra with `coursefit-contracts[testing]`), `README.md` (stub), `src/coursefit_cornell/__init__.py`, `py.typed`, and `src/coursefit_cornell/catalog/__init__.py`. This fixes the current `uv` failure: `packages/*` matches the folder, which has no `pyproject.toml`.
  - Root `pyproject.toml`: add `coursefit-cornell[testing]` to the dev group and workspace sources, `types-PyYAML` to the dev group, and its `src` to `mypy_path`. Extend the CI mypy step to `packages/coursefit-cornell`.
  - `uv lock` (uv 0.11.32), `uv sync --locked --all-packages`, then confirm that ruff, mypy, and the existing tests still pass.
  - **Commit A**: the design documents so far (`aidlc-docs/`). **Commit B**: the skeleton, the workspace wiring, `uv.lock`, and the fixtures (`tests/fixtures/catalog/`: both saved pages, `README.md`, `challenge-page.html`). Commit B **meets the scraper fixture gate**.
- [x] **Step 2: Models and conditions.** *(Done 2026-12-13. Design changes from the real footnotes, applied to the FD and NFR docs first (Rule 2): `review.own_listing_only` (BR-C4-MT-2, LD-10) for footnotes such as "CS 3152 does not count towards the major"; unverified rules may have no courses, so range categories don't break the file (LD-7, SC-2); note texts up to 500 characters (LD-5); L4 made precise; 21 example cases; validators report only `path` and `rule_id` through `ctx` (NFR Design §5).)* Write `models.py`, `conditions.py`, and `errors.py`:
  - every FD entity, including the `review` block, frozen with `extra="forbid"`;
  - the size limits (C4-NFR-L2 to L4, counting review conditions);
  - validators for BR-C4-LD-2 to LD-7 and LD-10, BR-ID-5, and course-key formats;
  - the fixed condition kinds, templates, and key slugs (BR-C4-AS-2, AS-3).
- [x] **Step 3: *(Done 2026-12-14: `loader.py` with `StrictSafeLoader` (rejects anchors, aliases, merge keys, explicit tags, duplicate and non-string keys), 1 MiB cap, strict UTF-8, safe `RuleFileError` reports (field paths from model field names and indexes only; unknown keys reported as `unknown_field`). Also `load_rule_file_with_hash` for the startup log.)*Step 3: Strict loader.** Write `loader.py`:
  - read with the size cap, then decode as strict UTF-8;
  - `StrictSafeLoader` rejects aliases, duplicate keys, non-string keys, and unknown tags;
  - `RuleFileError` messages built from rule ID, field path, and error type only (NFR Design §3, §5).
- [x] **Step 4: *(Done 2026-12-14: `writer.py` with `CanonicalDumper` (no aliases, indented lists, no wrapping, LF) and `dump_rule_file` (fixed header, field order, empty values and empty `review` omitted, course keys as `"AEM 2210"`). Round trip through the strict loader is exact and a second write is byte-identical.)*Step 4: Canonical writer.** Write `writer.py`: `CanonicalDumper` and `dump_rule_file`, with the fixed header comment, field order, `review` written last and left out when empty, and no aliases (NFR Design §4).
- [x] **Step 5: *(Done 2026-12-14: `_compiled.py` (`CompiledRule`/`CompiledEntry`, effective conditions, `match_rule`) and `catalog.py` (`RuleCatalog` protocol, `FileRuleCatalog` with `from_file`, `from_rules`, the four interface methods, startup and error log events). `from_rules` keeps its documented signature; program display names default to the page titles (`DEFAULT_PROGRAM_NAMES`).)*Step 5: Compiled index and catalog.** Write `_compiled.py` and `catalog.py`:
  - `compile_rule` with effective conditions from scraped plus review (BR-C4-AS-1);
  - `FileRuleCatalog.from_file` and `from_rules`;
  - `list_supported`, `get`, `eligible_course_ids`, and `match`, covering BR-C4-VF-1 to VF-3, MT-1 to MT-6, and AS-1 to AS-7;
  - the startup and error log events through `get_logger("coursefit.catalog")` (NFR Design §1, §2, §8).
- [x] **Step 6: *(Done 2026-12-14: `verified_count`, `unverified_count`, `removed_count` (U1 count check) and `rules_sha256` (`^sha256:[0-9a-f]{64}$`) added to `FIELD_VALIDATORS`; U1 LogEvent table updated; U1 tests `test_catalog_fields_pass_when_valid` and `test_catalog_fields_dropped_when_invalid` (7 invalid cases) added; U1 observability tests 28 passed. To be named in the PR description.)*Step 6: U1 allow-list change (C4-NFR-O1).**
  - Add `verified_count`, `unverified_count`, `removed_count` (existing count check) and `rules_sha256` (`^sha256:[0-9a-f]{64}$`) to `FIELD_VALIDATORS` in `coursefit_platform/observability/logs.py`.
  - **U1 doc edit**: add the four fields to the LogEvent table in `aidlc-docs/construction/u1-platform/functional-design/domain-entities.md`, noting they were added in U2 C4 Code Generation.
  - **U1 test**: the four fields pass with valid values, and are dropped into `dropped_fields` with invalid ones (negative count, boolean, a hash without the prefix, uppercase hex).
  - Name the change in the PR description.
- [x] **Step 7: *(Done 2026-12-14: `catalog/__init__.py` exports 26 names with `__all__`. Runtime signatures match `component-methods.md` C4 exactly; no update needed (the scraper exports come with Steps 8–9).)*Step 7: Public API.** Fill in `catalog/__init__.py`'s `__all__`, and update `component-methods.md` if any signature differs from the design (Rule 2).
- [x] **Step 8: *(Done 2026-12-14: scraper/normalize.py, candidate.py, extract.py, __init__.py. CandidateRule lives in scraper/candidate.py rather than merge.py (both extract and merge use it). source_heading is a heading path up to 200 characters (new HeadingText type). Selectors and block rules are recorded in BR-C4-SC-2, and the hash inputs in SC-3. Smoke run: IS BA 29 candidates (Curriculum tab only), Business minor 6, challenge page -> NotACatalogPageError(no_curriculum_tab))*Step 8: Scraper extraction.** First confirm that Commit B from Step 1 contains the fixtures (gate). Then write `scraper/normalize.py` (NFC, whitespace, hash per BR-C4-SC-3, slugs per BR-C4-ID-1, `2026-2027` → `2026-27` with the second year checked) and `scraper/extract.py`:
  - read only `#curriculumtextcontainer`, and the edition text for the catalog year;
  - extract blocks, headings, course keys, "choose N", and footnotes;
  - map footnotes through the phrase table ("approved by advisor" → `advisor_approval`, …), with anything else going to `unmapped_notes`;
  - convert parser failures to `NotACatalogPageError`;
  - read only visible text (BR-C4-SC-1, SC-2; NFR Design §6).

  The HTML selectors are fixed by reading the committed fixtures.
- [x] **Step 9: *(Done 2026-12-14: scraper/merge.py (merge_candidates, MergeReport, OrphanedReviewItem) and scraper/run.py (scrape_into_file, read_saved_page, PROGRAMS). Decisions documented: own_listing_only orphans dropped and reported (SC-4, domain-entities, PBT-03 invariant), dismissed notes applied in the unchanged case, a reappearing removed rule comes back unverified, programs sorted by ID and atomic write (SC-6), scrape_program rejects unsupported years itself because CatalogYear is a Literal; scrape_into_file added to component-methods)*Step 9: Merge.** Write `scraper/merge.py` and `scraper/run.py`:
  - match by `source_heading`; the unchanged, changed, new, removed, and reworded cases;
  - **`review` preserved**, orphaned entry conditions dropped and reported, and dismissed notes removed (BR-C4-SC-4, SC-5, SC-8);
  - check that the catalog year matches;
  - ID clashes raise `ScrapeConflictError`;
  - `scrape_into_file` reads the saved HTML (5 MiB cap, strict UTF-8), merges, and writes canonically.
- [x] **Step 10: *(Done 2026-12-14: rules/2026-27.yaml generated from both fixtures, 35 rules (IS BA 29, Business minor 6), all unverified, loads cleanly; awaiting the user's check against the published pages. Findings: Approved Electives lists 9 courses plus 2 unmapped notes (range and exception), so it can never be verified (LD-7) as intended; the Interactive Technologies 'Required Course' (CS 2110) is a <ul>, not a course-list table, so it isn't extracted)*Step 10: Generate `rules/2026-27.yaml`.** Run `scrape_into_file` once for each fixture with `uv run python -c …`, creating the file from an empty `RuleFile`. Every rule comes out `unverified`. Inspect the output against the published pages: the IS BA Overview tables must be absent, Electives must have no course list and an unmapped note, and INFO 4940 entries must have `advisor_approval`. Fix the extraction and re-run until the output is correct. No rule is verified here (FR-7.2: a teammate verifies in review; see Question 1).
- [x] **Step 11: *(Done 2026-12-14: coursefit_cornell/testing/strategies.py (rule_texts with YAML-sensitive and non-ASCII text, conditions with one minimum grade per rule, reviews on listed keys, requirement_rules verified or not, rule_files with unique IDs and headings, courses_for_rule with own-key or cross-listing hits about half the time). Reuses U0 course_keys and courses. Trial: 150 generated files round-trip exactly)*Step 11: Test generators (PBT-07).** Write `testing/strategies.py`: course keys, conditions, review blocks, rules (verified and not), whole rule files that honor every BR-C4-LD rule (no aliases, unique keys), and courses whose cross-listings come from a rule's keys about half the time. Reuse the U0 strategies.
- [x] **Step 12: *(Done 2026-12-14: tests/c4_support.py plus test_catalog_conditions, _models, _loader, _writer, _catalog, _scraper, _merge (148 tests). Root pytest pythonpath adds packages/coursefit-cornell/tests (as for U1). Fix found by the tests: course_codes no longer reads 'INFO 3000-level' as INFO 3000 (regenerated rules file is byte-identical))*Step 12: Unit tests.** One file per module: the loader's hostile inputs (an alias, a duplicate key, a `!!python/object` tag, 1 MiB + 1 byte, invalid UTF-8), error messages with no file values, writer output, match edge cases, scraper output on both fixtures and the challenge page, and the merge cases.
- [x] **Step 13: *(Done 2026-12-14: test_catalog_examples.py covers all 21 FD §3 cases (27 tests, using the saved pages and edited copies of them). FD updated: the S4 example uses the real ID is-ba.approved-electives; the Range category row expects the listed courses plus both notes; BR-C4-AS-5 gains a singular courses_required text for n = 1 (the scraped 'Select one' categories read 'asks for 1 courses' otherwise))*Step 13: Example tests.** `test_catalog_examples.py` covers all 21 cases in FD business-logic-model §3 (S4, S8, own-listing-only, and the review, Curriculum-tab, and catalog-year cases).
- [x] **Step 14: *(Done 2026-12-14: test_catalog_properties.py, 10 properties: PBT-02 round trip, merge idempotence, commutativity, merge safety, review preserved with exactly the reported orphans (and dismissed notes never in a merged rule's notes), verified-only, match oracle, override monotonicity, assumption-key format and uniqueness, source-hash stability on synthetic blocks with whitespace, attribute and script noise. CI profile: 10 passed in 64 s)*Step 14: Property tests.** `test_catalog_properties.py` covers every FD §4 property: the PBT-02 round trip, idempotence, commutativity, verified-only, merge safety, review preserved, the match oracle, override monotonicity, key format, and hash stability.
- [x] **Step 15: *(Done 2026-12-14: test_catalog_performance.py (P1 to P4, best of 3, COURSEFIT_PERF_FACTOR). P2 first failed (3.3 s at the 1 MiB cap). Fixes: the minimum-grade check and compile_rule are now linear in the course list; YAML uses libyaml (event scan for aliases, anchors and tags, then StrictCSafeLoader with the same key checks) with the pure-Python StrictSafeLoader as fallback, and a parity test checks both paths. Now P1 about 40 ms, P2 about 830 ms. NFR design §3, SECURITY-10 row, logical-components and tech-stack updated)*Step 15: Performance tests.** `test_catalog_performance.py` checks C4-NFR-P1 to P3, using best of 3 runs and `COURSEFIT_PERF_FACTOR`.
- [x] **Step 16: *(Done 2026-12-14: test_catalog_rule_file.py loads the committed rules/2026-27.yaml and checks LD-1 to LD-8 and LD-10 plus canonical form (moved from the writer tests). LD-9 is left to the verification PR. Also guards the user's Step 10 decision: no is-ba.interactive-technologies-* rule may be verified (bulleted Required Course not scraped))*Step 16: CI guard.** `test_catalog_rule_file.py` loads `rules/2026-27.yaml` from the repository root with `load_rule_file`, checking BR-C4-LD-1 to LD-8 and LD-10 only. LD-9 (2–3 verified per program) is added by the verification PR (Question 1 A).
- [x] **Step 17: *(Done 2026-12-14: uv lock (uv 0.11.32) unchanged; uv sync --locked --all-packages OK; ruff check passed; ruff format --check 108 files; mypy strict U0, U1, U2 C4, U3 with a clean cache: no issues in 107 files; pytest with HYPOTHESIS_PROFILE=ci, COURSEFIT_PERF_FACTOR=2, CI=1: 568 passed in 238 s; pip-audit --skip-editable: no known vulnerabilities)*Step 17: Verify.** Run `uv lock` and `uv sync --locked --all-packages`, then ruff, the format check, mypy (U0, U1, U2, U3, with a clean cache), pytest with `HYPOTHESIS_PROFILE=ci` and `COURSEFIT_PERF_FACTOR=2`, and pip-audit. Fix anything that fails.
- [x] **Step 18: *(Done 2026-12-14: package README (usage for U4/U5/U6, how to save a page and run scrape_into_file, known limitations including the Interactive Technologies bulleted list) and code/code-summary.md (files, verification, the known limitation, the 6-rule verification-PR shortlist, findings, every design change with where it is documented, Rule 1 check, rule coverage, notes for other units). Added the NFR Design §3 golden-file writer test, which was missing (206 C4 tests))*Step 18: Documentation.** Write the package `README.md` (including how to save a page and run `scrape_into_file` until U7 exists) and `aidlc-docs/construction/u2-cornell/c4-catalog/code/code-summary.md`. Apply Rule 2 to every decision made while coding, and Rule 1 to its impact on requirements and stories.
- [x] **Step 19: *(Done 2026-12-14: all steps committed on u2_catalog (20 commits since master); completion message presented; push and PR wait for the user's go-ahead)*Step 19: Commit and present.** Commit to `u2_catalog` and present the Code Generation completion message. Pushing and opening the pull request wait for your go-ahead.

## Story and rule traceability
| Item | Steps |
|---|---|
| US-1.2 (verified categories only) | 5, 13, 16 |
| US-1.3 / S4 (unsupported requirement) | 5, 13 |
| US-4.4 (prerequisites not checked by C4) | 5 (BR-C4-MT-5) |
| US-4.5 / S8 (assumptions and overrides) | 2, 5, 13, 14 |
| US-7.2 (scrape into a reviewable file; unchanged pages give the same file) | 4, 8, 9, 10, 13, 14 |
| US-7.3 (only verified rules reach students) | 3, 5, 16 |
| FR-5.7, FR-7.1, FR-7.2 | 2, 5, 8–10, 16 |
| C4-NFR-P, L, R, S, O, T, M | 3, 5, 6, 12, 15, 16, 17 |
| PBT-02, 03, 07, 08, 09 | 11, 14 |
| SECURITY-03, 05, 10, 13, 15 | 3, 5, 6, 8, 17 |

---

# Question

Answer with a letter **and a reason**.

## Question 1
The CI guard (C4-NFR-R2) also checks BR-C4-LD-9: 2–3 **verified** rules per program. Step 10 produces a file in which every rule is unverified, and FR-7.2 says a teammate verifies the rules in review. How should verification and the guard fit together?

A) **Two pull requests.** This code PR guards BR-C4-LD-1 to LD-8 and LD-10 on the real file. It does not check LD-9, so CI can pass with every rule unverified, and the service then offers no requirements, which is safe. A **verification PR** follows: a teammate other than Saksham checks 2–3 categories per program against the published pages, adds the `review` items (for example `unique_credit` on Financial Accounting, with its `basis`), sets `verified`, and adds the LD-9 assertion to the guard test in the same PR. (Recommended: the U2 done-when, "demo categories verified in a pull request", gets its own reviewable diff.)

B) **One pull request.** The guard checks LD-9 from the start, so CI stays red until a teammate verifies the demo categories as review commits on this PR.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: the demo categories get verified in their own pull request by a teammate other than Saksham, so the verification has a separate reviewable diff. Until then every rule is unverified and the service offers no requirements, which is the safe default.

**Plan approved 2026-12-13** (Saksham Diwan). Step 1 also confirms that no format or whitespace check in CI or pre-commit touches the saved HTML fixtures.
