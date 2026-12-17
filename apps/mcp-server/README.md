# coursefit-server (U6 MCP server)

CourseFit's MCP server: the 12 tools a student's assistant calls, plus the scheduled jobs. Design: `aidlc-docs/construction/u6-mcp-server/`.

- **Request path:** `HttpGate` (256 KB limit, `Authorization: Bearer` only, access log) → the MCP SDK's stateless Streamable HTTP app at `/mcp` → our dispatcher (rate limit → validate → plan ownership → 55 s deadline → U5 service → error boundary).
- **Two ways to run it:** **local mode** on your laptop (this README), or **AWS Lambda** (entry points below; infrastructure is Aditya's, PR #20).

## Run it locally

You need Docker, [uv](https://docs.astral.sh/uv/) and an **OpenRouter API key**: sign up at <https://openrouter.ai>, add a few dollars of credit, and create a key under *Keys*. Never commit it; keep it in your shell or an untracked `.env`.

```sh
uv sync --locked --all-packages

# 1. A local Postgres 17 (loopback only)
docker run -d --name coursefit-db -e POSTGRES_PASSWORD=<pick-one> -e POSTGRES_DB=coursefit \
  -p 127.0.0.1:5432:5432 postgres:17

# 2. Roles and tables (once). The app password is your own choice.
export COURSEFIT_LOCAL_ADMIN_URL=postgresql://postgres:<pick-one>@127.0.0.1:5432/coursefit
export COURSEFIT_LOCAL_APP_PASSWORD=<another-password>
uv run coursefit-server init-local

# 3. Load the real Spring 2027 roster (about 3 minutes, 1 request per second to Cornell)
export COURSEFIT_DB_HOST=127.0.0.1 COURSEFIT_DB_USER=coursefit_app COURSEFIT_DB_PASSWORD=<another-password>
uv run coursefit-admin roster snapshot --term SP27

# 4. A CourseFit API key for your assistant (shown once: store it)
uv run coursefit-admin keys issue --label my-laptop

# 5. Start the server
export COURSEFIT_LOCAL_DATABASE_URL=postgresql://coursefit_app:<another-password>@127.0.0.1:5432/coursefit
export OPENROUTER_API_KEY=<your OpenRouter key>          # or JSON {"api_key": "..."}
export COURSEFIT_PRIMARY_MODEL=google/gemini-3.1-flash-lite   # optional; this is the default
# export COURSEFIT_FALLBACK_MODEL=<model id>             # optional; none by default
uv run coursefit-server local --port 8000
```

The server listens on `http://127.0.0.1:8000/mcp` only, with DNS-rebinding protection on. Local smoke tests count as development evidence. AWS acceptance requires one full pass against the deployed endpoint on ChatGPT Desktop (Codex), Claude Desktop, or Antigravity Desktop. See the [AWS checklist](../../aidlc-docs/construction/u6-mcp-server/infra/nfr-design/logical-components.md).

### Connect an assistant

Both clients connect over HTTP with the CourseFit key from step 4 as a Bearer header.

**Claude Code:**

```sh
claude mcp add --transport http coursefit http://127.0.0.1:8000/mcp \
  --header "Authorization: Bearer <CourseFit API key>"
```

**Claude Desktop:** add a remote MCP server with URL `http://127.0.0.1:8000/mcp` and the header `Authorization: Bearer <CourseFit API key>`. The exact settings screen depends on your Desktop version; that the header is passed is what the R2 spike checks.

Then ask, for example: *"Use CourseFit to find me a 3-credit Spring 2027 course on data and society that counts toward the Business minor's financial accounting requirement. I work Fridays after noon."*

## Environment variables

| Variable | Where | Meaning |
|---|---|---|
| `COURSEFIT_LOCAL_DATABASE_URL` | local | `postgresql://user:password@host:port/db` for the app role |
| `OPENROUTER_API_KEY` | local | Your OpenRouter key: a plain key or `{"api_key": "..."}` |
| `COURSEFIT_LOCAL_ADMIN_URL`, `COURSEFIT_LOCAL_APP_PASSWORD` | `init-local` only | Superuser URL (localhost only) and the app role's password |
| `COURSEFIT_DB_SECRET_ARN` | Lambda: MCP, roster, cleanup | App-role database secret (U1) |
| `COURSEFIT_MIGRATOR_SECRET_ARN` | Lambda: migrate | Migrator-role secret (U1) |
| `COURSEFIT_OPENROUTER_SECRET_ARN` | Lambda: MCP | Secrets Manager secret: a plain key or `{"api_key": "..."}` |
| `COURSEFIT_PRIMARY_MODEL` | both (required on Lambda) | OpenRouter model ID; local default `google/gemini-3.1-flash-lite` |
| `COURSEFIT_FALLBACK_MODEL` | both, optional | No fallback unless set |
| `COURSEFIT_RULES_PATH` | both, optional | Default `rules/2026-27.yaml` (Lambda: `/var/task/rules/2026-27.yaml`) |

A missing or bad value stops startup with a message naming the variable, never its value.

## Lambda entry points (for U6 infrastructure)

| Function | Handler | Event | Returns | Timeout |
|---|---|---|---|---|
| MCP (Function URL, BUFFERED) | `coursefit_server.lambda_handler.handler` | payload v2.0 | HTTP response dict | 75 s |
| Roster refresh | `coursefit_server.jobs.roster_refresh_handler` | `{"term": "SP27"}` | numeric counts (`swapped`, `already_running`, …) | 600 s |
| Plan cleanup | `coursefit_server.jobs.plan_cleanup_handler` | `{}` | `{"deleted": n}` | 60 s |
| Migrate | `coursefit_server.jobs.migrate_handler` | `{}` | `{"applied": [versions]}` | 300 s |

- Each runs on one event loop per instance and calls U1's `begin_invocation()` first.
- The roster job passes `AdvisoryLock(db)`, so overlapping runs return `already_running`, and uses Lambda's remaining time minus 10 s as C5's deadline.
- A failed job raises a generic `RuntimeError("job failed")` after logging only the exception type.

## Tests

```sh
uv run pytest apps/mcp-server                      # Postgres tests start a container (Docker)
HYPOTHESIS_PROFILE=ci CI=1 uv run pytest apps/mcp-server
```

The tests use the real MCP SDK client over in-process HTTP, a scripted fake model and a disposable PostgreSQL 17. No key or network is needed.
