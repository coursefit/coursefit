# Integration Test Instructions

## Setup
Docker must be running. Each `db` test module starts a disposable `postgres:17` container with testcontainers and removes it afterwards. No manual setup or cleanup is needed.

```bash
HYPOTHESIS_PROFILE=ci uv run pytest -m db --hypothesis-show-statistics   # serial: one container per module
```

## Scenarios covered
| Scenario | Where |
|---|---|
| U1 Platform: migrations, API-key hashing, auth and rate-limit blocks, plan store, idle cleanup on real Postgres | `packages/coursefit-platform/tests/*db*` |
| U2 C5 Roster: atomic term swap; a failed refresh leaves the previous data | `packages/coursefit-cornell/tests` (db) |
| U5 Planning on Postgres: saved plan survives a resume; property tests over the store | `packages/coursefit-planning/tests` (db) |
| U6 MCP server end to end in process: HTTP gate → tools → U3/U4/U5 → Postgres, plus jobs | `apps/mcp-server/tests/test_server_db.py`, `test_server_scenarios.py`, `test_server_jobs.py` |
| U7 Admin CLI: keys issue/list/revoke on Postgres, local mode and the admin Lambda handler | `apps/admin-cli/tests` (db) |
| U6 infrastructure: `demo.sh` and bootstrap logic with stubbed AWS (offline) | `uv run pytest -q infra/tests` |

## Results on master `4bd921e` (2026-12-16)
- `pytest -m db`: **89 passed**, 0 failed, 35.9 s.
- `pytest -q infra/tests`: **44 passed**, 0 failed. Run with AWS credentials blanked (`AWS_CONFIG_FILE=/dev/null`, `AWS_SHARED_CREDENTIALS_FILE=/dev/null`). No AWS calls.

## Caveat
`tests/integration/` holds only `.gitkeep`. Cross-unit integration is tested through the MCP server's scenario and database tests above, not through a separate top-level suite.
