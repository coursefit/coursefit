# U7 Admin CLI: Code Generation Plan

**This plan is the single source of truth for U7 Code Generation.** Steps run in order, and each is checked off as soon as it's done. Under Team Standing Rule 2, any design decision made while coding updates the U7 design documents (and `component-methods.md` if an interface changes) before the next step, and is logged in `audit.md`. Under Rule 1, each such change is checked against `requirements.md` and `stories.md`, and any impact is raised with Saksham before continuing.

**Build order (user, 2026-12-14):** local mode first (keys, then catalog, then roster). The admin Lambda handler, `AdminTransport` and AWS mode come last.

## Unit context
- **Unit**: U7 Admin CLI, component C13. App `apps/admin-cli`, distribution `coursefit-admin`, import name `coursefit_admin`, console script `coursefit-admin`.
- **Owner**: Saksham Diwan. Branch `u7-admin-cli`. Aryan Patel reviews the `roster` steps (they wrap C5).
- **Project type**: greenfield uv workspace. Code goes in `apps/admin-cli/`, with small additions in `packages/coursefit-platform` (U1) and `packages/coursefit-cornell` (C4), both owned by Saksham. Never in `aidlc-docs/`.
- **Depends on**:
  - U0 `coursefit-contracts`.
  - U1 `coursefit-platform`: `Access`, `Database`, `StaticCredentials`, logging, metrics, `FakeAccess`.
  - U2 `coursefit-cornell`: C4 loader, scraper and new check; C5 client, mapping, refresher.
  - `boto3` (U1's pin).
- **Consumers**: operators (P4). U6 bundles `coursefit_admin.lambda_handler.handler` (open item, Uday and Aditya).
- **Stories**: US-7.1 (primary); US-7.2, US-7.3, US-7.4 (supporting).
- **Database entities**: none new. Uses `clients` (U1) and the roster tables (C5). No migration.
- **Design inputs** (approved 2026-12-14): `u7-admin-cli/functional-design/` (revised by NFR Q1 to Q3) and `u7-admin-cli/nfr-requirements/`.

## Layers that do not apply
Frontend, migrations and IaC are N/A. The admin Lambda's infrastructure is Aditya's (U6 Infrastructure Design). The "API layer" here is the command-line parser and the admin Lambda event.

## Files

```text
pyproject.toml                                  # dev group: coursefit-admin, boto3-stubs[lambda]; source; mypy_path; pytest pythonpath
.github/workflows/ci.yml                        # mypy path apps/admin-cli; `catalog check` step
apps/admin-cli/
  pyproject.toml                                # deps: contracts, platform, cornell (workspace), boto3; script coursefit-admin
  README.md                                     # both modes, placeholder values only
  src/coursefit_admin/
    __init__.py, py.typed
    cli.py                                      # main(), argparse tree, --verbose
    runner.py                                   # run flow: logging/metrics setup, exception -> (code, exit), Ctrl-C 130
    errors.py                                   # AdminError and the code/exit table (FD §6, §7)
    output.py                                   # the only stdout/stderr writer (ruff T20)
    config.py                                   # RunMode: LocalMode (Step 4), AwsMode (Step 13)
    commands/keys.py                            # issue/revoke/list bodies over Access
    commands/catalog.py                         # scrape/check
    commands/roster.py                          # inspect-fields (drift), snapshot (local; AWS in Step 13)
    drift.py                                    # RecordedKeys, DriftReport, key walk
    events.py                                   # AdminEvent, AdminResponse (Step 11)
    lambda_handler.py                           # handler(event, context) (Step 11)
    transport.py                                # AdminTransport, InProcessTransport, Boto3Transport (Step 12)
  tests/
    u7_support.py                               # run_cli() helper capturing stdout/stderr/exit
    u7_db.py, conftest.py                       # disposable Postgres 17 fixture (Question 3)
    fixtures/rules/                             # pass.yaml, too-few.yaml, too-many.yaml, url-outside.yaml, schema-error.yaml
    test_admin_runner.py, test_admin_keys.py, test_admin_catalog.py,
    test_admin_roster.py, test_admin_handler.py, test_admin_transport.py,
    test_admin_aws_mode.py, test_admin_properties.py
packages/coursefit-platform/.../observability/metrics.py    # configure_metrics (Step 3)
packages/coursefit-platform/.../access/{service.py,keys.py}, testing.py   # list_clients, ClientInfo (Step 3)
packages/coursefit-cornell/.../catalog/check.py, __init__.py               # check_rule_file, RuleFileCheck (Step 5)
packages/coursefit-cornell/tests/test_catalog_rule_file.py                # LD-9 test calls check_rule_file (Step 5)
```

## Steps

### Part A: local mode

- [x] **Step 1. Skeleton.**
  - Create `apps/admin-cli` (pyproject, `py.typed`, an empty `cli.main` that prints usage).
  - Add it to the root dev group, the uv sources, `mypy_path` and pytest `pythonpath`.
  - Run `uv lock`.
  - Add `apps/admin-cli` to the CI mypy step.
  - Check: `uv run --package coursefit-admin coursefit-admin --help` exits 0.
- [x] **Step 2. Core: `errors`, `output`, `runner`, `cli`.**
  - The argparse tree registers all seven commands, with handlers stubbed. Usage errors exit 2 (FD §6).
  - The runner maps known errors to one stderr line (`error: <code>: <message>`) and anything else to `internal`. Ctrl-C exits 130.
  - Logging: U1 `configure_logging(WARNING)`, or INFO with `--verbose`.
  - Tests: exit-code table, usage errors, no traceback ever printed, the marker-value safety test (FD §8).
- [x] **Step 3. U1 additions** (own commit).
  - `configure_metrics(stream | None)`, with the Lambda default unchanged.
  - `ClientInfo` and `Access.list_clients()` in `PostgresAccess` and `FakeAccess`. `FakeAccess` also records labels and creation times.
  - Tests: metric routing; `list_clients` on Postgres (order, revoked rows, no hash column) and on the fake.
  - The runner turns metrics off, or sends them to stderr with `--verbose` (FD OUT-1).
- [x] **Step 4. `keys` commands, local mode** (US-7.1).
  - `config.LocalMode` from `COURSEFIT_DB_*`, with the `sslmode` rule (FD CF-3) and `not_configured` naming the missing variables.
  - `issue`, `revoke` and `list` bodies take an `Access`, so the same bodies serve the Lambda in Step 11.
  - Tests: E1 to E7; property "stdout is exactly the key; stderr never contains it" (PBT-03); E5 on Postgres.
- [x] **Step 5. C4 addition** (own commit).
  - `check_rule_file(rule_file) -> RuleFileCheck` in `coursefit_cornell.catalog.check`, exported.
  - Rewrite `test_ld9_each_program_has_two_to_three_verified_rules` to call it.
  - Unit tests for the 1, 2, 3 and 4 verified cases and a program with no rules.
- [x] **Step 6. `catalog` commands** (US-7.2, US-7.3).
  - `scrape`: refuses URL arguments (exit 2); records `was_verified`; prints `MergeReport`; warns on reset verified rules.
  - `check`: `load_rule_file` then `check_rule_file`.
  - Fixture rule files in `tests/fixtures/rules/`.
  - Tests: E8 to E12 (E9 uses C4's saved IS BA page fixture), plus the check-versus-oracle property over C4's rule-file strategies (PBT-07).
- [x] **Step 7. CI `catalog check` step.** Add `uv run coursefit-admin catalog check rules/2026-27.yaml` to CI. Check it passes locally on the six-rule file (FD CK-5).
- [x] **Step 8. `roster inspect-fields`** (US-7.4, FR-7.5; Aryan reviews).
  - `drift.py`: `RecordedKeys` is the read set taken from C5's `Raw*` model fields, plus the ignore list and prefixes from `field-mapping.md`.
  - The level walk and `DriftReport`.
  - Tests: E13 and E14 with respx and C5's SP27 envelopes, and a fake clock for 1 request per second; property "new keys never change the exit code; a removed read key always exits 1" over C5's raw-class strategy.
- [x] **Step 9. `roster snapshot`, local mode** (US-7.4; Aryan reviews).
  - The body takes its source from `Deps.roster_client` and its repository and lock from `Deps.snapshot_store` (as built: two factories rather than one `SnapshotDeps`), so tests inject fakes. Production builds `RosterClient`, `PostgresRosterRepository(db)` and `AdvisoryLock(db)` (FD RS-4).
  - `--deadline-minutes` is 2 to 15, default 10.
  - Tests: E15 (swapped, failed, already running, with the in-memory repository and `NullLock`), E16, and one Postgres run with a fake source.
- [x] **Step 10. Local-mode checkpoint.**
  - Run ruff, ruff format, strict mypy (U0 to U3, U7), `pytest` (`ci` profile, with Postgres) and pip-audit.
  - Run every local command by hand against a local Postgres 17, with placeholder credentials in the shell only.
  - Record the results in the plan (Question 1 decides whether a PR opens here).

#### Step 10 checkpoint results (2026-12-14, Python 3.12, uv 0.11, Docker Postgres 17)

| Check | Result |
|---|---|
| `uv lock --check`, `uv sync --locked --all-packages` | OK. The lock adds only `coursefit-admin` and `mypy-boto3-lambda` |
| `ruff check .`, `ruff format --check .` | Passed (149 files) |
| Strict mypy, U0, U1, U2, U3, U7 (as CI runs it, fresh cache) | No issues in 146 files. A stale local `.mypy_cache` showed 2 false U0 errors; a fresh cache shows none. |
| Whole-workspace `pytest` (`HYPOTHESIS_PROFILE=ci`, `CI=1`, Postgres) | **739 passed**, 0 failed. U7 has 57 tests. |
| `pip-audit --skip-editable` | No known vulnerabilities |
| `coursefit-admin catalog check rules/2026-27.yaml` | `ok`, exit 0 |

**Manual runs** against a throwaway local Postgres 17, bootstrapped and migrated with U1's functions. The passwords were random, kept in a 0600 scratch file, never printed, and deleted afterwards along with the container.

| Command | Result | Target |
|---|---|---|
| `keys issue --label manual-check` | Exit 0. stdout is exactly one well-formed key, which is absent from stderr. stderr has the ID, label, time and warning. 0.53 s. | P3 ≤ 5 s ✓ |
| `keys list` / `keys revoke` ×2 / list again | The header and a row; revoke idempotent; `revoked_at` filled in | ✓ |
| `keys revoke` with an unknown client; wrong password | Exit 1 `not_found`; exit 3 `db_unavailable` (only U1's redacted `db_auth_retry` warning) | ✓ |
| `catalog scrape` on both saved pages, into a copy of the real file | `unchanged: 29` and `unchanged: 6`; the copy is **byte-identical** to `rules/2026-27.yaml` (US-7.2). 0.5 to 0.6 s. | P2 ≤ 5 s ✓ |
| `catalog check rules/2026-27.yaml` | The FD example exactly; exit 0; 0.36 s including uv | P1 ≤ 1 s ✓ |
| `catalog scrape --html https://...` | Exit 2 `html_must_be_a_saved_file` | ✓ |
| `roster inspect-fields --term SP27` (**live** API) | 217 classes (INFO 72, CS 98, STSCI 47), all mapped; no missing or new keys; 3 requests; 2.65 s | P4 ≈ 1 s per subject ✓ |
| `roster snapshot --term SP27` (**live** API, into the local database) | `swapped`: 173 subjects, 4,621 classes fetched, 14 skipped (`invalid_model`, 0.3%), **174 requests in 174.2 s**, 4,607 courses | FR-7.4 ✓; bounded by the 10-minute deadline ✓ |

**Raised with teammates:**
- **Aryan (C5).**
  - `field-mapping.md` doesn't name the section keys `exploreCriteriaIds` and `instrModeDescrshort`, which real SP27 data carries. U7 ignores both; the doc is his to update.
  - 14 of 4,621 live classes are skipped as `invalid_model`. That is within C5's 5% tolerance, but `inspect-fields` reports drift for any subject that contains one.
- **Uday (U6).** `Access` gained `list_clients` (Q2 A). Any other `Access` implementation must add it.

### Part B: admin Lambda and AWS mode

- [x] **Step 11. Admin event and handler** (NFR A1, S1, S3, S4).
  - `events.py`: `AdminEvent` and `AdminResponse` (Pydantic, `extra="forbid"`).
  - `lambda_handler.handler`:
    - `configure_logging()` once at cold start; `Platform.create(PlatformSettings.from_env())` once per instance (`coursefit_app`);
    - `begin_invocation()`, then the same `keys` bodies from Step 4;
    - safe errors; the event and response are never logged.
  - Tests: E21; the handler with `FakeAccess`; a log capture proving no key in any log line; PBT-02 round trip of the event and response models.
- [x] **Step 12. `AdminTransport`** (NFR S2, R1, M3).
  - The protocol `invoke(event) -> AdminResponse`.
  - `InProcessTransport` calls the handler directly.
  - `Boto3Transport` uses a `lambda` client from the operator's credential chain. A separate client with `total_max_attempts=1` (no retry; see NFR S2, corrected in this step) is used for `keys.issue`. It maps AWS errors (no or expired credentials, `AccessDenied`, `ResourceNotFound`, throttling, `FunctionError`, timeout) to `aws_unavailable`, `aws_access_denied` or `admin_unavailable` (exit 3).
  - Tests: botocore `Stubber` (no new dependency) for each error path. The retry configuration for `keys.issue` is asserted.
- [x] **Step 13. AWS mode in the CLI** (NFR A6, A8, R2).
  - `config.AwsMode` from `COURSEFIT_ADMIN_FUNCTION` and `COURSEFIT_REFRESH_FUNCTION`; `mode_conflict` and `not_configured` (FD CF-2).
  - `keys` commands go through the transport and print exactly as in local mode.
  - An uncertain `keys issue` prints the R2 hint.
  - `roster snapshot` uses an `Event` invoke of the refresh function, prints `started`, the request ID and the log group, and refuses `--deadline-minutes`.
  - Tests: E6 revised, E18, E19, E20, E22.
- [x] **Step 14. README.**
  - `apps/admin-cli/README.md`: both modes, every command, the exit codes, and the environment variable names with placeholder values.
  - The IAM policy operators need (invoke-only, NFR S5), stated as a requirement for Aditya, not as IaC.
  - No real ARNs, account IDs or secrets.
- [x] **Step 15. Full verification.**
  - `uv lock --check`, `uv sync --locked --all-packages`, ruff, ruff format, strict mypy, the whole-workspace `pytest` (`ci` profile, Postgres), pip-audit, and the `catalog check` CI command.
  - Measure P1, P2 and P4 locally, and P3 locally. P3 in AWS mode and P5 in AWS mode wait for Aditya's deploy and are recorded as pending.
- [x] **Step 16. Code summary and checks.**
  - Write `aidlc-docs/construction/u7-admin-cli/code/code-summary.md`: files, verification, decisions, notes for U6 (the handler entry point and environment for Uday and Aditya), and open items.
  - Rule 1 check, with any US-7.1 to US-7.4 criteria proposed for ticking.
  - Update `aidlc-state.md`.

#### Step 15 results (2026-12-14, branch `u7-admin-cli-aws`, Python 3.12, uv 0.11.32, Docker Postgres 17)

| Check | Result |
|---|---|
| `uv lock --check` (uv 0.11.32), `uv sync --locked --all-packages` | OK. Part B adds no dependency. |
| `ruff check .`, `ruff format --check .` | Passed (173 files) |
| Strict mypy, U0, U1, U2, U3, U4, U7 (as CI runs it, fresh cache) | No issues in 170 files |
| Whole-workspace `pytest` (`HYPOTHESIS_PROFILE=ci`, `COURSEFIT_PERF_FACTOR=2`, `CI=1`, Postgres) | **830 passed**, 0 failed. U7 has 126 tests: 57 from Part A, plus handler 17, properties 2, transport 31 and AWS mode 19. |
| `pip-audit --skip-editable` | No known vulnerabilities |
| `coursefit-admin catalog check rules/2026-27.yaml` | `ok`, exit 0 |

**Measurements.** P3 was run against a throwaway Postgres 17, bootstrapped and migrated with U1's functions. Its passwords were random, held only in shell variables, never printed, and gone with the container.

| Target | Measured | |
|---|---|---|
| P1 `catalog check` ≤ 1 s | 0.44 s | ✓ |
| P2 `catalog scrape` of one saved page ≤ 5 s | 0.50 s (IS BA), 0.46 s (Business minor). The rescrape is byte-identical to `rules/2026-27.yaml`. | ✓ |
| P3 `keys *` ≤ 5 s local | issue 0.36 s, list 0.32 s, revoke 0.33 s (`revoked_at` set) | ✓ |
| P4 `roster inspect-fields` ≈ 1 s per subject | 2.60 s for 3 subjects (live public Class Roster API), exit 0 | ✓ |
| P3 AWS ≤ 15 s; P5 AWS ≤ 5 s after the async invoke | **Pending**: needs Aditya's `coursefit-admin` function and Uday's refresh handler (NFR §7) | — |

**AWS-mode smoke checks** (no AWS account used):
- No region gives `not_configured: set AWS_DEFAULT_REGION, ...`.
- No credentials give `aws_unavailable: NoCredentials`.
- `--label=-x` parses.

## Story traceability

| Story | Steps |
|---|---|
| US-7.1 Issue and revoke API keys (and list, FD Q5) | 3, 4, 11, 12, 13 |
| US-7.2 Scrape catalog rules | 6 |
| US-7.3 Verify rules before students see them | 5, 6, 7 |
| US-7.4 Load and refresh SP27 roster data | 8, 9, 13 |

## Extension compliance to check at Step 16
- **Security Baseline**: SECURITY-03, 05, 06, 07, 10, 12, 14 and 15, as mapped in `nfr-requirements.md`.
- **PBT**: PBT-02 (Step 11), PBT-03 and 07 (Steps 4, 6 and 8), PBT-08 and 09 (shared profiles).

---

# Questions

Answer each with a letter **and a reason**.

## Question 1
When should the work go up for review? Two days remain, and teammates need keys for local testing before AWS is ready.

A) **Two PRs.** PR 1 opens after Step 10, with local mode, the U1 and C4 additions, and the CI step. Once it merges, the team can issue keys against the local fallback database and CI guards the rule file. PR 2 carries Steps 11 to 16 (the admin Lambda and AWS mode). (Recommended: the local-mode value lands early, and the AWS part can wait on Aditya's open items without blocking it.)

B) One PR after Step 16

C) Other (please describe after [Answer]: tag below)

[Answer]: A: two PRs, the first after Step 10, because local mode is the demo fallback and should reach master early while AWS work can't block it.

## Question 2
How should the U1 and C4 additions (Steps 3 and 5) be committed? Both are your own code, but other units import from them.

A) In this branch, **each in its own commit** with its own tests, named in the PR description so reviewers can check them separately. Uday is asked to look at the `Access` protocol change (`list_clients`), since any `Access` fake in U6 must add it. (Recommended: the additions are small and only make sense with U7.)

B) A separate PR for the U1 and C4 additions, merged before U7's

C) Other (please describe after [Answer]: tag below)

[Answer]: A: separate commits in this branch, with Uday asked to look at the Access change, because it's a small addition to code I own that U6 builds on.

## Question 3
Where should the disposable Postgres fixture for U7's database tests come from? Fixtures in U1's `conftest.py` aren't visible to `apps/admin-cli/tests`.

A) **U7's own `u7_db.py`**, a short module like C5's `c5_db.py`: a postgres:17 container, migrations applied, and an app-role `Database`, marked `db`. (Recommended: matches the precedent C5 set, and touches no one else's tests.)

B) Move U1's fixtures into a shared `coursefit_platform.testing.postgres` module that U1, C5 and U7 all use

C) Other (please describe after [Answer]: tag below)

[Answer]: A: U7's own Postgres fixture module like C5's c5_db.py, so no shared fixture others rely on can break.
