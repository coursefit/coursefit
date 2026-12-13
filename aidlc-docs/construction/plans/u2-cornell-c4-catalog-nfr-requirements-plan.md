# U2 Cornell (C4 Catalog Rules): NFR Requirements Plan

**Unit**: U2 Cornell (`packages/coursefit-cornell`), component C4 Catalog Rules (`catalog/`, offline scraper in `catalog/scraper/`)
**Owner**: Saksham Diwan. C5 Roster Data (Aryan Patel) has its own NFR plan.
**Depth**: Light to standard. At runtime C4 is an in-memory lookup loaded once at startup, with no network, database, or secrets. The offline scraper reads local files only. The NFR work is mostly the tech stack (YAML and HTML libraries), startup cost, the test fixtures, and keeping a bad rule file out of production.

## Inputs
- `aidlc-docs/construction/u2-cornell/c4-catalog/functional-design/` (approved 2026-12-13)
- U0 NFR decisions (`aidlc-docs/construction/u0-contracts/nfr-requirements/`): Python 3.12, Hypothesis profiles, ruff, strict mypy, pip-audit, CI
- U3's speed-test convention (best of 3, `COURSEFIT_PERF_FACTOR`, CI factor 2)
- `requirements.md`: NFR-1.1, NFR-2.6, NFR-3.1, NFR-4.1 to NFR-4.4; FR-7.1, FR-7.2

## Plan Steps
- [x] 1. Analyze the functional design for NFR impact
- [x] 2. Collect answers to the questions below (letter plus reason, Team Standing Rule 3)
- [x] 3. Resolve any ambiguous answers (clarification CQ1 = A: add 4 log fields to U1's allow-list in Code Generation)
- [x] 4. Write `u2-cornell/c4-catalog/nfr-requirements/nfr-requirements.md`: performance, size limits, reliability (fail closed), security, testability (PBT-02, 03, 07, 08, 09), fixtures, maintainability
- [x] 5. Write `u2-cornell/c4-catalog/nfr-requirements/tech-stack-decisions.md`
- [x] 6. Requirements and stories impact check (Team Standing Rule 1), then present the completion message

## Already decided (no question needed)
- **Beautiful Soup replaces httpx for catalog HTML** (user, 2026-12-13). C4 makes no HTTP requests: the scraper parses browser-saved pages with Beautiful Soup (BR-C4-SC-1). httpx stays in U2 for C5's roster client only. NFR-4.1 still lists both, which is correct for U2 as a whole.
- **The saved catalog pages must be committed as test fixtures before Code Generation** (user, 2026-12-13). The HTML selectors in BR-C4-SC-2 are fixed from those files, and the scraper's example tests (business-logic-model.md §3) run against them. Question 4 covers how they are stored.
- From U0: Python `>=3.12,<3.13`, the uv workspace and one lock file, Hypothesis with the shared `dev` and `ci` profiles (PBT-08, PBT-09), ruff, strict mypy, pip-audit in CI.
- Changing the rule file requires a redeploy. The service never reloads it while running.

---

# Questions

Answer each with a letter **and a reason**, for example `A: already used elsewhere`.

## Question 1
Which YAML library should read and write `rules/2026-27.yaml`?

A) PyYAML. Load with `yaml.safe_load` only, and write with a small safe dumper that fixes key order, quoting, and line width, so output is byte-stable (BR-C4-SC-6). It is small, widely used, and the version is pinned in `uv.lock`. Comments a reviewer adds by hand are lost on the next rescrape, so review notes go in the PR, not in the file. (Recommended)

B) ruamel.yaml in round-trip mode. Reviewer comments in the file survive a rescrape, but it is larger, slower to load, and its output is harder to keep byte-stable across versions.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: PyYAML with safe_load only, and a small dumper we control, gives the byte-stable output BR-C4-SC-6 needs. Review comments belong in the PR, since the scraper rewrites the file anyway.

## Question 2
Which parser backend should Beautiful Soup use?

A) The standard library's `html.parser`. It is pure Python, needs no compiled dependency, and is deterministic. The catalog pages are small, so speed doesn't matter. (Recommended)

B) `lxml`. It is faster and more forgiving of broken markup, but it adds a compiled dependency to the workspace and the Lambda image, for an offline tool.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: The pages are small and the scraper is an offline tool, so the standard-library html.parser is enough. It adds no compiled dependency to the workspace or the Lambda image, and it parses the same way on every machine.

