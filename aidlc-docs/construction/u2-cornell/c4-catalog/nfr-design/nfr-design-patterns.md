# U2 Cornell, C4 Catalog Rules: NFR Design Patterns

Decisions: Q1–Q7 in `aidlc-docs/construction/plans/u2-cornell-c4-catalog-nfr-design-plan.md`. Requirements: C4-NFR-… in `../nfr-requirements/nfr-requirements.md`. Functional rules: BR-C4-… in `../functional-design/business-rules.md`.

## 1. Startup and wiring (Q1)
- **One catalog per Lambda instance, built at cold start.** U6's startup code runs, in this order:
  1. `configure_logging()`
  2. `Platform.create(settings)`
  3. `FileRuleCatalog.from_file(Path(os.environ.get("COURSEFIT_RULES_PATH", "rules/2026-27.yaml")))`

  It then passes the catalog to U5 services and U4 the same way it passes the `Platform`. There is no module-level instance.
- **A bad file fails the Lambda init** (C4-NFR-R1). No request is served without a catalog, and a bad deploy shows up in the U6 smoke test (C4-NFR-R4), not on a student's first request.
- The catalog is **immutable** after construction: plain tuples, frozen models, and read-only mappings (`types.MappingProxyType`). It needs no locking, and concurrent use within an instance is safe.
- **Tests** build catalogs with `FileRuleCatalog.from_file(fixture_path)` or `FileRuleCatalog.from_rules(rules)`, which takes `RequirementRule`s directly, keeps verified ones, and needs no file.
- **Scalability:** none needed. Each instance holds its own copy, there is no shared state, and the size caps (C4-NFR-L1 to L4) bound memory.

## 2. Compiled match index (Q2; C4-NFR-P3, P4)
At construction, each verified rule is compiled once into a `CompiledRule`:

```text
CompiledRule
  rule: RequirementRule                      (the catalog's own object)
  entries: Mapping[CourseKey, CompiledEntry] (read-only)
CompiledEntry
  key: CourseKey
  slug: str                                  e.g. "aem_2210" (BR-C4-AS-3)
  conditions: tuple[RuleCondition, ...]      effective, deduplicated, ordered (BR-C4-AS-1, AS-6)
  unique_credit_key: str | None              e.g. "unique_credit__aem_2210"
  statements: tuple[(key, template, overridable), ...]   course and category filled in where known
```

- `match(rule, course, overrides)`:
  1. Pick the compiled rule. Use `catalog._compiled[rule.id]` if its `rule is` the object passed in. Otherwise, compile the given rule on the fly (a test-built or foreign rule), so the result is identical either way.
  2. Do one lookup for the course's own key, then one per cross-listing (sorted, first hit wins, BR-C4-MT-2).
  3. Render the assumptions: fill in `course_id`, `requirement_id`, and the listing's display name.

  The cost per candidate is a few dictionary lookups and string formats, with nothing cached across calls.
- `list_supported` returns a precomputed tuple of `RequirementSummary` (copied into a new list per call). `get` is one lookup in a read-only mapping.
- `eligible_course_ids(rule)` returns `frozenset(compiled.entries)`, precomputed.
- Speed tests: P1 (load of the real file), P2 (a generated 1 MiB file), P3 (500 generated candidates, about half listed, some through cross-listings). All use best of 3 with `COURSEFIT_PERF_FACTOR` (C4-NFR-T5).

## 3. Hardened YAML loading (Q3; C4-NFR-S1, L1–L4)
1. **Size first**: open the file and read at most 1 MiB + 1 byte. If more was read, raise `RuleFileError(field="file", error="too_large")` before parsing (L1).
2. **Strict UTF-8** decoding. Undecodable bytes raise `RuleFileError(error="not_utf8")`.
3. **Strict parsing.** PyYAML's libyaml parser (`CSafeLoader`, bundled in the PyYAML wheels) is used when present. First a scan of its parse events rejects anchors, aliases and explicit tags. Then `StrictCSafeLoader` builds the data, with the same Python mapping checks as the pure-Python `StrictSafeLoader`, a `SafeLoader` subclass that does both steps itself and is the fallback when libyaml is missing. *(Code Generation Step 15: this replaces "pure-Python only". Pure-Python parsing of a 1 MiB file takes about 2.3 s, so C4-NFR-P2's 1 s target can't be met with it. Lowering P2 would have changed a requirement. To keep behavior the same on every machine, a parity test checks that both paths give the same data, or the same error code, line and column, for every hostile input and for the real rule file.)*
   - Any **anchor or alias** raises `RuleFileError(error="yaml_alias")`. This is checked on parse events before anything is built, so an alias can't expand into a huge structure.
   - A **repeated mapping key** raises `RuleFileError(error="duplicate_key")`.
   - A **non-string mapping key** raises `RuleFileError(error="non_string_key")`.
   - Only the standard safe tags are resolved. Any other tag, including `!!python/...`, raises `RuleFileError(error="yaml_tag")`.
4. Pydantic validation into `RuleFile`, including the count limits L2 to L4 (`max_length` on the tuples) and BR-C4-LD-2 to LD-7.

Tests cover each case: an alias, a duplicate key, a `!!python/object` tag, a file of 1 MiB + 1 byte, and invalid UTF-8.

