# U7 Admin CLI: Functional Design Plan

**Unit**: U7 Admin CLI (`apps/admin-cli`, import name `coursefit_admin`), component **C13**, entry point `coursefit-admin`
**Owner**: Saksham Diwan. Aryan Patel reviews the `roster` commands, which wrap C5.
**Depends on**: U0 Contracts; U1 Platform (`Access.issue_key`, `Access.revoke_key`, `Database`, `PlatformSettings`, logging); U2 C4 (`scrape_into_file`, `MergeReport`, `load_rule_file`); U2 C5 (`RosterClient`, `parse_raw_class`, `map_class`, `RosterRefresher`, `AdvisoryLock`). All are merged on master.
**Stories**: US-7.1 (primary). Supporting: US-7.2, US-7.3 (`catalog check`), US-7.4 (`roster snapshot`, `roster inspect-fields`).
**Requirements**: FR-1.1, FR-7.1, FR-7.2, FR-7.4, FR-7.5, NFR-2.3. Security Baseline is enabled (SECURITY-03, 05, 12 and 15 apply here).
**Build order**: keys, then catalog, then roster (user's suggestion, 2026-12-14).
**Depth**: Light. U7 adds no domain logic of its own. This stage fixes the command surface, inputs, outputs, exit codes and failure behavior, so Code Generation doesn't have to make those decisions.

## Stage applicability note
The approved Units Generation table (`unit-of-work.md`, "Construction Stage Applicability per Unit") marks U7 Functional Design as **SKIP (thin wrapper)**. On 2026-12-14 the user asked to begin it. Question 1 records that decision. If the answer is A, `unit-of-work.md` gets a one-row edit (Rule 1 prompt, proposed below).

## Fixed constraints (from the user, not open questions)
- `catalog scrape` reads a browser-saved HTML file only. It never fetches catalog.cornell.edu, and it rejects an `http://` or `https://` argument where a file path is expected.
- No secrets or API keys in the repository: database access comes from the environment at run time, and tests use fakes or the disposable Postgres fixture.
- `catalog check` must pass against `rules/2026-27.yaml` (six verified rules: 3 IS BA, 3 Business minor). The command's own tests use fixture rule files.

## Plan Steps
- [x] 1. Analyze the unit context (unit definition, C13, wrapped U1/C4/C5 interfaces, stories US-7.1 to US-7.4)
- [x] 2. Collect answers to the questions below (letter plus reason, Team Standing Rule 3)
- [x] 3. Resolve any ambiguous answers (none: all twelve are A with reasons; no clarification file)
- [x] 4. Write `u7-admin-cli/functional-design/domain-entities.md`: the command set and arguments, the run configuration (database source), the result shapes each command prints, and the exit-code table
- [x] 5. Write `u7-admin-cli/functional-design/business-rules.md`: the key-output rules, the `catalog check` checks, the scrape input rules, the roster rules (rate limit, lock, deadline), and the error and logging rules (no values or secrets in output)
- [x] 6. Write `u7-admin-cli/functional-design/business-logic-model.md`: the flow of each command, example runs (success and failure), and the testable properties (PBT-01 analysis; PBT is advisory for U7 except PBT-02, 03, 07, 08 and 09 where they apply)
- [x] 7. Update `component-methods.md` (C13 command lines) where the answers change them (Team Standing Rule 2), run the requirements and stories impact check (Team Standing Rule 1), then present the completion message

Frontend components: N/A.

---

# Questions

Answer each with a letter **and a reason**, for example `A: matches how U6 reads the database`.

## Question 1
`unit-of-work.md` marks U7 Functional Design as SKIP ("thin wrapper"). Should it run?

A) Run a light Functional Design (this plan). It records the command surface, exit codes, and the `catalog check` and `roster` behavior before code is written. Update the applicability table to "EXECUTE (light: command surface)". (Recommended: Questions 3 to 12 are real decisions, such as how the CLI reaches the database and what `inspect-fields` does, and Code Generation shouldn't make them silently.)

B) Keep the SKIP. Move these questions into the NFR Requirements or Code Generation plan and go straight to NFR Requirements.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Questions 3 to 12 are real decisions, such as database access and what inspect-fields does. Code Generation shouldn't make them silently, and the light version is cheap.

## Question 2
Should `catalog check` and `catalog scrape` need a database or AWS access?

A) No. The `catalog` commands are fully offline and file-only, so they run in CI and on any laptop without credentials. Only `keys` and `roster snapshot` need a database. (Recommended: C4 is file-based, and CI can run `catalog check` with no secrets.)

B) Other (please describe after [Answer]: tag below)

