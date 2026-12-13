# U1 Platform: Code Generation Plan

**This plan is the single source of truth for U1 Code Generation.** Part 2 runs these steps in order and checks each one off as it's done.

**Unit**: U1 Platform (`packages/coursefit-platform`) · **Owner**: Saksham Diwan · **Branch**: `u1_platform`
**Workspace root**: `/Users/saksham_diwan/Desktop/coursefit` (greenfield uv workspace; U0 already merged)
**Code location**: `packages/coursefit-platform/` (application code and tests). Documentation only in `aidlc-docs/construction/u1-platform/code/`.

## Design inputs (all approved 2026-12-12)
- Functional Design: `aidlc-docs/construction/u1-platform/functional-design/` (BR-…, properties P1–P8)
- NFR Requirements: `aidlc-docs/construction/u1-platform/nfr-requirements/` (U1-NFR-…, `database-handoff.md`)
- NFR Design: `aidlc-docs/construction/u1-platform/nfr-design/` (patterns, logical components, property P9)
- Interfaces: `aidlc-docs/inception/application-design/component-methods.md`: C2, C3, C11, and "Platform and shared database (U1)" (pending confirmation T-2, T-4)

## Unit context
- **Depends on**: U0 `coursefit-contracts` only (IDs, `Plan`, `Goal`, `PlanListItem`, `ToolError`, `ErrorCode`, `TOOL_INPUTS`, the Hypothesis strategies in `coursefit_contracts.testing`).
- **Used by**: U2 (`platform.db`, job transactions), U5 (`platform.plans`), U6 (`Platform`, access chain, `error_boundary`, `register_error`, `run_migrations`), U7 (`issue_key`, `revoke_key`).
- **Database tables owned**: `clients`, `plans`, `rate_limit_counters`, `auth_failure_counters`, `schema_migrations`.
- **Not in U1**: the MCP tools, the Lambda handlers including `migrate_handler` (U6, Uday); infrastructure (U6, Aditya); the `keys` CLI commands (U7).

## Story traceability
| Story | What U1 delivers | Where the rest is done | U1 part |
|---|---|---|---|
| US-6.1 Connect with my API key | Key format and hashing, `authenticate`, revocation, failed-login throttle, `auth_failure` metric | U6: alarm, host verification | Done (2026-12-12) |
| US-6.2 Resume a saved plan | `list` and `get` with full restore (P1 round trip) | U5, U6 tools | Done (2026-12-12) |
| US-6.3 My plans are private | `require_plan_owner`, client-scoped queries, `authz_denied` (P5) | U6: a test per tool | Done (2026-12-12) |
| US-6.4 Delete my plan | `delete` (hard delete) | U6 tool | Done (2026-12-12) |
| US-6.5 Forgotten plans expire | `delete_idle`, activity on every named-plan call | U6: scheduled job | Done (2026-12-12) |
| US-7.1 Issue and revoke keys | `issue_key`, `revoke_key`, nothing logged | U7: CLI | Done (2026-12-12) |
| Contributing: US-1.1, US-2.3, US-5.2 | `create` with the 20-plan cap; atomic `save`; version checks | U5 | Done (2026-12-12) |

---

# Questions

Answer each question with a **letter plus a reason**.

## Question 1
Should Ruff's print rule (`T20`: `T201` flags `print`, `T203` flags `pprint`) be enabled? In Lambda, anything printed goes straight to CloudWatch, bypassing U1's allow-list filter (BR-LOG-1), so one stray `print(plan)` could log busy blocks or student text. The rule is in the **root** `pyproject.toml`, so it applies to every unit.

A) Enable `T20` workspace-wide in the root config. U1's only intended write to standard output is the EMF metric writer, which uses `sys.stdout.write` (which `T20` doesn't flag), and a test asserts it writes only metric lines. U7's one-time key output goes through a single helper with a narrow per-file ignore, reviewed in U7. Teammates are told in the pull request description, since it changes shared config. (Recommended)

B) Enable `T20` for U1's package only, through a package-level Ruff config that extends the root one

C) Don't enable it, and rely on code review

D) Other (please describe after [Answer]: tag below)

[Answer]: A: A stray print(plan) in Lambda would write busy blocks straight to CloudWatch, past the allow-list. I checked origin/master and U0 and U3 have no print or pprint calls, so enabling the rule won't break anything. The PR description should tell teammates because it changes the shared root config.

## Question 2
How should the RDS certificate bundle (U1-NFR-S1, S2) get into the package?

A) Download AWS's published global bundle once, read it, commit it as package data (`coursefit_platform/db/certs/rds-global-bundle.pem`), and record its SHA-256 in code. A test checks the file against the recorded hash. Any change shows up as a reviewed diff. (Recommended)

B) Download it during the Lambda bundle build, checking a hash recorded in the repository

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Committing the certificate bundle with a hash checked by a test means any change shows up in review, and the Lambda build needs no download.

## Question 3
Where should `InMemoryPlanRepository` and `FakeAccess` live? Uday's U5 and U6 tests import them.

