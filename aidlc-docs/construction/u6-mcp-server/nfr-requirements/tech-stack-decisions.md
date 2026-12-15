# U6 MCP Server Tech Stack Decisions (tools and handler)

Decisions Q1 and Q8 are in `aidlc-docs/construction/plans/u6-mcp-server-nfr-requirements-plan.md`. The AWS and IaC choices are Aditya's, in Infrastructure Design.

| Area | Choice | Why |
|---|---|---|
| Language and workspace | Python 3.12, a new uv workspace app at `apps/mcp-server` (package `coursefit_server`) | Same as every other unit (NFR-4.1, AD-4) |
| MCP server | The official Python MCP SDK (`mcp` on PyPI, version 2.3.0 at the time of this decision), its server in stateless Streamable HTTP mode with JSON responses (2.x renamed `FastMCP` to `MCPServer`; which layer is used is decided in NFR Design) | Required by NFR-4.1. Stateless JSON fits a buffered Function URL (NFR-5.1, AD-1) |
| Lambda adapter | Our own small adapter: one event loop per instance, the session manager started once, Function URL event to and from ASGI | Q1: meets U1's T-3 and the SDK's start-once session manager, with no change to Aditya's bundle |
| Local mode | The same app served by uvicorn on `127.0.0.1` (local-only dependency group, NFR Design Q5) | Q1, Q8: develop, verify hosts and demo without AWS |
| Domain packages | `coursefit-contracts`, `coursefit-platform`, `coursefit-cornell`, `coursefit-recommend`, `coursefit-planning` (workspace) | The tools wire U5's services; U1 supplies access, logs and errors |
| Tests | pytest, pytest-asyncio, Hypothesis with the shared profiles, the SDK's MCP client over in-process HTTP (`httpx2.ASGITransport`, NFR Design Q4), U1's disposable PostgreSQL 17 fixture, `FakeModelGateway` | Q7; NFR-4.2 asks for an in-process MCP client with a fake model |
| Quality | Ruff, Ruff format, strict mypy, pip-audit, `uv lock --check` | Same as the other units (NFR-2.10) |

## New dependencies

- **Runtime: `mcp` only** (Q8), pinned in `uv.lock` and scanned by pip-audit. It brings its own dependencies, including Starlette, anyio, sse-starlette, httpx and uvicorn. The lock is regenerated with uv 0.11.32, the CI pin.
- **Development: uvicorn in a local-only dependency group** (amended by NFR Design Q5, 2026-12-15). The low-level `Server` chosen in NFR Design Q1 has no built-in web runner, so local mode calls uvicorn itself. It is pinned to the version already locked through the SDK, so there is nothing new to audit, and the Lambda bundle is unchanged. The other test tools already exist in the workspace.

## Rejected

| Option | Why not |
|---|---|
| Mangum | Runs ASGI startup and shutdown on every invocation, which conflicts with the start-once session manager (Q1) |
| uvicorn with the AWS Lambda Web Adapter | Changes the bundle, adds a layer and start-up time (Q1) |
| stdio for local mode | No HTTP and no auth, so it doesn't exercise the real request path (Q8) |
| Declaring uvicorn as a runtime dependency | The Lambda never runs it (Q8; NFR Design Q5 put it in a local-only group instead) |
| API key in the URL | Leaks into logs and history (Q6, NFR-2.7) |

## Note on bundle size

uvicorn is still installed in the Lambda bundle as a dependency of the SDK, though the Lambda never runs it. Leaving it out would mean overriding the SDK's own dependency list, which isn't worth the risk. This is listed as a handoff to Aditya.
