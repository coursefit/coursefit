# U6 MCP Server — Code Generation plan

**Scope.** This is the single source of truth for Aditya's infrastructure, image, deployment and R2 work. Approval covers the sequence below. Uday owns C1, C12 and tests in `apps/mcp-server/`. Do not implement duplicate handlers. U6 owns no tables, migrations, browser UI or primary stories. It integrates the [story map](../../inception/application-design/unit-of-work-story-map.md) through the [approved design](../u6-mcp-server/infrastructure-design/infrastructure-design.md) and [release sequence](../u6-mcp-server/infrastructure-design/deployment-architecture.md).

## Readiness and handoff

- [x] Step 1. Inspect the Python 3.12 uv workspace, CI, U0–U5 packages, U7 admin entry point and approved designs. Master e93542b has no infra directory or MCP app. Docker CLI is present. SAM CLI is missing.
- [x] Step 2. Compare the remote U6 handoff at b91bac8 with master. Both owners used the same U6 NFR document and plan paths. Preserve both histories when integrating. The remote branch contains design only. Verify the eventual app revision before packaging.
- [x] Step 3. Verify us-east-1 quota status. On 2026-12-16 the request for 1,000 was CASE_OPENED with 50 unreserved. Build locally now. Only the live release depends on sufficient capacity.

| Function | Expected image command | Reserved | MiB | Approved timeout |
|---|---|---|---|---|
| MCP | coursefit_server.lambda_handler.handler | 10 | 1024 | 75 s |
| Roster | coursefit_server.jobs.roster_refresh_handler | 1 | 1024 | 600 s |
| Cleanup | coursefit_server.jobs.plan_cleanup_handler | 1 | 512 | 60 s |
| Migrate | coursefit_server.jobs.migrate_handler | 1 | 512 | 300 s |
| Admin | coursefit_admin.lambda_handler.handler | 1 | 512 | 60 s |

