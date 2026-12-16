# U7 Admin CLI: Tech Stack Decisions

U7 builds on the stack of U0 and U1: Python 3.12, Pydantic v2, the uv workspace, pytest, Hypothesis (`dev` and `ci` profiles), Ruff, strict mypy, pip-audit, and GitHub Actions. Below are only the choices U7 adds. Exact versions come from `uv.lock`.

| Area | Choice | Version range | Why | Decision |
|---|---|---|---|---|
| Command-line parsing | `argparse` (standard library), with subparsers for `keys`, `catalog` and `roster` | none | Adds no dependency (SECURITY-10). It exits 2 on usage errors, which matches FD Q11. Seven commands don't need more. | Q5 A |
| Async runner | `asyncio.run` once per command | none | The U1, C4 and C5 interfaces are async. One event loop per run. | FD |
| AWS SDK (CLI side) | boto3 `lambda` client, using the operator's own credential chain (`AWS_PROFILE`, SSO) | `>=1.35,<2` (U1's pin) | Already a pinned workspace dependency. A separate client with `retries={"total_max_attempts": 1}` (no retry; corrected in Code Generation Step 12, because botocore's `max_attempts` counts retries) is used for `keys.issue` (U7-NFR-S2). | Q1 A, Q4 A |
| Admin handler | Plain Lambda handler function in `coursefit_admin.lambda_handler`, with Pydantic event and response models | none | Matches U6's handlers (C12). There is no web framework, because nothing is served over HTTP. | Q1 A |
| Type stubs | `boto3-stubs[lambda]` added to the root dev group, next to the existing `[secretsmanager]` | `>=1.35,<2` | Strict mypy on the Lambda client calls | Q9 A |
| Packaging | Workspace member `apps/admin-cli`, distribution `coursefit-admin`, console script `coursefit-admin = coursefit_admin.cli:main` | none | Runs with `uv run --package coursefit-admin coursefit-admin`. It is not published. | Q6 A |
| Tests | pytest, pytest-asyncio, Hypothesis, respx (from C5), and the U1 testcontainers Postgres fixture | dev group (existing) | No new test dependency | Q9 A |

## Dependency layout
- **`coursefit-admin` runtime dependencies**: `coursefit-contracts`, `coursefit-platform` and `coursefit-cornell` (all workspace), plus `boto3`.
- **Root dev group**: `boto3-stubs[lambda]` is added.
- **CI**: `apps/admin-cli` is added to the mypy paths, and a `catalog check` step is added.

## Rejected alternatives
- **SSM port forwarding** (Q1 B). It needs an instance or endpoint to run and patch, a change to the RDS security group, and operator read access to the app secret. It also needs a libpq `hostaddr` addition to keep `verify-full` working through the tunnel.
- **Public RDS** (Q1 C). It contradicts NFR-2.11 and SECURITY-07.
- **`coursefit_migrator` or a third role** (Q2 B, C). The migrator can drop tables. A third role needs a migration, a bootstrap change and a new secret for no extra protection, because the admin function already runs only the key commands.
- **A synchronous refresh invoke, or a refresh inside the admin Lambda** (Q3 B, C). Either needs a long client timeout, or a second function with Cornell egress and a 10-minute timeout.
- **A shared operator IAM user** (Q4 B). Shared long-lived keys and no per-person accountability.
- **Typer or Click** (Q5 B, C). Extra dependencies with no need for them.
- **`uv tool install`** (Q6 B), **`--json` output** (Q8 B), **a coverage threshold** (Q9 B), **CI timing tests** (Q7 C). Not needed for a team-only tool with two days left.
