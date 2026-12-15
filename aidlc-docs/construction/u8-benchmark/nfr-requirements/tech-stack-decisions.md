# U8 Benchmark: Tech Stack Decisions

U8 uses only what the workspace already has. No new third-party dependencies (NFR-U8-S5).

| Concern | Choice | Reason |
|---|---|---|
| Language and packaging | Python 3.12, a uv workspace member `apps/benchmark`, package `coursefit_bench`, script `coursefit-bench` | Same layout as `apps/admin-cli` (unit-of-work.md). |
| CLI | Standard library `argparse` | U7 uses it too. A small command surface (`run` and its options) doesn't need a framework. |
| Scenario files | YAML through `yaml.safe_load` (PyYAML, already used by U2 for `rules/2026-27.yaml`) | Easy to read and edit by hand. `safe_load` builds no arbitrary objects. |
| Validation and records | Pydantic v2 models that forbid extra fields; U0 `ContractModel` conventions | The same validation as the rest of the codebase. JSON round trip for `report.json` (P-U8-6). |
| Model calls | U4 `OpenRouterGateway` with `allow_fallback=False`, a caller-owned `httpx.AsyncClient`, and `on_attempt` for usage | Reuses production code, so the benchmark measures what students get (Q2 A). |
| Services and data | U5 `PlanningServices.build`, U1 `InMemoryPlanRepository`, U2 `InMemoryRosterRepository` and `RuleCatalog` | No database (FD Q5). |
| Constraint check | U3 `blocked_time` and `check_combination` with `SP27_CALENDAR` | The same check as U5's scenario tests (BR-CHK-1). |
| Timing | `time.perf_counter` for latency, `time.monotonic` for deadlines | A monotonic clock, unaffected by changes to the system clock. |
| Roster snapshot | C5 `RosterClient` and `map_class`, through `coursefit-bench snapshot` | Reuses U2's client, rate limit and field mapping; no new client (CG Q1). Run once; the file is committed. |
| Hashes and provenance | `hashlib.sha256`; `git rev-parse HEAD` and `git status --porcelain` through `subprocess` with fixed arguments, without a shell | Recorded per report (NFR-U8-R3). If git is unavailable, the report records `unknown` and still runs. |
| Report | `report.json` from Pydantic; `report.md` built with plain string formatting | No templating dependency. |
| Logging | U1 `get_logger` (structured JSON, allowed fields) | NFR-U8-S4. |
| Tests | pytest, pytest-asyncio, Hypothesis with the shared profiles, `FakeModelGateway` | Workspace standard. No network in CI (NFR-U8-M1). |
| Quality | Ruff, strict mypy, `pip-audit` through the existing CI | NFR-U8-M2. |