**Integration approval.** The owner approved and merged [handler PR #21](https://github.com/coursefit/coursefit/pull/21) after CI and the real-key local `say` check passed. The four U6 entry points, roster advisory lock, 75/600/60/300-second timeouts and 55-second U5 deadline match the integration handoff. The 60-second end-to-end target remains part of live verification.

## Part 2 — local implementation after plan approval

All paths below are relative to the workspace root. Keep the deploy tooling in `infra/`. Use one operational entry point, two stack templates and a single build context.

- [x] Step 4. Add `infra/demo.sh` with explicit check, build, deploy, verify and teardown commands. Check AWS CLI, SAM CLI, Docker, uv and pinned validation tools. Separate offline checks from authenticated preflight. Require explicit target identity and us-east-1 for live actions. Never print secrets. Add only generated paths to `.gitignore`.
- [x] Step 5. In `infra/foundation.yaml` define a tagged private ECR repository with immutable tags, encryption and scans. Include an account-wide monthly USD 25 actual unblended budget excluding credits and refunds, with 50/80/100 percent email notifications, plus an SNS alarm topic. Take the recipient privately. Stage cost controls before hourly resources. Test budget scope and subscription confirmation.
- [x] Step 6. Extend the foundation with the approved VPC, internet gateway, one NAT and Elastic IP, isolated database subnets in two AZs and a private DNS Secrets Manager endpoint. Test route and group isolation. Only MCP and roster use NAT. Restrict RDS ingress to function groups on TCP 5432. Cover US-6.3 and U1 network requirements.
- [x] Step 7. Add private encrypted single-AZ PostgreSQL 17 with seven-day backups, forced TLS and no proxy. Generate role secrets compatible with U1's host, port, dbname, username and password schema. Verify how the managed master secret supplies connection metadata before bootstrap. Use existing U1 SQL and migrations. Keep the OpenRouter key outside templates and image layers (US-7.5).
- [x] Step 8. Create `infra/template.yaml` for SAM. Reference foundation outputs and one ECR digest. Configure the five commands and limits above, separate execution roles, scoped secret ARNs and 90-day log groups. Only migration temporarily gets bootstrap access. Restrict MFA operators to invoking admin and roster. Export COURSEFIT_ADMIN_FUNCTION and COURSEFIT_REFRESH_FUNCTION for U7 (US-7.1, US-7.4).
- [x] Step 9. In the SAM template add the MCP-only buffered Function URL, disabled during setup. Use NONE with U1 Bearer checks and URL-only public invoke permissions. Map COURSEFIT_DB_SECRET_ARN, COURSEFIT_OPENROUTER_SECRET_ARN, COURSEFIT_PRIMARY_MODEL, COURSEFIT_FALLBACK_MODEL and COURSEFIT_RULES_PATH. Ensure the deploy does not expose database passwords or raw model keys (US-6.1–6.4, US-7.5).
- [x] Step 10. Add daily EventBridge Scheduler refresh at 06:00 UTC and cleanup at 07:00 UTC, initially disabled. Use target-specific roles and zero scheduler and async retries. Test SP27 manual refresh, 30-day expiration and failure handling. Wire CloudWatch alarms for auth failures, denials, stale or failed swaps, invocation errors, missing completions and dropped events. Check actual emitted metric names, dimensions and missing-data behavior against U1 and U2 (US-6.1, US-6.5, US-7.4).
- [x] Step 11. Add `infra/tests/test_templates.py` and `infra/tests/test_demo.py`. Parse templates with CloudFormation-aware tooling. Assert the resource invariants above. Stub CLI responses for wrong region, insufficient quota, missing inputs, bootstrap failure, migration failure, release rollback and refusal to remove unrelated resources. No AWS credentials in tests.
- [x] Step 12. Build `infra/Dockerfile` and `infra/Dockerfile.dockerignore` from the repository root. Pin Python 3.12 Linux amd64 base and build tooling. Install locked runtime packages only, including U7, boto3 and compatible psycopg binaries. Include U1 migrations, verified RDS CA, time zone data and rules/2026-27.yaml. Exclude .env, local credentials, Git metadata and dev artifacts. Generate SBOM and verify scan results before publication.
- [x] Step 13. Reconcile the merged handler handoff, import all five release commands, check bundled rules and CA, verify model environment mapping and exercise packaged bootstrap and migration on disposable PostgreSQL. Record the [integrated release evidence](../u6-mcp-server/code/code-summary.md#step-13-integrated-release). Handler coverage includes the 12 tools, ownership, warm reuse and one complete PostgreSQL conversation through MCP. S1–S10 pass at the U5 service layer and through the local MCP server. U3 and U4 stay behind U5. Trace US-1.1–1.3, US-2.1, US-3.3, US-4.3, US-5.1, US-5.4 and US-6.1–6.5.
- [x] Step 14. Complete release and teardown in `infra/demo.sh`. Preview change sets, publish and verify one digest, deploy migration first, remove bootstrap privileges even on failure, check migration result, then activate app, seed SP27 and enable URL and schedules. Keep the last working digest for rollback. Make unchanged reruns safe. Test every failure boundary with fake AWS responses.
- [x] Step 15. Extend `.github/workflows/ci.yml` with credential-free SAM validation, CloudFormation lint, IaC scans and infrastructure tests. Keep existing locked sync, Ruff, strict mypy, pytest, catalog check and pip-audit. Run locally and retain evidence. Verify SECURITY-01–15 against the approved design. Apply PBT-02/03/07/08/09 with Hypothesis to new deterministic conversions where applicable. Resiliency disabled.

## Live verification and closeout

- [x] Step 16. Write `aidlc-docs/construction/u6-mcp-server/code/runbook.md` with exact commands, prerequisites, rollback and manual teardown. Recheck credits, private email recipient, account, evaluation date, regional support and actual unreserved headroom before provisioning. Require at least 114 unreserved slots initially in reserved mode and count only missing reservations on updates. The approved supervised demo amendment permits explicit omission for a new deployment only. Keep live execution separate from local CI.
- [x] Step 17. At the authorized deployment, confirm budget and SNS delivery, private database access, migration result, all five configured caps, job success and denied admin access. Run the full AWS checklist on one of ChatGPT Desktop (Codex), Claude Desktop, or Antigravity Desktop. Record the client, version and results for native authentication, all 12 tools, invalid-key rejection, isolation, planning through shortlist and plan resume. Preserve separate redacted security evidence and check latency under load. *(Completed 2026-12-17 in reserved mode `10/1/1/1/1` with Antigravity Desktop 2.41.1; see [code-summary.md](../u6-mcp-server/code/code-summary.md#step-17-live-aws-verification) and [logical-components.md](../u6-mcp-server/infra/nfr-design/logical-components.md#desktop-acceptance-record-q3-and-q4). Live stacks remain running for evaluation; disposable E2E keys revoked.)*
- [x] Step 18. Verify teardown preview against the stack inventory. Document post-evaluation manual deletion order, backup and log expiry, NAT and Elastic IP removal and residual billing review. Do not delete the evaluation environment during verification. Write `aidlc-docs/construction/u6-mcp-server/code/code-summary.md` with results, exceptions and extension coverage. Obtain Code Generation approval before whole-team Build and Test. *(Non-destructive preview verified 73 resources across the 3 live stacks on 2026-12-17 with zero resources removed; documented in [code-summary.md](../u6-mcp-server/code/code-summary.md#step-18-live-stack-inventory-and-teardown-plan). Awaiting explicit Code Generation approval.)*

## Plan approval

A) Request Changes — describe the change and why.

B) Continue to Code Generation — approve the full sequence and give a reason. Local work can start while AWS and handler integration are pending.

[Answer]: B: Approved for simplicity, reproducibility and compatibility. Work on u6-infrastructure locally.

## Local checkpoint — 2026-12-16

See [implementation evidence](../u6-mcp-server/code/code-summary.md). Steps 13, 17 and 18 remain open. The independent container and fake inventory tests passed. No live acceptance or teardown was performed.

## Approved amendment — decision A, 2026-12-16

Applies to Steps 3, 8, 10, 11, 14 and 16–18. See [decision and integration checklist](u6-demo-concurrency-proposal.md).
- [x] Record approval, update designs and identify upstream impact before coding.
- [x] Implement explicit demo mode, private capacity check, stop and restoration.
- [x] Validate modes, refusal cases and recovery offline. Update operator instructions.
- [x] Measure actual RDS capacity and verify AWS behavior during authorized deployment. *(Measured 2026-12-17 on PostgreSQL 17.9 `db.t4g.micro`: `maximum=79`, `reserved=9`, `observed=11`, `free=59` vs 14 reserved Lambda slots; deployed in full reserved mode because 1,000 unreserved slots were available. Step 18 remains open.)*

## Infrastructure PR preparation — 2026-12-16

- [x] Fetch remote branches and review PRs. Master e93542b includes U7 AWS via PR 17. No unpublished application changes found on remote team branches. U6 b91bac8 contains design only.
- [x] Prepare the [owner handoff](../u6-mcp-server/code/integration-handoff.md) and separate infrastructure NFR records from the handler paths.
- [x] Final independent checks passed (35 infrastructure tests and 1,029 workspace tests under CI settings). Published [draft PR #20](https://github.com/coursefit/coursefit/pull/20) for review. This does not close Steps 13, 17 or 18.

## PR #20 follow-ups — 2026-12-16

- [x] Review both PRs, record the owner's integration gate and document the roster and fallback deployment contracts before implementation.
- [x] Update the roster SAM async event age, template regression assertion and runbook. Keep the configured retry count at zero.
- [x] Make the fallback optional in SAM and the deploy script. Add deploy regression cases for omitted, empty and configured values. Document how to clear an existing fallback on redeploy.
- [x] Run offline validation and record evidence in the code summary and state. All 1,071 tests passed, including 42 infrastructure tests. SAM, CloudFormation lint, ShellCheck and the Trivy configuration scan passed.
- [x] Record approval to update the upstream model requirements and story, and to accept one full AWS pass on ChatGPT Desktop (Codex), Claude Desktop or Antigravity Desktop. See the [approval record](u6-pr20-follow-up-questions.md).
- [x] Prepare the isolated PR #21 checkout at `d7659ba`, sync locked dependencies and check for `OPENROUTER_API_KEY` without exposing values.
- [x] Run the real-key local smoke using `OPENROUTER_API_KEY` from the requested `.env`. Record the first `say` follow-up and the three-course shortlist after answering it in the [development checkpoint](../u6-mcp-server/code/code-summary.md#pr-21-development-smoke-checkpoint).
- [x] Apply the approved edits to FR-8.1, FR-8.2, US-7.5, D1, NFR-5.2, R2 and US-6.1. Align the U6 acceptance docs and related overview docs. The chosen client and results remain pending in Step 17.
- [x] Bring merged PR #21 into the infrastructure branch from master and preserve both audit histories and design records.
- [x] Validate the release image commands and model settings offline. Run packaged bootstrap and migrate against fresh PostgreSQL 17 on an isolated local network, with synthetic secrets and local-only transport. Verify a second migration applies nothing.

## Team review gate

- [x] Check the draft head and its CI results. Prepare a linked checkout with locked dependencies.
- [x] Replay S1–S10 through MCP over Streamable HTTP against disposable PostgreSQL 17 with scripted model responses. Record the [development evidence](../u6-mcp-server/code/code-summary.md#s1s10-mcp-replay).
- [x] Confirm `origin/master` (`f4fbb8c`) is already merged into `u6-infrastructure` (`8a08aa0`), verify both [GitHub checks](https://github.com/coursefit/coursefit/pull/20/checks) are green on `8a08aa0`, and mark PR #20 ready for team review on GitHub (2026-12-17). Steps 17 and 18 remain pending.
