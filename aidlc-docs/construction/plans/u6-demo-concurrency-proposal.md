# U6 temporary concurrency exception — approved 2026-12-16

December 16, 2026. This is a decision record for implementation. The [implementation plan](u6-mcp-server-code-generation-plan.md) retains reserved deployment as the default.

## Recommendation

Keep reserved deployment as the default. Allow an explicit, time-limited unreserved option only for a new supervised demo with insufficient applied capacity. Use one SAM parameter independent of bootstrap, migrate, staged and live modes. Omit ReservedConcurrentExecutions from all five functions via AWS::NoValue. Zero disables execution. Never silently drop an existing reservation or automatically downgrade on an AWS error. No warmers, additional services, new connection pool or change to U1 business logic.

[Lambda reservation rules](https://docs.aws.amazon.com/lambda/latest/dg/configuration-concurrency.html) require leaving 100 unreserved. The initial five reservations require 114 free slots. Inspect applied capacity and actual function reservations on updates. The current script deducts reservations based on stack existence. That would give a false positive during conversion from an unreserved installation. Verify the selected mode on both stacks and check each function for actual absence or its exact configured limit.

### Risk and acceptance boundaries

- **Database.** U1 checks out one connection per execution environment before authentication. The current shared pool of 50 could support roughly 50 simultaneous connection attempts, versus 14 planned active slots. Idle, replaced and operator sessions can add more. If the quota rises during the demo the exposure can grow again. Never assume a fixed RDS connection count from instance class. Before opening the URL, verify actual max_connections, reserved slots, current sessions and headroom on the target. Decline this option if that margin is unverified or a hard cap is required.
- **Requests.** MCP loses both the ten-call ceiling and guaranteed capacity. A burst can throttle other functions or be throttled by them. Use a short supervised window, one presenter, sequential clients, disposable keys and no load testing. The public URL remains reachable by strangers. These controls cannot enforce admission. Monitor concurrent executions, throttles, errors and RDS connections. Close public access and disable schedules if pressure rises or the quota changes. No deployment without a tested stop procedure.
- **Limits.** Keep U1's atomic fixed windows per key (60 calls/minute, 10 model calls/minute and 300/day) and source failure throttling. They control volume after invocation. They cannot bound connections, request overlap or unauthenticated compute. Keep no automatic request replay and reread saved state on uncertain outcomes.
- **Jobs.** Preserve daily schedules, timeouts, zero configured retries and alarms. Avoid overlapping manual refresh, admin and migration activity. Jobs lose dedicated slots. Lambda can still [delay or duplicate asynchronous delivery](https://docs.aws.amazon.com/lambda/latest/dg/invocation-async-error-handling.html). Require C5 AdvisoryLock on the job connection before fetching and preserve one Cornell request per second. U1 migration also locks. Cleanup's age-filtered DELETE can repeat, but duplicates still use capacity. Serialize key issuance and verify results before repeating. Check completion and snapshot age after the demo.
- **Return to normal.** Close access before conversion. Once capacity is applied, recheck headroom, restore migration 1 and application 10/1/1/1, verify all five and resume only after checks. Keep a partially converted deployment private. Approval covers implementation. AWS remains mandatory. Live provisioning and acceptance are separate.

## AIDLC scope

- Record a temporary exception to U6-P1 and U6-O1, U1-NFR-L2 and database handoff §1, NFR-C5-J1, U7-NFR-A3 and R4. Preserve U1-NFR-L1 as a target. Keep NFR-C5-R3 mandatory. Coordinate any edits to other owners' artifacts separately.
- Amend U6 NFR patterns, logical components, Infrastructure Design Q1, regional capacity and function table, deployment architecture, shared infrastructure, runbook, code summary and plan steps 3, 8, 10, 11, 14, 16–18. Track the temporary exception and removal in state and audit. No waiver of NFR-2.8 or user story acceptance. No edits proposed to shared requirements or stories.
- After approval, add template and fake CLI tests for reserved default, explicit fallback, refusal to downgrade, staging and activation consistency, partial conversion, actual reservation verification and rollback. Keep account, email, migration, ownership and teardown checks in both modes. Recheck security controls. No new domain model or property-test scope. Resiliency extension remains disabled.

## Evidence and remaining dependencies

- [x] Ran 13 selected local tests covering concurrent rate limits and plan creation, cleanup, refresh overlap and PostgreSQL advisory locks. The existing 100-call test accepts exactly 60 calls for one key. These tests do not size RDS.
- [x] Simulated fresh deployment at 50, 113 and 114 unreserved slots using the existing fake CLI. Only 114 reached staging. No live calls or fallback code in these tests.
- [x] Checked the remote handler branch at b91bac8. Existing independent image, admin, bootstrap, IaC and rollback tests remain separate from release acceptance.
- [ ] Integrate the real handlers after the handoff. Keep release packaging, cloud tests, client acceptance and real teardown preview pending.

## Handoff to Uday

1. Supply an integration-ready apps/mcp-server workspace revision with pyproject.toml, uv.lock, implementations and tests. Confirm imports for coursefit_server.lambda_handler.handler and coursefit_server.jobs.{roster_refresh_handler, plan_cleanup_handler, migrate_handler}. U7 admin and the temporary bootstrap command are already packaged separately.
2. Confirm buffered Function URL events and stateless /mcp responses, native Bearer auth on every request, all 12 tool contracts, decoded size gate, safe access logging including I-U1-1, per-call isolation and U1 begin_invocation on the warm loop. Supply in-process S1–S10 and negative-test results.
3. Confirm COURSEFIT_DB_SECRET_ARN for MCP, roster and cleanup, COURSEFIT_MIGRATOR_SECRET_ARN for migration, COURSEFIT_OPENROUTER_SECRET_ARN and its exact secret payload format, COURSEFIT_PRIMARY_MODEL, COURSEFIT_FALLBACK_MODEL and COURSEFIT_RULES_PATH. AWS_REGION comes from Lambda.
4. Accept the SP27 term payload for scheduled and operator refresh. Inject C5 AdvisoryLock explicitly, since the default is NullLock. Confirm numeric refresh counts and swapped metric, cleanup deleted count, migration applied list and safe failures. Exercise concurrent refresh and failed writes.
5. Reconcile handler design against infrastructure. Proposed MCP timeout 75 s versus Uday's 90 s. Roster 600 s per C5 versus the superseded 900 s. Cleanup 60 s and migration 300 s. Pass an absolute U5 deadline at request start + 55 s within the 60 s target, replacing the older +60 s handoff if agreed. U5 already subtracts three seconds for saving, leaving the model cutoff at +52 s. Do not subtract twice.

## Implementation evidence

- [x] Conditional SAM property on all five functions and explicit CLI policy. Confirmed reserved, demo, insufficient headroom, absent metrics, drift, failed probe and partial restoration against simulated AWS.
- [x] Validated capacity SQL using disposable PostgreSQL 17 with simulated RDS allowances. 35 infrastructure tests and 13 targeted U1 and C5 tests passed.
- [ ] Verify actual database headroom and AWS runtime behavior after provisioning. See the [runbook](../u6-mcp-server/code/runbook.md).

## Approval

A) Approve implementation of the explicit supervised fallback because a short demo can accept shared capacity and verified database headroom.

B) Keep reserved-only deployment because hard concurrency isolation is required.

C) Other (describe the adjustment and reason).

[Answer]: A: Low expected demo traffic and pending AWS quota justify a temporary opt-in with database checks. Keep AWS mandatory and preserve the default reservation policy.
