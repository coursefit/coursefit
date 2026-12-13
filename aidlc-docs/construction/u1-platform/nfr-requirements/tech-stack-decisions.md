# U1 Platform: Tech Stack Decisions

U1 builds on U0's stack (`../../u0-contracts/nfr-requirements/tech-stack-decisions.md`): Python 3.12, Pydantic v2, the uv workspace, pytest, Hypothesis with the `dev` and `ci` profiles, Ruff, strict mypy, pip-audit, and GitHub Actions CI. Below are only the choices U1 adds. Exact versions come from `uv.lock`.

| Area | Choice | Version range | Why | Decision |
|---|---|---|---|---|
| Database | PostgreSQL 17 (RDS, and the test container) | 17.x | The newest major version on RDS, with the longest support window. The test database matches production. No extensions needed: UUIDs are generated in the app. | Q11 |
| Postgres driver | psycopg 3, `psycopg[binary]` | `>=3.2,<4` | Server-side parameter binding (U1-NFR-S6), async for the Lambda handlers, and a synchronous API for the admin CLI (U7) | Q9 |
| Connection holder | U1's own `Database` holder: one `AsyncConnection` per Lambda instance, no pool | none | Changed in NFR Design (Q1): a pool of size 1 runs background timers, which are exactly what breaks when Lambda freezes an instance, and gives nothing back at one request per instance. | NFR Design Q1 |
| AWS SDK | boto3, pinned and bundled | `>=1.35,<2` | Reads the database secret. Pinned rather than taken from the Lambda runtime, so pip-audit scans the exact version and local and AWS behavior match (SECURITY-10). | NFR Design Q7 |
| Migrations | Numbered `.sql` files in `coursefit_platform/db/migrations/`, plus a small runner in `coursefit_platform.db` with a `schema_migrations` table | none | No new dependency. Plain SQL is easy to review. | Q10 |
| Logging | Standard library `logging`, with U1's own JSON formatter and allow-list filter | none | Full control over redaction (BR-LOG-1 to BR-LOG-4), and no dependency whose default fields would need auditing | Q12 |
| Metrics | CloudWatch Embedded Metric Format (EMF): one JSON line per metric, written to standard output by `emit_metric` | none | CloudWatch turns EMF log lines into metrics, so there are no CloudWatch API calls, no IAM permission for metrics, and no VPC endpoint. Metric lines are built from the fixed metric set (BR-MET-1), not by the general logger, so the allow-list filter doesn't remove EMF's `_aws` block. | Q12 |
| Hashing and randomness | Standard library `hashlib` (SHA-256) and `secrets` | none | BR-KEY-1, BR-KEY-2, BR-AF-2 | FD Q1 |
| Test database | testcontainers-python with the `postgres:17` image | dev group, `>=4` | A real, disposable Postgres of the production version, both locally and in GitHub Actions | Q13 |
| Async tests | pytest-asyncio | dev group | Most U1 interfaces are async | Q9 |

## Dependency layout
- **`coursefit-platform` runtime dependencies**: `coursefit-contracts` (workspace), `psycopg[binary]`, `boto3`.
- **Root dev group additions**: `testcontainers[postgres]`, `pytest-asyncio`.
- The Lambda bundle must contain the `psycopg[binary]` wheel built for the Lambda's CPU architecture (x86_64 or arm64) on Linux. That's noted for the bundle build in [database-handoff.md](database-handoff.md).

## Rejected alternatives
- **RDS Proxy** (Q2 B): costs about $20 a month or more even when idle, and it's another piece to set up before the Dec 14 go/no-go. It remains the upgrade path (U1-NFR-L3).
- **A looser or no latency budget** (Q3 B, C): U1 would have no target to test, and slow database work would only show up as an unexplained part of the 60 seconds.
- **Postgres default timeouts** (Q4 B): a stuck lock would hold a request until the Lambda times out.
- **One 2-second statement timeout for every session** (the first version of U1-NFR-T2, changed on review 2026-12-12): the roster refresh's bulk write and other jobs can legitimately take longer. The request path keeps 2 s, and jobs set explicit, longer limits.
- **`sslmode=require`** (Q5 B): encrypts the connection but doesn't check who answered, so it doesn't stop impersonation.
- **A customer-managed KMS key** (Q6 B): the team needs no key-policy control beyond what the AWS-managed key gives.
- **IAM database authentication** (Q7 B): stronger, but adds token handling the team has no time to test. **A single all-powerful role** (Q7 C): the app could alter or drop the schema if compromised.
- **Migrating at cold start** (Q8 B): the app would need schema rights, and concurrent cold starts could race.
- **asyncpg** (Q9 B): async only, so the CLI would need a wrapper. **SQLAlchemy** (Q9 C): an ORM the design doesn't need.
- **Alembic** (Q10 B): pulls in SQLAlchemy, which nothing else uses. **yoyo-migrations** (Q10 C): an extra dependency for what a small runner does.
- **PostgreSQL 16** (Q11 B): no advantage over 17, with a shorter support window.
- **AWS Lambda Powertools** (Q12 B): a larger dependency whose default log fields would have to be checked against the allow-list. **structlog and `PutMetricData`** (Q12 C): needs IAM and a VPC endpoint or NAT for metrics.
- **A hand-started `docker compose` database** (Q13 B): easy to forget locally, and a second setup to keep in sync with CI.
- **The same Hypothesis counts for database tests** (Q14 B): slow test runs for little extra coverage.
- **1-day backups** (Q15 B): less room to recover from a mistake. NFR-3.1 asks for the standard setting.
- **`psycopg_pool` with a pool of size 1** (the first version of this table, replaced in NFR Design Q1): its background timers don't run while Lambda freezes the instance and fire on thaw, and a single connection per instance gains nothing from a pool.
- **Using the Lambda runtime's built-in boto3** (NFR Design Q7 B): its version isn't pinned or scanned, and can differ from local runs.