## 4. Canonical writing (already decided; C4-NFR-M2, BR-C4-SC-6)
- `CanonicalDumper`, a `SafeDumper` subclass with explicit representers for `RuleFile`, `Program`, `RequirementRule`, `CourseEntry`, `RuleCondition`, `Review` (and its condition items), and `Verification`. The `review` block is written last in each rule and left out when empty. Field order is fixed per model, and `None` and empty optional fields are left out.
- Options: block style, `sort_keys=False`, `allow_unicode=True`, `width` large enough that lines never wrap, `ignore_aliases` set so the writer never emits anchors (and the strict loader stays able to read its own output). Course keys are written as `"AEM 2210"` and dates as ISO strings.
- The output ends with one LF. The first line is a header comment naming the scraper as the writer and pointing reviewers to the PR for review notes. It is fixed text with no timestamp, so the output stays byte-stable.
- Checks: the PBT-02 round-trip `load(dump(f)) == f`, a golden-file test on a small fixed `RuleFile`, and the rescrape-unchanged test (byte-identical output).

## 5. Error reporting without leaking content (Q4; SECURITY-03, SECURITY-15)
- A `RuleFileError` message is built **only** from:
  - the rule ID, when the failing value is inside a rule whose `id` was itself valid;
  - the field path, from Pydantic's `loc` joined with dots, for example `rules.3.courses.0.key`;
  - the error type, Pydantic's `type` or one of the loader codes in §3, for example `string_pattern_mismatch`, `duplicate_key`.

  It never uses Pydantic's `msg` text or `input`, and never any value from the file. The only `ctx` keys read are two that C4's own validators set: `path` (built from list indexes) and `rule_id` (re-checked against BR-ID-5 before use). *(Code Generation Step 2.)* The same applies to YAML parser errors: only the error code and the line and column are reported.
- Example: `rule file invalid: rule business-minor.financial-accounting, field rules.3.conditions.0.kind, error literal_error`.
- This message is safe when the Lambda runtime prints it outside U1's filter at an init failure, and it is what the CI guard test (C4-NFR-R2) and `catalog check` print.
- `from_file` logs `catalog_rule_file_invalid` (exception type and frames only, U1 BR-LOG-4) and re-raises.

## 6. Scraper input handling (Q5; C4-NFR-S3, L5)
- **U7** checks the size (at most 5 MiB, L5) and decodes the file as strict UTF-8 before calling `scrape_program`. A failure is a clear CLI error naming the file and the error type.
- `scrape_program` parses with `BeautifulSoup(html, "html.parser")`. Any parser exception, including `RecursionError` on deeply nested markup, becomes `NotACatalogPageError`. So does a page with no requirement-list tables (the `challenge-page.html` fixture).
- **Only visible text and course codes are read**: table cell text, heading text, and footnote text. No attributes (except the CSS classes used to find the tables), links, scripts, styles, or comments are read or followed. Nothing from the page is executed.
- Extracted text goes through the same validation as the rule file (BR-C4-LD-5) before it is written, so the reviewer sees exactly what the service would load.
- Fixtures: `packages/coursefit-cornell/tests/fixtures/catalog/` holds `is-ba-2026-27.html`, `business-minor-2026-27.html`, `challenge-page.html`, and `README.md` (added 2026-12-13).

## 7. Code Generation gates (Q6, Q7)
- **Fixture gate, partial (Q6)**: the runtime code (models, strict loader, canonical writer, catalog, compiled index, `match`, CI guard test) doesn't wait for the fixtures. The **scraper** steps are blocked until the saved pages and README are **committed**. The Code Generation plan's first scraper step checks this. As of 2026-12-13 the files are in the working tree but not yet committed.
- **Teammate confirmations do not gate (Q7 C)**: the interfaces other units call (`RuleCatalog`: `list_supported`, `get`, `eligible_course_ids`, `match`) are unchanged from `component-methods.md`. T-1 to T-3 (logical-components.md §3) are recorded in `audit.md` as they arrive. If one changes an interface, the design documents and `component-methods.md` are updated first (Team Standing Rule 2).

## 8. Logging (C4-NFR-O1, O2)
| Event | When | Fields |
|---|---|---|
| `catalog_rules_loaded` (info) | Successful construction | `verified_count`, `unverified_count`, `removed_count`, `rules_sha256` (SHA-256 of the file bytes as read) |
| `catalog_rule_file_invalid` (error) | Any `RuleFileError` in `from_file` | `exception_type`, `exception_frames` (added by U1's filter) |

`from_rules` (tests) logs nothing. The four count and hash fields are added to U1's allow-list in Code Generation, with the U1 doc edit and U1 test (C4-NFR-O1).

## 9. Testing patterns
- **Property tests (PBT-02, 03, 07, 08, 09)**: as listed in FD business-logic-model.md §4, using the shared Hypothesis profiles. The rule-file strategy always produces files the strict loader accepts (no aliases, unique keys). Hostile inputs are covered by the example tests in §3.
- **Example tests**: the 21 cases in FD business-logic-model.md §3, plus the loader cases in §3 and the error-message format in §5 (asserting no file value appears in the message).
- **CI guard** (C4-NFR-R2): `test_real_rule_file_is_valid` loads `rules/2026-27.yaml` from the repository root with `load_rule_file`, then checks BR-C4-LD-9.

## 10. Extension compliance
| Rule | Status |
|---|---|
| SECURITY-03 | Compliant: §5, §8 (no values in messages or logs) |
| SECURITY-05 | Compliant: §3, §6 |
| SECURITY-10 | Compliant: dependencies pinned and audited (C4-NFR-S4). libyaml ships inside the pinned PyYAML wheel, so it adds no dependency; the pure-Python loader is kept as a fallback, and a parity test checks it against libyaml |
| SECURITY-13 | Compliant: §3 (strict loader), verified-only catalog |
| SECURITY-15 | Compliant: §1 (init fails closed), §5 |
| Other SECURITY rules | N/A: no storage, endpoint, IAM, network, credentials, or alarms in C4 |
| PBT-02, 03, 07, 08, 09 | Compliant: §9 |
