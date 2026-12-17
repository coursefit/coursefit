# Security Test Instructions

| Check | How | Result |
|---|---|---|
| Dependency scan | `uv run pip-audit --skip-editable` | No known vulnerabilities (2026-12-16) |
| Auth, rate limit, ownership, redaction (unit + db) | in the pytest suites | Pass (986 unit + 89 db) |
| IaC lint and scan | CI `infrastructure` job: cfn-lint, `sam validate --lint`, ShellCheck, Trivy config (HIGH/CRITICAL) | Not rerun locally (tools not installed on this laptop); passed in CI on PR #20 and in U6 |
| Live: authentication | U6 Step 17 | Missing/invalid/revoked key → 401; malformed JSON → 400; 20+ failures → 429 `auth_ip_blocked` |
| Live: isolation | U6 Step 17 | Cross-user `get_plan`/`say`/`end_plan` → `not_found` + `authz_denied` metric; non-admin roles `implicitDeny` on Admin invoke; operator policy requires MFA |
| Live: logging and alerting | U6 Step 17 | 90-day retention on 5 log groups, zero keys or credentials logged; Auth alarm → SNS email delivered |

Security Baseline (SECURITY-01–15): compliant. Two documented `AWS-0104` exceptions remain, for MCP and Roster TCP 443 egress.
