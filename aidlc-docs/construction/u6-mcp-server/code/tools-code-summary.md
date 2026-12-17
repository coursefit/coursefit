# U6 MCP Server (tools, handler and jobs): Code Summary

Generated 2026-12-16 from `aidlc-docs/construction/plans/u6-mcp-server-tools-code-generation-plan.md`. Driver: Aryan Patel, who took over from Uday Tyagi with his agreement because he hadn't started the code. Branch `u6-mcp-server`. Aditya's infrastructure code summary is a separate file (`code-summary.md`, PR #20), so this one is named `tools-code-summary.md`.

## Files

| Path | Purpose |
|---|---|
| `apps/mcp-server/pyproject.toml` | New workspace member `coursefit-server`: `mcp==2.3.0` plus U0–U5; `uvicorn` in a local-only group; console script `coursefit-server` |
| `src/coursefit_server/settings.py` | `ServerSettings` (Lambda), `LocalSettings`, OpenRouter secret parsing (plain or `{"api_key"}`), database URL parsing |
| `src/coursefit_server/tools/registry.py` | The 12 `ToolSpec`s with descriptions that carry the busy-time guidance |
| `src/coursefit_server/tools/dispatch.py` | `ToolDispatcher`: the P1 chain, field-path-only validation messages, `CallToolResult` encoding |
| `src/coursefit_server/http/gate.py` | `HttpGate`: request ID, 256 KB limit, Bearer auth (401 or 429), context variables, access log, generic SDK error bodies |
| `src/coursefit_server/errors.py`, `context.py`, `logging_bridge.py` | Error registration for U3, U4 and U5; per-request context; redacting bridge for the `mcp` logger |
| `src/coursefit_server/app.py`, `runtime.py` | Low-level `Server` plus stateless JSON Streamable HTTP; `ServerRuntime` (one loop, keeper task, lazy services) |
| `src/coursefit_server/local.py` | `coursefit-server local` (127.0.0.1, uvicorn) and `coursefit-server init-local` |
| `src/coursefit_server/lambda_handler.py` | Function URL (payload v2.0) to ASGI adapter |
| `src/coursefit_server/jobs/` | `roster_refresh_handler` (AdvisoryLock, remaining-time deadline), `plan_cleanup_handler`, `migrate_handler` |
| U1 `observability/logs.py` + test | I-U1-1: `http_method`, `http_path`, `http_status`, `mcp_method`, `sdk_logger` (own commit, for Saksham) |
| Root `pyproject.toml`, `.github/workflows/ci.yml`, `uv.lock` | Workspace registration, mypy path, pytest path, CI mypy list; `mcp` 2.3.0, `uvicorn` 0.58.0 |
| `apps/mcp-server/tests/` (6 test files + `u6_support.py`, `u6_db.py`) | Tool tests, gate and Lambda adapter tests, job tests, Postgres tests, properties, speed |
| `apps/mcp-server/README.md` | Running locally, connecting Claude Code or Desktop, getting an OpenRouter key, variables, Lambda entry points |

## Verification (2026-12-16)

| Check | Result |
|---|---|
| `uv lock --check`, `uv sync --locked` | OK |
| `ruff check .`, `ruff format --check .` | Clean (246 files) |
| Strict mypy, the CI command plus `apps/mcp-server` | No issues in 241 files |
| `CI=1 HYPOTHESIS_PROFILE=ci COURSEFIT_PERF_FACTOR=2 pytest` (whole workspace, Postgres via Docker) | **1,076 passed**, 0 failed. U6 has 37. |
| `pip-audit --skip-editable` | No known vulnerabilities |

**Local smoke test.** Real HTTP, a Postgres 17 container, and the real SP27 roster.
- **Setup:** `init-local` applied 5 migrations. `coursefit-admin roster snapshot` loaded **4,606 courses from 173 subjects** with 174 requests in 2 min 54 s; 14 classes were skipped as `invalid_model` (0.3%).
- **Calls with a key from `coursefit-admin keys issue`, through the SDK client against `coursefit-server local`:**
  - no key gave 401;
  - `initialize` reported `coursefit 0.1.0`, and `tools/list` returned 12 tools;
  - `list_requirements` returned the six verified rules;
  - `start_plan`, `set_busy_blocks` and `list_plans` worked;
  - an unknown course gave `not_found`;
  - `say` with a dummy OpenRouter key gave `model_unavailable`.
- **Logs:** 11 access-log lines, with no key, student text or OpenRouter key in them.

## Not done (recorded honestly, per CG Q4 A)

- The [real-key local MCP smoke](code-summary.md#pr-21-development-smoke-checkpoint) passed as development evidence. The [AWS desktop checklist](../infra/nfr-design/logical-components.md) remains pending.
- **S1–S10 through MCP:** one full demo flow runs through MCP on Postgres (start, busy time, question, results, plan detail, a bad key refused). The full S1–S10 set is covered at the service level by U5's tests on Postgres, but isn't repeated through MCP.
- **Speed test:** p95 over 200 warm calls is checked for `list_requirements`, not for every tool.
- **Migrate on Postgres:** Handler tests cover the error path and contract. The integrated release-image smoke applies all five packaged migrations to disposable PostgreSQL 17 and verifies a second invocation applies zero.
- **AWS:** nothing is deployed from this work (PR #20).

## Decisions (Rule 2)

These are recorded in `nfr-design/logical-components.md` §6:
- the timeouts (75 / 600 / 60 / 300 s);
- the secret format;
- no default fallback model;
- `{"items": [...]}` for list results;
- generic SDK error bodies (found by P-U6-1);
- request context through context variables;
- `init-local`;
- where `begin_invocation` is called;
- unknown tools give `invalid_input`.

`component-methods.md` C1 and C12 are updated. Rule 1: no requirement or story is affected (NFR-2.3 and US-6.1 already cover local mode).

## Notes for other units

- **Aditya (U6 infrastructure):**
  - The entry points and events match the integration handoff.
  - The MCP adapter disables DNS-rebinding protection (it uses the Function URL's host); local mode keeps it on.
  - The image must include `rules/2026-27.yaml` at `COURSEFIT_RULES_PATH`.
- **Sai Vamsi (U4):** set `COURSEFIT_FALLBACK_MODEL` once you pick one. The OpenRouter secret can be a plain key or `{"api_key": "..."}`.
- **Saksham (U1):** please review the I-U1-1 commit.
- **Uday:** the tool descriptions and server instructions are in `registry.py` and `app.py`. Worth a read before the desktop demo.
