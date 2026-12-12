# coursefit-platform (U1)

Access and identity (C2), the plan store (C3), observability (C11), and the shared PostgreSQL plumbing for CourseFit. The design is in `aidlc-docs/construction/u1-platform/` (functional design, NFR requirements, NFR design, and the database handoff).

## Using it

Build one `Platform` per Lambda instance, and call `begin_invocation()` first in every invocation, on the instance's one event loop:

```python
from coursefit_platform import Platform, PlatformSettings
from coursefit_platform.observability import configure_logging, error_boundary, request_context

configure_logging()                                   # once per instance
platform = Platform.create(PlatformSettings.from_env())

async def handle(request_id: str, tool: str, token: str | None, source_ip: str | None) -> ...:
    with request_context(request_id, tool):
        await platform.begin_invocation()             # checks or reopens the connection
        client_id = await platform.access.authenticate(token, source_ip)
        await platform.access.check_rate_limit(client_id, tool)
        ...
```

A job runs its long transaction with explicit limits, below the Lambda's remaining time:

```python
from datetime import timedelta
from coursefit_platform.db import JobTimeouts

async with platform.db.transaction(
    timeouts=JobTimeouts(statement=timedelta(seconds=120), lock=timedelta(seconds=10),
                         idle_in_transaction=timedelta(seconds=30)),
    deadline=timedelta(milliseconds=context.get_remaining_time_in_millis()),
):
    ...
```

Tests in other units use the doubles, with no database:

```python
from coursefit_platform import Platform
from coursefit_platform.testing import FakeAccess, InMemoryPlanRepository

platform = Platform.for_tests(plans=InMemoryPlanRepository(), access=FakeAccess({"cfk_...": client_id}))
```

## Database

- Migrations: `src/coursefit_platform/db/migrations/NNNN_*.sql`, applied by `run_migrations(db)` with the `coursefit_migrator` role, or locally with `python -m coursefit_platform.db migrate`.
- One-time role setup with the RDS master user: `python -m coursefit_platform.db bootstrap` (see `db/bootstrap.sql`).
- TLS: `verify-full` with the AWS RDS global bundle in `db/certs/`, whose SHA-256 is checked by a test.

## Tests

```bash
uv run pytest packages/coursefit-platform               # database tests need Docker (postgres:17)
uv run pytest packages/coursefit-platform -m "not db"   # pure tests only
```

Database-backed Hypothesis properties run 25 examples (`dev`) or 50 (`ci`); the concurrent rate-limit property runs 10.
