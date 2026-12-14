# U2 Cornell (C4 Catalog Rules): NFR Design Plan

**Unit**: U2 Cornell (`packages/coursefit-cornell`), component C4 Catalog Rules
**Owner**: Saksham Diwan. C5 Roster Data (Aryan Patel) has its own NFR Design.
**Confirmations needed from**: Uday Tyagi (U6 startup wiring, U5 services), Sai Vamsi Allada (U4 use of `match`), Aditya Mahesh Chandak (U6 image: `rules/` copy, `COURSEFIT_RULES_PATH`, smoke test)
**Depth**: Light. C4 is an immutable in-memory catalog plus an offline tool, so most patterns are small.

## Inputs
- `aidlc-docs/construction/u2-cornell/c4-catalog/functional-design/` (approved 2026-12-13)
- `aidlc-docs/construction/u2-cornell/c4-catalog/nfr-requirements/` (approved 2026-12-13): C4-NFR-P, L, R, S, O, T, M
- U1 NFR Design (`aidlc-docs/construction/u1-platform/nfr-design/`): one `Platform` per instance, built by U6 at startup and passed to services; logging through C11
- Extensions: Security Baseline (enabled), Property-Based Testing in Partial mode

## Category check (all five evaluated)
| Category | Applies? | Covered by |
|---|---|---|
| Resilience | Partly. The only failure is a bad or missing rule file at startup, and the approved answer is fail closed (C4-NFR-R1). No retries are needed: the file is local, and retrying can't fix it. The open points are how the failure is reported without leaking content, and when the catalog is loaded. | Q1, Q4 |
| Scalability | **No design needed.** The catalog is immutable and per instance, so it scales with Lambda instances and shares no state. The size caps (C4-NFR-L1 to L4) bound memory: a file at the cap is well under 50 MB in memory. | Rationale here |
| Performance | Yes: `match` over 500 candidates in 5 ms (C4-NFR-P3) | Q2 |
| Security | Yes: YAML hardening beyond `safe_load`, error messages, untrusted HTML | Q3, Q4, Q5 |
| Logical components | Yes: how C4's parts are built and handed to U4, U5, U6, U7. **No queue, cache service, or circuit breaker**: the catalog lives in memory and makes no remote calls. | Q1, Q6, Q7, and `logical-components.md` |

## Plan Steps
- [x] 1. Analyze the approved functional design and NFR requirements
- [x] 2. Collect answers to the questions below (letter plus reason, Team Standing Rule 3)
- [x] 3. Resolve any ambiguous answers (none: all 7 answers clear and consistent)
- [x] 4. Write `u2-cornell/c4-catalog/nfr-design/nfr-design-patterns.md`: startup and wiring, the compiled match index, hardened YAML loading, canonical writing, error reporting, scraper input handling, logging, testing patterns
- [x] 5. Write `u2-cornell/c4-catalog/nfr-design/logical-components.md`: each C4 part, what it owns, its interface, and who uses it
- [x] 6. Record the items for teammates to confirm (section below)
- [x] 7. Check for changes to `requirements.md`, `stories.md`, `component-methods.md`, or the approved C4 design (Team Standing Rules 1 and 2), and propose the edits
- [x] 8. Check against the Security Baseline and PBT rules, then present the completion message

## Already decided (no question needed)
- **Canonical writer**: a `SafeDumper` subclass with explicit representers for each model, block style, fixed key order, `width` large enough that lines never wrap, `allow_unicode=True`, LF endings. A golden-file test and the round-trip property catch any output change from a PyYAML upgrade (C4-NFR-M2).
- **Logging**: `from_file` logs `catalog_rules_loaded` on success. On failure it logs `catalog_rule_file_invalid` and then re-raises (C4-NFR-O1). `configure_logging()` must run before the catalog loads (U6, see T-1).
- **No retries, no reload**: the file is local and read once (C4-NFR-R5).

---

## Items for teammates to confirm

Not answered here. Each confirmation is logged in `audit.md`. Question 7 (answer C): they don't gate Code Generation.

| # | For | Item | Status |
|---|---|---|---|
| T-1 | **Uday** (U6 handler, U5 services) | U6 builds one `FileRuleCatalog` at cold start, after `configure_logging()` and next to `Platform.create`, and passes it to U5 services (S1 uses `get` to validate `requirement_id`; the `list_requirements` tool uses `list_supported`). A load failure fails the Lambda init (Q1). | Pending |
| T-2 | **Sai** (U4) | U4 resolves `eligible_course_ids` keys to `CourseId`s through C5, runs `match` on every candidate with the plan's overrides as `Mapping[str, bool]`, and copies `RuleMatch.assumptions` into `Recommendation.assumptions` (FD business-logic-model §5). | Pending |
| T-3 | **Aditya** (U6 image) | The image copies `rules/`, sets `COURSEFIT_RULES_PATH`, and its smoke test fails if the catalog doesn't load (C4-NFR-R4). | Pending |

---

# Questions

Answer each with a letter **and a reason**, for example `A: same pattern as U1`.

## Question 1
When and where should the catalog be loaded in the deployed service?

A) **Once per Lambda instance, at cold start**, in U6's startup code next to `Platform.create`, and passed to services the same way as the `Platform` (no global instance). A bad file fails the Lambda init, so no request is ever served without a catalog. Tests build catalogs from fixture files or with `FileRuleCatalog.from_rules(...)`. (Recommended: matches U1's pattern, and surfaces a bad file at deploy rather than on the first student request.)

