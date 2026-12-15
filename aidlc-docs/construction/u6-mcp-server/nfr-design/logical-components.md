# U6 MCP Server Logical Components (tools and handler)

Patterns are in [nfr-design-patterns.md](nfr-design-patterns.md). All code lives in `apps/mcp-server/src/coursefit_server/`. Module names are proposals that Code Generation may adjust (Team Standing Rule 2 applies to any change).

## 1. Components

| Component | Module | Role | Patterns |
|---|---|---|---|
| `ToolRegistry` | `tools/registry.py` | The 12 `ToolSpec`s: name, U0 input model, description with host guidance, `needs_plan`, `model_backed`, the service call | P1 |
| `ToolDispatcher` | `tools/dispatch.py` | `on_list_tools` and `on_call_tool` for the low-level `Server`: rate limit → validate → ownership → deadline → service → `error_boundary` → `CallToolResult` | P1, P6 |
| `HttpGate` | `http/gate.py` | ASGI middleware: request ID, 256 KB limit, Bearer authentication, `client_id` context variable, access-log line | P2, P3, P5 |
| `build_app` | `app.py` | Builds the `Server`, the SDK Streamable HTTP app (stateless, JSON, `/mcp`, body limit) and wraps it in `HttpGate` | P1–P3 |
| `ServerRuntime` | `runtime.py` | Per-instance state: one event loop, the keeper task holding the session manager, first-invocation startup (secrets, gateway, `PlanningServices`), error registration | P4, P7 |
| `LambdaAdapter` | `lambda_handler.py` | `handler(event, context)`: Function URL event to an ASGI request and back, on the `ServerRuntime` loop | P4 |
| `ServerSettings` | `settings.py` | Reads the non-secret environment variables and the OpenRouter secret ARN; local-mode variables | P7 |
| `SdkLogBridge` | `logging_bridge.py` | Redacting handler on the `mcp` logger, producing `sdk_log` events | P5 |
| `local` command | `local.py` (console script `coursefit-server`) | Local mode on `127.0.0.1` with uvicorn | P7 |
| Job handlers | `jobs/` | `roster_refresh_handler`, `plan_cleanup_handler`, `migrate_handler` | P8 |
| `McpHarness` | `tests/harness.py` | The SDK MCP client over `httpx2.ASGITransport`, shared by all test layers | §3 of the patterns |

No queue, cache or circuit breaker is added. The only caches are C5's roster cache and the per-instance runtime.

## 2. Lambda entry points (handoff to Aditya)

| Lambda | Handler | Timeout | Reserved concurrency |
|---|---|---|---|
| MCP (Function URL, BUFFERED, auth NONE) | `coursefit_server.lambda_handler.handler` | 90 s (NFR-R Q2) | 10 (U1-NFR-L2) |
| Roster refresh (EventBridge, daily) | `coursefit_server.jobs.roster_refresh_handler` | 15 min (U1-NFR-T9) | 1 |
| Plan cleanup (EventBridge, daily) | `coursefit_server.jobs.plan_cleanup_handler` | Infrastructure Design decides; above the 30 s statement limit (U1-NFR-T8) | 1 |
| Migrate (deploy step) | `coursefit_server.jobs.migrate_handler` | Infrastructure Design decides | 1 |

## 3. Environment variables (proposed; confirmed in Infrastructure Design)

| Variable | Used by | Meaning |
|---|---|---|
| `COURSEFIT_DB_SECRET_ARN` | MCP, roster refresh, plan cleanup | App-role database secret (U1, existing) |
| `COURSEFIT_MIGRATOR_SECRET_ARN` | Migrate | Migrator-role secret (U1, existing) |
| `COURSEFIT_OPENROUTER_SECRET_ARN` | MCP | Secrets Manager secret holding the OpenRouter key |
| `COURSEFIT_PRIMARY_MODEL`, `COURSEFIT_FALLBACK_MODEL` | MCP | OpenRouter model IDs (values from U4's tuning) |
| `COURSEFIT_RULES_PATH` | MCP | Optional; defaults to the `rules/2026-27.yaml` shipped in the bundle |
| `AWS_REGION` | All | Set by Lambda |
| `COURSEFIT_LOCAL_DATABASE_URL`, `OPENROUTER_API_KEY` | Local mode only | Read from the developer's environment; never set on AWS (NFR-2.3) |

## 4. Interface items

- **I-U1-1 (for Saksham), own commit in the U6 Code Generation PR.** U1's log allow-list gains these fields:
  - `http_method` (GET, POST, DELETE, OPTIONS, other);
  - `http_path` (`/mcp` or `other`);
  - `http_status` (an integer from 100 to 599);
  - `mcp_method` (the fixed set in P5);
  - `sdk_logger` (matches `^mcp(\.[a-z_]+)*$`).

  The events `http_request` and `sdk_log` are documented, and no new metric names are added. U1's tests gain the matching accept and reject cases.
- **component-methods.md:** C1 gains the dispatcher order and result encoding. C12 records that the job handlers live in `coursefit_server.jobs`.

## 5. Dependencies

- Runtime: `mcp` (2.3.x), plus the workspace packages.
- Local-only group: `uvicorn`, pinned to the locked version (NFR Design Q5).
- Tests: existing workspace tools. `httpx2` comes with `mcp`.
