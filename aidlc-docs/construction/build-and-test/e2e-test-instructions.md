# End-to-End Test Instructions

E2E runs against the live `us-east-1` demo (`coursefit-demo-*` stacks) from an MCP client. It needs an operator-issued key (`coursefit-admin keys issue`, AWS mode with MFA). Revoke every test key afterwards and never record a key.

## Workflow checked
1. Connect with a Bearer key; confirm 12 tools are discovered.
2. Full SP27 planning flow: `start_plan` → conversation (`say`) → shortlist → selection → save → resume in a new session.
3. Two identities: B cannot see or change A's plan.
4. Negative auth: missing, invalid and revoked keys are rejected.
5. Recording hygiene: no key visible on screen or in logs.

## Result (U6 Step 17, 2026-12-17 UTC)
**PASS on Antigravity Desktop 2.41.1** for all five steps, with native Bearer auth. All disposable test and E2E keys were revoked afterwards. Evidence: [U6 Step 17](../u6-mcp-server/code/code-summary.md#step-17-live-aws-verification) and the [Desktop acceptance record](../u6-mcp-server/infra/nfr-design/logical-components.md#desktop-acceptance-record-q3-and-q4).

The live E2E was **not rerun** in this Build and Test pass. Master `4bd921e` differs from the deployed image only in docs and in the `demo.sh` IAM-simulation parser fix (`98409f4`), which was itself exercised live. AWS resources were not touched in this stage.

## Benchmark (U8)
The live OpenRouter benchmark from U8 Code Generation (PR #19) had zero violations across two models. It was not rerun here.