## Question 3
What speed and size targets should C4 meet? They are measured on a developer laptop with U3's convention (best of 3, scaled by `COURSEFIT_PERF_FACTOR`, factor 2 in CI).

A) Loading the real rule file and building the catalog at startup takes **at most 100 ms**, and a 1 MiB file (the cap) at most 1 second, so it doesn't strain the cold start. `match` over **500 candidates** takes **at most 5 ms** in total, a small share of NFR-1.1's 60 seconds. Size caps: 1 MiB file, 200 rules, 300 course entries per rule, 20 conditions per rule. (Recommended)

B) No speed targets. C4 is too small to matter, and only correctness is tested.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: The targets are tiny: 100 ms startup and 5 ms to match 500 candidates. They follow U3's best-of-3 convention, which already fixed the flaky speed test. The size caps (1 MiB file, 200 rules, 300 courses per rule) bound a bad or malicious file.

## Question 4
How should the saved catalog pages be stored as test fixtures?

A) Commit the full pages, exactly as saved ("HTML only"), in `packages/coursefit-cornell/tests/fixtures/catalog/` as `is-ba-2026-27.html` and `business-minor-2026-27.html`. A `README.md` beside them records each page's URL, the save date, and who saved it. Ruff and pre-commit checks skip the folder. When the published page changes, the fixture is replaced in the same PR as the rescraped rule file. Also add one small handwritten file for the bot-challenge case (no list tables). (Recommended: tests the real page structure.)

B) Commit trimmed copies that keep only the requirement-list blocks. Smaller diffs, but the scraper isn't tested on the page around them.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Full saved pages test the scraper on the real page structure, which is what the selectors depend on. A README records the URL and save date. The challenge-page case needs its own small handwritten file.

## Question 5
Where should the rule file live, and how does the deployed service find it? `unit-of-work.md` says `rules/2026-27.yaml` at the repository root.

A) Keep `rules/2026-27.yaml` at the repository root, where reviewers expect it. The service reads it from a path set by `COURSEFIT_RULES_PATH`, which defaults to `rules/2026-27.yaml`. Aditya's U6 image copies the `rules/` folder in. The image smoke test fails if the file is missing. (Recommended: no change to the documented location.)

B) Move it into the package as package data (`coursefit_cornell/catalog/data/2026-27.yaml`) and load it with `importlib.resources`. Every install carries it, so U6 needs no copy step, but the location in `unit-of-work.md` changes.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: The path in unit-of-work.md stays as documented, and reviewers expect rules/ at the repo root. COURSEFIT_RULES_PATH makes it configurable. The image smoke test catches a missing file before deploy.

## Question 6
How should a bad rule file be kept out of production before U7's `catalog check` exists? A bad file stops the service from starting (FD Q9), so a broken merge would take down the whole MCP service.

A) Add a pytest test now that loads the real `rules/2026-27.yaml` and checks every BR-C4-LD rule, plus 2–3 verified rules per program (BR-C4-LD-9). It runs in the existing CI on every PR, so a bad file can't merge. U7's `catalog check` later calls the same validation function. (Recommended)

B) Wait for U7 and add `catalog check` as its own CI step then

C) Other (please describe after [Answer]: tag below)

[Answer]: A: A bad file stops the service from starting, so a broken merge would take the whole MCP service down. A pytest test on the real file runs in CI on every PR and blocks that. U7's catalog check can reuse the same function later.

## Question 7
What should C4 log?

A) One startup event, `catalog_rules_loaded`, with the verified, unverified, and removed counts and the file's SHA-256 (so a deploy can be traced to a file version). On `RuleFileError`, one error event naming the rule ID and field, never the file's contents. Nothing per request: matching happens on every turn, and U4 and U6 already log the tool call. Logging goes through the standard `logging` module under the `coursefit.catalog` logger, so U1's formatter (C11) structures it. (Recommended)

B) Also log each `get` miss (unsupported requirement requests) to see what students ask for

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Log one startup event with counts and the file hash, so a deploy can be traced to a file version. On error, name only the rule ID and field, never contents. Per-request logging would be noise, since U4 and U6 already log tool calls.