A) In the runtime package, as `coursefit_platform.testing`, mirroring U0's `coursefit_contracts.testing`. They need no extra dependencies, so they cost nothing in production, and other units import them without an extra install. (Recommended)

B) Behind a `testing` extra, like U0's Hypothesis strategies

C) Other (please describe after [Answer]: tag below)

[Answer]: A: It mirrors coursefit_contracts.testing, the doubles have no extra dependencies, and Uday can import them without an extra install.

---

# Plan Steps

## Step 0: Gate
- [x] 0.1 Confirm T-1 to T-4 (`u1-platform-nfr-design-plan.md`) are recorded in `audit.md`. **Stop here if any is open.** Done: all four recorded in `audit.md` on 2026-12-12 (Aryan: T-1, T-2; Uday: T-3, T-4).
- [x] 0.2 If a confirmation changed an interface: update the U1 design documents and `component-methods.md` first, and log it (Team Standing Rule 2). Remove the "pending confirmation (T-2, T-4)" markers. Done: no confirmation changed an interface; markers removed.
- [x] 0.3 Questions 1–3 above answered with reasons.

## Step 1: Package and workspace setup
- [x] 1.1 `packages/coursefit-platform/pyproject.toml`: runtime dependencies `coursefit-contracts` (workspace), `psycopg[binary]>=3.2,<4`, `boto3>=1.35,<2`; package data for `db/migrations/*.sql` and `db/certs/*.pem`; `uv_build` backend as in U0.
- [x] 1.2 `README.md`, `src/coursefit_platform/__init__.py`, `py.typed`.
- [x] 1.3 Root `pyproject.toml`: add `coursefit-platform` to `[tool.uv.sources]`; dev group: `testcontainers[postgres]`, `pytest-asyncio`, `boto3-stubs[secretsmanager]` (for strict mypy); extend `mypy_path`; Ruff `T20` per Question 1.
- [x] 1.4 `uv lock`, and commit the updated `uv.lock` (SECURITY-10). Run with uv 0.11.32 (the CI pin) through `uvx`, so CI can read the lock.
- [x] 1.5 `.github/workflows/ci.yml`: run strict mypy on `packages/coursefit-platform` too. The Ubuntu runner already has Docker for testcontainers.

## Step 2: Errors and settings
- [x] 2.1 `coursefit_platform/errors.py`: `Unauthenticated`, `RateLimited`, `NotFound`, `PlanLimitReached`, `VersionConflict`, `StoredPlanInvalid` (domain-entities.md, section 4).
- [x] 2.2 `coursefit_platform/settings.py`: `PlatformSettings` from the environment (`COURSEFIT_DB_SECRET_ARN`, `COURSEFIT_MIGRATOR_SECRET_ARN`, region). Missing variables name the variable, never a value.
- [x] 2.3 `coursefit_platform/tools.py`: `ToolName` (a `Literal` of the 12 tool names) and `MODEL_BACKED_TOOLS`. A test asserts `ToolName` matches U0's `TOOL_INPUTS` keys.