[Answer]: A: C4 is file-based, so the catalog commands stay offline and CI can run them with no secrets.

## Question 3
How do `keys` and `roster snapshot` find the database? No credentials may be in the repository.

A) From the environment only, in one of two modes. **AWS**: `COURSEFIT_DB_SECRET_ARN` (the existing `PlatformSettings.from_env`), read through Secrets Manager with the operator's own AWS credentials. **Local** (the fallback if the deploy go/no-go fails): `COURSEFIT_DB_HOST`, `_PORT`, `_NAME`, `_USER` and `_PASSWORD`, with `sslmode=disable` allowed only for `localhost`. Setting both modes, or neither, is a configuration error. (Recommended: one rule for both demo paths, and nothing secret is ever passed as a command-line argument, where shell history would keep it.)

B) AWS mode only (Secrets Manager ARN). The local fallback uses a temporary secret or isn't supported by the CLI.

C) A single connection-string variable (`COURSEFIT_DATABASE_URL`) for both modes

D) Other (please describe after [Answer]: tag below)

[Answer]: A: one rule covers both demo paths, including the local fallback if the AWS deploy isn't ready. Nothing secret goes on the command line or into the repo.

## Question 4
How should `keys issue --label <name>` show the new key? It is shown only once, and only its hash is stored (US-7.1, BR-KEY-3).

A) The key alone goes to **stdout** on one line. The client ID, label, creation time and a "shown once, store it now" warning go to **stderr**. That way `coursefit-admin keys issue --label x | pbcopy` copies only the key, and the ID stays on screen for a later `revoke`. (Recommended: the key appears exactly once and is easy to pipe; nothing else contains it.)

B) Print a single block to stdout with the client ID, label and key, plus the warning

C) Write the key to a new file with mode 0600 (the command refuses to overwrite an existing file) and print only the client ID and the file path

D) Other (please describe after [Answer]: tag below)

[Answer]: A: the key appears once, on stdout, so it pipes cleanly. The client ID stays on screen on stderr for a later revoke.

## Question 5
`keys revoke` takes a client ID. How does an operator find the ID if it wasn't noted at issue time? (Labels aren't unique, so they can't safely identify a client.)

A) Add `keys list`: one row per client with client ID, label, created time and revoked time. It never shows hashes or keys. (Recommended: without it, a leaked key whose ID was lost can't be revoked without hand-written SQL. **Rule 1:** this adds a command beyond C13 and would add an acceptance criterion to US-7.1. That edit would be proposed for approval, not made.)

B) No new command. The operator records the client ID printed at issue time (Question 4). For a lost ID, a teammate queries the `clients` table directly.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: without keys list, a leaked key with a lost client ID can't be revoked without hand-written SQL. Labels aren't unique, so they can't identify a client.

## Question 6
What exactly does `catalog check` verify? `unit-of-work.md` says it "fails on any unverified demo rule or one missing a `source_url`". The rule file holds 35 rules, 29 of them unverified, which is expected: unverified rules are ignored at load (FR-7.2).

A) The rule file **is** the demo set: the verified rules are the demo categories. The check fails if the file doesn't load (the C4 schema, fail closed), if any program has fewer than 2 or more than 3 verified rules (BR-C4-LD-9), or if any verified rule lacks a `source_url` under its program's catalog page, or lacks verification metadata (who and when). Unverified rules are counted and reported but never fail the check. The LD-9 check moves into the CLI's check function, and the existing C4 test calls that function, so there is a single implementation. (Recommended: no second list to keep in sync, and the "unverified demo rule" wording becomes "a program below 2 verified rules".)

B) Keep a separate list of the chosen demo rule IDs (for example under `rules/`), and also fail if any listed ID is missing or unverified, in addition to A's checks

C) Other (please describe after [Answer]: tag below)

[Answer]: A: the verified rules are the demo set, so there is no second list to keep in sync. This also matches how PR #13 enforced BR-C4-LD-9, and 29 unverified rules are expected.

## Question 7
How are `catalog check` and the real rule file tested? You asked for fixture rule files in tests, and for the check to pass on `rules/2026-27.yaml`.

A) The command's tests use small fixture rule files under `apps/admin-cli/tests/fixtures/`: a passing file, and one failing file per check (a program with 1 verified rule, a program with 4, a verified rule with no `source_url`, a schema error). Separately, CI runs `coursefit-admin catalog check rules/2026-27.yaml` as its own step, so the real file is checked by the shipped command and not by a unit test. (Recommended: tests don't break when the real file changes, and the real file is still guarded on every PR.)

