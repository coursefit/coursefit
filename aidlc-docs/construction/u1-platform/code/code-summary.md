# U1 Platform: Code Summary

Generated 2026-12-12 from `aidlc-docs/construction/plans/u1-platform-code-generation-plan.md`. Branch `u1_platform` (not yet committed).

## Files created or changed

| Path | Purpose |
|---|---|
| `pyproject.toml` (root) | Adds `coursefit-platform` to the workspace and dev group; dev tools `testcontainers[postgres]`, `pytest-asyncio`, `boto3-stubs[secretsmanager]`; Ruff `T20` (no `print`, Question 1); mypy path; pytest asyncio session loop and the `db` marker |
| `uv.lock` | Regenerated with uv 0.11.32 (the CI pin): adds psycopg 3.3, boto3 1.44, testcontainers 4.15, pytest-asyncio 1.5 |
| `.github/workflows/ci.yml` | Strict mypy now also checks `packages/coursefit-platform`; the runner's Docker runs the database tests |
| `packages/coursefit-platform/pyproject.toml`, `README.md` | Package: `coursefit-contracts`, `psycopg[binary]`, `boto3` |
| `src/coursefit_platform/__init__.py`, `errors.py`, `tools.py`, `settings.py` | Exceptions, `ToolName` and `MODEL_BACKED_TOOLS`, `PlatformSettings` |
| `src/coursefit_platform/observability/logs.py` | Allow-list filter, JSON formatter, `configure_logging`, `get_logger`, `request_context` (C11) |
| `src/coursefit_platform/observability/metrics.py` | `emit_metric`: fixed EMF metrics on standard output |
| `src/coursefit_platform/observability/errors.py` | Error registry, `register_error`, `to_tool_error`, `error_boundary` |
| `src/coursefit_platform/db/secrets.py` | `SecretsProvider` (boto3, cached, forced re-read), `StaticCredentials`, masked `SecretStr` |
| `src/coursefit_platform/db/timeouts.py` | `JobTimeouts`, request and cleanup limits |
| `src/coursefit_platform/db/database.py` | `Database`: one connection, loop check, `SELECT 1` check, reconnect once, `verify-full`, transactions |
| `src/coursefit_platform/db/certs/rds-global-bundle.pem` | AWS RDS CA bundle, SHA-256 checked by a test (Question 2) |
| `src/coursefit_platform/db/migrations/0001`–`0004_*.sql` | `clients`, `plans`, the two counter tables, and the app role's grants |
| `src/coursefit_platform/db/bootstrap.sql`, `bootstrap.py` | One-time role and schema setup (handoff open item B) |
| `src/coursefit_platform/db/migrate.py`, `__main__.py` | `run_migrations` and `python -m coursefit_platform.db migrate\|bootstrap` |
| `src/coursefit_platform/access/` | `keys.py`, `throttle.py`, `rate_limit.py`, `service.py` (`Access`, `PostgresAccess`) (C2) |
| `src/coursefit_platform/plans/` | `rows.py` (plan to row mapping), `postgres.py` (`PlanRepository`, `PostgresPlanRepository`) (C3) |
| `src/coursefit_platform/testing.py` | `InMemoryPlanRepository`, `FakeAccess` (Question 3) |
| `src/coursefit_platform/platform.py` | `Platform.create`, `for_database`, `for_tests`, `begin_invocation` |
| `tests/conftest.py`, `tests/u1_support.py` | One `postgres:17` container per session, set up as in production; Hypothesis database settings; log capture |
| `tests/test_platform_*.py` (5 files) | Pure, observability, database, access, and plan-store tests |

Size: about 2,260 lines of source and SQL, and 1,510 lines of tests. There are 108 U1 tests (34 need Docker).

## Public interface (for U2, U5, U6, U7)

```python
from coursefit_platform import Platform, PlatformSettings
platform = Platform.create(PlatformSettings.from_env())     # at instance start; doesn't connect
await platform.begin_invocation()                           # first in every invocation, on the one event loop
client_id = await platform.access.authenticate(token, source_ip)
await platform.access.check_rate_limit(client_id, tool)
await platform.access.require_plan_owner(client_id, plan_id)
plan = await platform.plans.get(client_id, plan_id)
async with platform.db.transaction(JobTimeouts(...), deadline=remaining):   # jobs (U2 roster refresh)
    ...
```

The full signatures are in `component-methods.md`, section "Platform and shared database (U1)", and in `nfr-design/logical-components.md`.

## Verification (run in this environment, Python 3.12, uv 0.11.32, Docker 29.7.2)