## Step 3: Observability (C11)
- [x] 3.1 `observability/logs.py` (named `logs.py`, not `logging.py`, so it doesn't shadow the standard library module): JSON formatter, allow-list filter with type checks (BR-LOG-1, BR-LOG-2), exception type and frames only (BR-LOG-4), `configure_logging()` replacing root handlers and setting third-party loggers to `WARNING` (NFR Design Q8), `get_logger`, `request_context`.
- [x] 3.2 `observability/metrics.py`: `emit_metric` writing EMF lines with `sys.stdout.write`; fixed metric names and dimensions; unknown ones dropped with `metric_rejected` (BR-MET-1).
- [x] 3.3 `observability/errors.py`: error registry, `register_error`, `error_boundary`, validation messages with field paths and no input values (BR-ERR-1 to BR-ERR-6).
- [x] 3.4 Tests: P3 (log filter, Hypothesis), P4 (`error_boundary`, Hypothesis), the third-party password test, the EMF-only standard output test, the request context.

## Step 4: Database plumbing
- [x] 4.1 `db/secrets.py`: `SecretsProvider` (read once, forced re-read, masked password).
- [x] 4.2 `db/certs/rds-global-bundle.pem` and its recorded SHA-256, per Question 2.
- [x] 4.3 `db/database.py`: `Database` (lazy connect on the running loop, loop check, `SELECT 1` with a 1 s limit, reconnect once, `verify-full`, autocommit, request-path startup options, keepalives, re-read the secret on `28P01`), `transaction()`, `execute`, `fetch_one`, `fetch_all`.
- [x] 4.4 `db/timeouts.py`: `JobTimeouts` and its validation against the deadline; `set_config(..., true)` inside job transactions.
- [x] 4.5 `db/migrations/0001_clients.sql`, `0002_plans.sql`, `0003_counters.sql` (tables and indexes from domain-entities.md, section 5), `0004_app_grants.sql`.
- [x] 4.6 `db/bootstrap.sql` and `db/bootstrap.py`: creates the two roles and sets the `coursefit_app` role defaults (U1-NFR-T4); run once with the master user. It's written so it serves either option for handoff open item B.
- [x] 4.7 `db/migrate.py` (not `db/migrations.py`, which would clash with the `db/migrations/` folder): `run_migrations(db)` and a local `python -m coursefit_platform.db migrate` command.
- [x] 4.8 Tests: P9 (`JobTimeouts`, Hypothesis), the certificate hash, the dead-connection reconnect, the loop change, `SET LOCAL` not leaking, the 2 s request-path timeout, the password re-read, migrations idempotent and applied from empty.

## Step 5: Access (C2)
- [x] 5.1 `access/keys.py`: key generation, format check, SHA-256 (BR-KEY-1 to BR-KEY-3); `IssuedKey` with a masked key.
- [x] 5.2 `access/throttle.py`: failed-login counter, address normalization (IPv6 /64), single insert-or-increment, deletion of ended windows (BR-AF-1 to BR-AF-5).
- [x] 5.3 `access/rate_limit.py`: insert-first, ordered lock, all-or-nothing increment (BR-RL-1 to BR-RL-6), and a pure window function for P2.
- [x] 5.4 `access/service.py`: `Access` with `authenticate`, `check_rate_limit`, `require_plan_owner` (records activity), `issue_key`, `revoke_key`.
- [x] 5.5 Tests: P2 (pure), P2c (concurrent, Postgres), P7, P8; revoked key fails at once; the 21st failure blocks even a valid key; ended windows are deleted; malformed tokens skip the lookup; `authz_denied` logged; 100 concurrent calls accept exactly 60.

## Step 6: Plan Store (C3)
- [x] 6.1 `plans/rows.py`: the pure mapping between `Plan` and a row (columns plus `state` JSON), validated on read (BR-PL-8).
- [x] 6.2 `plans/postgres.py`: `PostgresPlanRepository` (BR-PL-1 to BR-PL-11, BR-ACT-1 to BR-ACT-5).
- [x] 6.3 Tests: P1 (pure, then Postgres), P5 and P6 against Postgres; the 20-plan cap with two concurrent creates at 19; the `delete_idle` boundary and the 1-day minimum; invalid stored JSON fails closed.

## Step 7: Test doubles and the Platform object
- [x] 7.1 `testing.py` (per Question 3): `InMemoryPlanRepository`, `FakeAccess`.
- [x] 7.2 `platform.py`: `Platform.create`, `begin_invocation`, `for_tests`.
- [x] 7.3 Tests: P5 and P6 run against `InMemoryPlanRepository` as well (U1-NFR-Q5); `Platform.for_tests` needs no database.

## Step 8: Shared test fixtures
- [x] 8.1 `packages/coursefit-platform/tests/conftest.py`: one `postgres:17` testcontainer per session; bootstrap as superuser; migrate as `coursefit_migrator`; tests connect as `coursefit_app` (U1-NFR-Q2); tables cleared between tests.
- [x] 8.2 Hypothesis settings for database-backed properties: 25 examples in `dev`, 50 in `ci`, 10 for P2c (U1-NFR-Q3), seeds printed as in U0.

## Step 9: The "done when" checks (unit-of-work.md)
- [x] 9.1 Ownership isolation test (P5 plus `authz_denied`).
- [x] 9.2 Keys stored only as hashes: a test reads the `clients` table after `issue_key` and finds no plaintext key.
- [x] 9.3 Redaction test: drive a `set_busy_blocks`-shaped and a `say`-shaped request through `error_boundary` with logging captured, and assert the key, the busy-block times, and the message text appear in no log or metric line.
- [x] 9.4 Migrations apply to a disposable Postgres (from Step 4.8).

## Step 10: Verify locally
- [x] 10.1 `uv run ruff check .` and `uv run ruff format --check .`
- [x] 10.2 `uv run mypy packages/coursefit-contracts packages/coursefit-platform`
- [x] 10.3 `uv run pytest packages/coursefit-platform` (needs Docker), then the full suite. Done: 275 passed with the `ci` profile (U1: 108).
- [x] 10.4 `uv run pip-audit --skip-editable`. Done: no known vulnerabilities.

## Step 11: Documentation and handoff
- [x] 11.1 `aidlc-docs/construction/u1-platform/code/code-summary.md`: files, public interfaces, how to run tests, how each property and done-when check maps to tests.
- [x] 11.2 Any design decision made while coding goes into the design documents and, if interfaces change, `component-methods.md` before continuing, and is logged in `audit.md` (Team Standing Rule 2). Check `requirements.md` and `stories.md` for impact (Rule 1).
- [x] 11.3 Update `database-handoff.md` if anything Aditya needs changed (for example, the bootstrap command for open item B).
- [x] 11.4 Mark the U1 stories' U1 parts complete in this plan's traceability table.

## Deployment artifacts
U1 ships no Lambda of its own. Its deployment artifacts are the migration files, `bootstrap.sql`, the certificate bundle, and `run_migrations`, which U6's `migrate_handler` calls (Steps 4.5–4.7).