B) As A, plus one test that runs the check on the real `rules/2026-27.yaml`

C) Other (please describe after [Answer]: tag below)

[Answer]: A: fixture tests don't break when the real file changes. A separate CI step runs the shipped command on rules/2026-27.yaml, so the real file is still guarded on every PR.

## Question 8
What does `catalog scrape` take and print? C13 lists `--program` and `--out` but not the saved page.

A) `catalog scrape --program is-ba|business-minor --html <saved-page.html> [--rules rules/2026-27.yaml]`. It calls `scrape_into_file` and prints the `MergeReport` as counts plus rule IDs: added, unchanged, reset to unverified, removed from source, orphaned review conditions. It exits 0 when the merge succeeds, but prints a warning if any **verified** rule was reset to unverified, because that will make `catalog check` fail until the rule is re-verified. (Recommended: the scrape did its job, and `catalog check` remains the one gate.)

B) As A, but exit non-zero when any verified rule is reset to unverified

C) Other (please describe after [Answer]: tag below)

[Answer]: A: the scrape did its job when the merge succeeded. A warning about a reset verified rule is enough, because catalog check is the single gate.

## Question 9
What should `roster inspect-fields --term SP27` do? The SP27 field mapping was already inspected (2026-12-12, 361 classes) and recorded in `c5-roster/functional-design/field-mapping.md` (FR-7.5).

A) A **drift check**. Fetch a small sample of subjects through `RosterClient` (default INFO, CS and STSCI; `--subject` to change; 1 request per second), then parse and map every class with `parse_raw_class` and `map_class`. Print counts only: classes mapped, skips by reason, and any top-level keys the recorded mapping doesn't know, or expects but are missing. It writes nothing. Exit 1 if any class fails to map or an expected key is missing. (Recommended: tells the team before a refresh whether Cornell changed the shape, and prints no course text.)

B) A raw dump. Write the fetched JSON for the chosen subjects to a local file for a person to inspect by hand.

C) Both: A's report, plus `--save <dir>` to keep the raw JSON

D) Other (please describe after [Answer]: tag below)

[Answer]: A: a drift check tells the team whether Cornell's fields changed before a refresh. It writes nothing and prints no course text.

## Question 10
What should `roster snapshot --term SP27` do?

A) The same refresh the U6 job runs: `RosterRefresher(RosterClient(), PostgresRosterRepository(db), lock=AdvisoryLock(db)).refresh(term, deadline=...)`, with a default deadline of 10 minutes (the job's Lambda timeout; `--deadline-minutes` to change it). It prints the `RefreshReport` counts. Exit 0 if the snapshot was swapped, 1 if it failed and the previous snapshot was kept, and 4 if a refresh was already running. (Recommended: one code path for the job and the operator. The advisory lock stops the CLI and the scheduled job from both calling Cornell at once, which keeps FR-7.4's 1 request per second.)

B) As A, plus `--dry-run`, which fetches and maps but doesn't swap

C) Other (please describe after [Answer]: tag below)

[Answer]: A: one code path for the job and the operator. The advisory lock keeps FR-7.4's 1 request per second. --dry-run is extra scope with two days left.

## Question 11
What exit codes and error output should all commands share?

A) `0` success; `1` the operation ran and failed (a check failed, a refresh failed, an unknown client ID on revoke); `2` usage error (bad or missing arguments); `3` configuration or environment error (missing environment variable, database unreachable, unreadable file); `4` a refresh is already running. Errors print one line to stderr, `error: <code>: <safe message>`, using the same codes-and-paths-only messages as C4 and U1 (SECURITY-03, SECURITY-15). There is no traceback and no `--debug` flag, so no secret or value can leak through an exception. (Recommended: scripts and CI can tell "failed" from "misconfigured", and output stays safe.)

B) `0` success and `1` any failure, with the same safe one-line messages

C) Other (please describe after [Answer]: tag below)

[Answer]: A: scripts and CI can tell "failed" from "misconfigured". One-line errors with no traceback keep secrets from leaking (SECURITY-03 and 15).

## Question 12
How should the CLI handle logs from the U1, C4 and C5 code it calls? They use U1's redacted JSON logger.

A) Configure U1 logging at WARNING to stderr. Normal runs show only the CLI's own human-readable output, and real problems still appear as redacted JSON. `--verbose` lowers the level to INFO. (Recommended: readable output by default, and the U1 redaction allow-list still applies to everything logged.)

B) INFO JSON logs to stderr on every run

C) Other (please describe after [Answer]: tag below)

[Answer]: A: output stays readable by default, and the U1 redaction still applies. --verbose is there when you need detail.