| Check | Result |
|---|---|
| `uv sync --locked --all-packages` | OK |
| `ruff check .` | Passed (with `T20`) |
| `ruff format --check .` | Passed (55 files) |
| `mypy packages/coursefit-contracts packages/coursefit-platform` (strict) | No issues in 54 files |
| `pytest` (`HYPOTHESIS_PROFILE=ci`, `CI=1`, whole repository) | 275 passed (U0 167, U1 108) |
| `pytest packages/coursefit-platform -m "not db"` | 74 passed with no Docker needed |
| `pip-audit --skip-editable` | No known vulnerabilities |
| Mutation check: `FOR UPDATE` removed from the rate limiter | P2c and the 100-call test both failed (11 accepted instead of 10; 98 instead of 60), so they really catch the race. Code restored. |

## Properties and "done when" checks

| Check | Test |
|---|---|
| P1 plan round trip | `test_platform_pure.py::test_p1_plan_row_round_trip`, `test_platform_plans.py::test_p1_any_plan_round_trips_through_postgres` |
| P2 rate limits (pure, then Postgres) | `test_p2_accepted_calls_never_exceed_limits`, `test_p2_postgres_matches_the_pure_rules` |
| P2c concurrent first requests | `test_p2c_concurrent_calls_accept_exactly_the_room_left`, `test_100_concurrent_calls_accept_exactly_60` |
| P3 log filter | `test_p3_log_filter_drops_everything_not_allow_listed`, `test_p3_valid_fields_pass` |
| P4 error boundary | `test_p4_error_boundary_never_leaks_exception_text` |
| P5 ownership (both repositories) | `test_p5_other_clients_cannot_see_or_change_a_plan[memory\|postgres]` |
| P6 versions (both repositories) | `test_p6_versions_count_saves_and_conflicts_write_nothing[memory\|postgres]` |
| P7 keys | `test_p7_issued_key_authenticates_until_revoked` |
| P8 address keys | `test_p8_same_ipv6_64_same_key`, `test_p8_different_ipv4_different_keys` |
| P9 job timeouts | `test_p9_job_timeouts` |
| 9.1 Ownership isolation | P5, plus `test_require_plan_owner_records_activity_and_denies_others` (`authz_denied` logged once, not for unknown plans) |
| 9.2 Keys stored only as hashes | `test_keys_stored_only_as_hashes` |
| 9.3 Redaction | `test_redaction_of_keys_busy_blocks_and_messages`, `test_third_party_messages_and_arguments_never_logged`, `test_metrics_are_emf_and_stdout_has_nothing_else` |
| 9.4 Migrations on a disposable Postgres | `test_migrations_applied_from_empty_and_idempotent`, `test_app_role_cannot_change_schema_or_read_migrations` |
| Connection lifecycle | Reconnect after `pg_terminate_backend`, new event loop, password re-read on `28P01`, `verify-full` refusing a non-TLS server, 2 s request timeout, `SET LOCAL` ending with the transaction |

## Decisions made during Code Generation (Team Standing Rule 2)

Each is reflected in the design documents named, and logged in `audit.md`.

| Decision | Updated |
|---|---|
| `observability/logs.py` (not `logging.py`) and `db/migrate.py` (not `db/migrations.py`), to avoid name clashes | `logical-components.md`, plan Steps 3.1 and 4.7 |
| `PlatformSettings(db_secret_arn, aws_region, migrator)`; the CA bundle is a packaged constant, not a setting | `logical-components.md` |
| `Platform.for_database(db)`; the `Database` constructor; `execute` returns the row count; `execute_script` for packaged SQL | `logical-components.md`, `component-methods.md` |
| Test doubles: `FakeAccess(tokens, *, plans, max_calls)`, `InMemoryPlanRepository(clock=...)` | `logical-components.md`, `component-methods.md` |
| Log fields `applied_count` and `sqlstate`; bucket value `auth_failures` for the failed-login block | `domain-entities.md` (LogEvent) |
| Logs go to standard error; standard output carries only EMF | `nfr-design-patterns.md` section 7 |
| Validation messages are at most 300 characters in all (U0 `LineText`) | `business-rules.md` BR-ERR-3 |
| Tables in schema `coursefit` with `search_path`; bootstrap command and `COURSEFIT_MASTER_SECRET_ARN` | `database-handoff.md` |
| `JobTimeouts.check_deadline` compares only statement and idle limits, as P9 states (the first draft also compared the lock limit; the code was changed to match the design) | `nfr-design-patterns.md` (wording clarified) |

## Notes for the team

- **Ruff `T20` is now on for the whole workspace** (Question 1). U0 and U3 have no `print` calls, so nothing breaks; use logging instead. This must be stated in the PR description.
- Database tests need Docker. Locally they're skipped without it; in CI (`CI` is set) they fail instead of skipping.
- Run project commands with uv 0.11.32 (`uvx --from uv==0.11.32 uv ...`) so `uv.lock` stays readable by CI.
