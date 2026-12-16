# CourseFit U6 · AWS integration handoff

**Status · December 16, 2026.** Infrastructure is ready for review. No AWS stack exists from this work. The release image, deployment, desktop acceptance and team Build and Test remain pending. [Runbook](runbook.md) · [Test evidence](code-summary.md) · [SAM](../../../../infra/template.yaml) · [Foundation](../../../../infra/foundation.yaml)

## Uday Tyagi · U5 and U6

**Ready.** The SAM template uses one Linux amd64 Python 3.12 image. Function URL events are buffered with application Bearer authentication at `/mcp`. Infrastructure supplies one private migration function, including separate bootstrap and capacity commands.

**Needed before release.** Supply a mergeable `apps/mcp-server/` workspace member, locked dependencies and tested entry points. The [handler branch at b91bac8](https://github.com/coursefit/coursefit/tree/b91bac8a8ca807e6d7faa390ec9f26a6da105001) contains design only. Preserve both owners’ state and audit entries when merging. Infrastructure NFR documents now live under [infra](../infra/nfr-design/logical-components.md).

| Required entry point | Contract | SAM timeout |
|---|---|---|
| `coursefit_server.lambda_handler.handler(event, context) -> dict` | Lambda URL event to buffered HTTP response with statusCode, headers and serialized body | 75 s |
| `coursefit_server.jobs.roster_refresh_handler(event, context) -> dict` | Accept `{"term":"SP27"}` from Scheduler and manual invoke. Return a nonempty dictionary of numeric counts. Emit swap outcome separately. | 600 s |
| `coursefit_server.jobs.plan_cleanup_handler(event, context) -> dict` | Accept `{}`. Delete plans idle for 30 days and return `{"deleted": n}`. | 60 s |
| `coursefit_server.jobs.migrate_handler(event, context) -> dict` | Accept `{}`. Run U1 migrations and return `{"applied": [versions]}`, including an empty list when current. | 300 s |

- Confirm MCP **75 s vs 90 s** in the handler design and roster **600 s vs 900 s**. C5 replaced the original 15-minute estimate. Keep the 60-second end-to-end target. Agree on request start +55 s for U5 instead of the earlier +60 s. U5 subtracts 3 s once, leaving +52 s for model work. Use an absolute monotonic deadline.
- Confirm the [image import checks](../../../../infra/tests/test_image.py), real HTTP adapter, 256 KB body gate, Bearer authentication on every request, 12 tools, owner isolation, generic errors and S1–S10 through MCP. Use one warm loop and call U1 `begin_invocation()` before dispatch. Verify the I-U1-1 access-log allow-list with Saksham. Do not log credentials, bodies or student text.
- Read `COURSEFIT_DB_SECRET_ARN` on MCP, roster and cleanup. Migration uses `COURSEFIT_MIGRATOR_SECRET_ARN`. MCP also receives `COURSEFIT_OPENROUTER_SECRET_ARN`, `COURSEFIT_PRIMARY_MODEL`, `COURSEFIT_FALLBACK_MODEL` and `COURSEFIT_RULES_PATH=/var/task/rules/2026-27.yaml`. Lambda supplies `AWS_REGION`. Confirm the exact secret payload format with Sai. Raw keys and local database URLs stay out of Lambda configuration.

## Saksham Diwan · U1 and U7

**Ready.** [U7 admin](../../../../apps/admin-cli/src/coursefit_admin/lambda_handler.py) is on master through [PR #17](https://github.com/coursefit/coursefit/pull/17). Its private `coursefit_admin.lambda_handler.handler(event: object, context: object) -> dict[str, object]` uses the app secret, 60 seconds and no URL. The operator policy permits only admin and refresh invocation with MFA.

**Review.** Confirm the [DB handoff](../../u1-platform/nfr-requirements/database-handoff.md) exception. Single-AZ private PostgreSQL 17, no extensions, 20 GiB gp3, TCP 5432 from Lambda groups, verified TLS, seven-day backups and one reusable connection per environment. Runtime secrets contain host, port, dbname, username and password. Only bootstrap reads the master secret. Check I-U1-1 with Uday. After staging verify key operations within 15 s including cold start and async refresh acceptance within 5 s. Never share issued keys as evidence.

## Aryan Patel · U2 C5

**Ready.** [C5 refresher](../../../../packages/coursefit-cornell/src/coursefit_cornell/roster/refresher.py) implements a session-level advisory lock. **Review with Uday** that the Lambda explicitly passes `AdvisoryLock(db)` on the same job connection. The default is `NullLock`. Confirm overlapping calls return already_running without a second fetch, one Cornell request per second, 600 s timeout and a failed swap preserving the last snapshot. Scheduler and Lambda async retries are configured to zero. Duplicate delivery remains possible.

## Sai Vamsi Allada · U4

**Decision needed.** Confirm the fallback model ID and OpenRouter secret representation with Uday before packaging. U8 selected `google/gemini-3.1-flash-lite` as primary. Use the two SAM model variables above. U8's older `COURSEFIT_MODEL` note is insufficient. Confirm the simplified provider schema in [ec06c95](https://github.com/coursefit/coursefit/commit/ec06c9513ac218ea606887c7578fc1952098ab1a) if still outstanding.

## Uday Tyagi · U8 relevance follow-up

Separate from deployment, review the [benchmark](../../../../benchmark/results/2026-12-15T06-15-04Z/report.md). Gemini finished S1, S2 and S7 within 60 seconds with zero hard violations but 0/7 expected hits. S1 and S7 interpretation checks failed. Compare expected IDs with eligibility and ranking, and explain the gap before making relevance claims. The report covers three scenarios, not desktop acceptance.

## Aditya Mahesh Chandak · U6 release

**Prepare privately.** Use short-lived AWS credentials in the intended account. Set `COURSEFIT_ACCOUNT`, `COURSEFIT_EMAIL` and the three model settings above. Verify the existing OpenRouter secret and credit eligibility. Confirm scoped deploy permissions in the [runbook](runbook.md), evaluation end date and the account-wide $25 gross monthly budget. Confirm the SNS subscription after controls are created.

**Release only after authorization.** Use us-east-1. Prefer reserved 10/1/1/1/1 with 114 initial slots. For the [temporary exception](../../plans/u6-demo-concurrency-proposal.md), explicitly set `COURSEFIT_CONCURRENCY=demo` on deploy, activate and verify. At 50 slots the private probe must find 55 free after deductions. Supervise sequential use, pause on pressure or capacity change and restore reservations privately. No hard per-function ceilings apply in demo mode.

Stage migration and SP27 first. Give operators `AWS_DEFAULT_REGION=us-east-1`, `COURSEFIT_ADMIN_FUNCTION` and `COURSEFIT_REFRESH_FUNCTION` from the stack. Confirm alerts and IAM isolation. Activate only after private checks. Verify both required desktop clients with Uday, then request Code Generation approval before team Build and Test. Teardown follows evaluation.