B) Lazily, on the first tool call that needs it, cached in a module-level variable. Cold starts are slightly faster, but a bad file only shows up as a failed request, and global state makes tests harder.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: It matches U1's pattern: one object per Lambda instance, built at cold start and passed in. A bad rule file then fails at deploy, not on a student's first request, and tests can build their own catalogs without global state.

## Question 2
How should `match` meet the 5 ms target for 500 candidates (C4-NFR-P3)?

A) **Compile each verified rule at load time** into an immutable index: a mapping from `CourseKey` to a compiled entry that holds the effective conditions (BR-C4-AS-1), the precomputed assumption-key slug, and the partly filled statement templates. `match` does one lookup for the course's own key, then one per cross-listing. The catalog keeps the index by rule ID. If `match` gets a rule object that isn't the catalog's own (for example a test-built rule), it compiles that rule on the fly, so results are the same either way. (Recommended: constant time per candidate, with nothing cached across calls.)

B) Scan the rule's course list on every call. Simpler, but 500 candidates against 300 entries is 150,000 comparisons per turn, which risks P3.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Compiling each rule into an index at load time makes match a constant-time lookup per candidate. That safely meets the 5 ms target for 500 candidates, where scanning 300 entries per candidate risks it. Falling back to compile-on-the-fly keeps test-built rules working.

## Question 3
`yaml.safe_load` blocks object construction, but it still accepts anchors and aliases (a small file can expand into a huge structure), and it silently keeps the last value when a mapping key is repeated (a reviewer could see one value and the service use another). How should loading be hardened?

A) Use a **strict loader**, a subclass of PyYAML's pure-Python `SafeLoader`, that rejects any anchor or alias, any repeated mapping key, and any non-string key with a `RuleFileError`. Read at most 1 MiB + 1 byte and reject the file before parsing if it is larger (C4-NFR-L1). Count limits (L2 to L4) are checked during validation. (Recommended: closes both gaps for a few lines of code.)

B) Plain `safe_load` with the size cap. Rely on the post-parse count limits to catch alias expansion, and accept that a duplicate key wins silently.

C) Other (please describe after [Answer]: tag below)
 
[Answer]: A: safe_load alone still allows aliases that expand a small file into a huge structure. It also lets a repeated key win silently, so a reviewer could approve one value while the service uses another. A strict loader closes both for a few lines.

## Question 4
What should a `RuleFileError` message contain? On a Lambda init failure, the runtime writes the exception message to CloudWatch itself, outside U1's log filter. Pydantic's default error text also includes the offending **input value**.

A) Build the message only from the **rule ID** (when known), the **field path** (Pydantic's `loc`, such as `rules.3.courses.0.key`), and the **error type** (such as `string_pattern_mismatch`), never from Pydantic's message text or the input value. That is the same rule as U1's settings errors: name the setting, never its value. The CI test and `catalog check` print the same message. (Recommended: safe in the runtime's own output, and still enough to find the problem.)

B) Use Pydantic's full error text. The rule file is a public, reviewed repository file, so its values aren't secret, and the full text is easier to debug.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: The Lambda runtime prints the exception message to CloudWatch outside U1's log filter. Pydantic's default text includes the input value. Building the message from rule ID, field path and error type is the same rule as U1's settings errors, and it's still enough to find the problem.

## Question 5
How should the offline scraper handle its HTML input, which is untrusted (C4-NFR-S3)?

A) U7 checks the size (C4-NFR-L5) and decodes the file as **strict UTF-8**, rejecting undecodable bytes. `scrape_program` parses with `html.parser`, and a parse that fails (including a `RecursionError` on deeply nested markup) becomes `NotACatalogPageError`. Only visible text and course codes are extracted: no attributes, scripts, links, or styles are read. Extracted text is validated (BR-C4-LD-5) before it is written. (Recommended)

B) Parse whatever is given, and let any parser exception propagate to U7 unchanged

C) Other (please describe after [Answer]: tag below)

[Answer]: A: The saved HTML is untrusted input. Strict UTF-8, turning parser failures into NotACatalogPageError, and reading only visible text and course codes keep the scraper from acting on anything in the page.

## Question 6
The saved catalog pages must be committed before Code Generation (C4-NFR-T3). How strict should that gate be?

A) **Partial gate.** The Code Generation plan (Part 1) and the runtime code (models, loader, writer, catalog, match, CI guard test) can go ahead without the fixtures. The **scraper** steps (HTML selectors, extraction, scraper example tests) are blocked until both saved pages and their README are committed. The plan's first scraper step checks this. (Recommended: the runtime part, which U4 and U5 depend on, isn't held up by a manual browser step.)

B) **Full gate.** No C4 code is generated until the fixtures are committed

C) Other (please describe after [Answer]: tag below)

[Answer]: A: The runtime code is what U4 and U5 depend on, and it shouldn't wait on a manual browser step. Only the scraper steps need the saved pages, so only those are blocked.

## Question 7
Should the teammate confirmations T-1 to T-3 gate C4 Code Generation, as U1's did?

A) **Gate on T-1 and T-2 only**, because they set how other units call C4. T-3 (Aditya's image) is checked in U6's own work and in Build and Test, so it doesn't block C4 code. If a confirmation changes an interface, the design and `component-methods.md` are updated first (Team Standing Rule 2). (Recommended)

B) Gate on all three

C) No gate. Record confirmations as they arrive.

D) Other (please describe after [Answer]: tag below)

[Answer]: C, The interfaces are already written in component-methods.md, with eligible_course_ids and match unchanged. Record confirmations as they arrive. If one changes an interface, update the design docs first (standing rule 2).
