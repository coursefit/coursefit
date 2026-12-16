# U6 technology decisions

These choices retain the approved architecture. See [U6 requirements](nfr-requirements.md).

| Area | Choice and reason |
|---|---|
| Runtime | Python 3.12+, uv workspace lock, official MCP Python SDK and FastMCP in stateless Streamable HTTP mode. Use the existing U0 Pydantic schemas and U1 access layer to avoid duplicating policy. Confirm event loop reuse with Uday for warm connections. |
| Transport | Keep the Lambda Function URL for the 60-second shortlist target. Use native Bearer headers first (Q2). Add no proxy dependency unless native tests fail and the fallback is reviewed. |
| Database | Keep U1's PostgreSQL 17 configuration with no extensions, private subnets, RDS encryption and one reusable connection per instance. No RDS Proxy for demo load. Use separate migration and runtime secrets. |
| Delivery | Build a shared Lambda bundle including coursefit_admin.lambda_handler.handler (Q1), MCP and job handlers, rules directory, verified RDS CA and time zone data if absent. Smoke-test imports, COURSEFIT_RULES_PATH and catalog loading. Confirm handler names and environment variables with Uday before packaging. |
| AWS | Use EventBridge schedules, CloudWatch metrics, alarms and logs, Secrets Manager and AWS Budgets (Q3). Choose IaC tool, network egress, access logging and bootstrap procedure during Infrastructure Design. Keep the existing account separate from the disposable deployment lifecycle. |

## Test strategy

Use pytest, respx, the in-process MCP client and a fake model for repeatable protocol, ownership, error and deadline tests. Run Ruff and the existing workspace checks. Keep real host and AWS verification separate.

Use **Hypothesis** (PBT-09) for deterministic adapters. Round-trip valid U0 payloads through MCP serialization (02). Check that error mapping never echoes sensitive input and oversized payloads never reach dispatch (03). Generate valid and invalid boundary sizes, Unicode and optional fields (07). Preserve shrinking and reproducible failing examples with synthetic data (08). PBT-01, 04, 05, 06 and 10 are advisory. Resiliency Baseline is disabled.
