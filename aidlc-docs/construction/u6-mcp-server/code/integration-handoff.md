# CourseFit U6 · AWS integration handoff

**Status · December 16, 2026.** Infrastructure is ready for review. No AWS stack exists from this work. The release image, deployment, desktop acceptance and team Build and Test remain pending. [Runbook](runbook.md) · [Test evidence](code-summary.md) · [SAM](../../../../infra/template.yaml) · [Foundation](../../../../infra/foundation.yaml)

## Uday Tyagi and Aryan Patel · U5 and U6

**Ready.** The SAM template uses one Linux amd64 Python 3.12 image. Function URL events are buffered with application Bearer authentication at `/mcp`. Infrastructure supplies one private migration function, including separate bootstrap and capacity commands.

**Needed before release.** [Aryan's handler PR #21](https://github.com/coursefit/coursefit/pull/21) supplies the MCP workspace member, lockfile and entry points. The [local real-key planning smoke](code-summary.md#pr-21-development-smoke-checkpoint) passed. PR #21 is approved and merged into master. Preserve both workstreams' state and audit entries during integration. Infrastructure NFR documents live under [infra](../infra/nfr-design/logical-components.md).

| Required entry point | Contract | SAM timeout |
|---|---|---|
| `coursefit_server.lambda_handler.handler(event, context) -> dict` | Lambda URL event to buffered HTTP response with statusCode, headers and serialized body | 75 s |
| `coursefit_server.jobs.roster_refresh_handler(event, context) -> dict` | Accept `{"term":"SP27"}` from Scheduler and manual invoke. Return a nonempty dictionary of numeric counts. Emit swap outcome separately. | 600 s |
| `coursefit_server.jobs.plan_cleanup_handler(event, context) -> dict` | Accept `{}`. Delete plans idle for 30 days and return `{"deleted": n}`. | 60 s |
| `coursefit_server.jobs.migrate_handler(event, context) -> dict` | Accept `{}`. Run U1 migrations and return `{"applied": [versions]}`, including an empty list when current. | 300 s |

- PR #21 review confirmed the timeouts above. Keep the 60-second end-to-end target, with a 55-second absolute monotonic deadline into U5. U5 reserves 3 seconds, leaving up to 52 seconds for model work.
- Confirm the [image import checks](../../../../infra/tests/test_image.py), real HTTP adapter, 256 KB body gate, Bearer authentication on every request, 12 tools, owner isolation, generic errors and S1–S10 through MCP. Use one warm loop and call U1 `begin_invocation()` before dispatch. Verify the I-U1-1 access-log allow-list with Saksham. Do not log credentials, bodies or student text.
- Read `COURSEFIT_DB_SECRET_ARN` on MCP, roster and cleanup. Migration uses `COURSEFIT_MIGRATOR_SECRET_ARN`. MCP also receives `COURSEFIT_OPENROUTER_SECRET_ARN`, `COURSEFIT_PRIMARY_MODEL` and `COURSEFIT_RULES_PATH=/var/task/rules/2026-27.yaml`. Set `COURSEFIT_FALLBACK_MODEL` only to enable a reviewed fallback model. Lambda supplies `AWS_REGION`. Raw keys and local database URLs stay out of Lambda configuration.

## Saksham Diwan · U1 and U7

**Ready.** [U7 admin](../../../../apps/admin-cli/src/coursefit_admin/lambda_handler.py) is on master through [PR #17](https://github.com/coursefit/coursefit/pull/17). Its private `coursefit_admin.lambda_handler.handler(event: object, context: object) -> dict[str, object]` uses the app secret, 60 seconds and no URL. The operator policy permits only admin and refresh invocation with MFA.

**Review.** Confirm the [DB handoff](../../u1-platform/nfr-requirements/database-handoff.md) exception. Single-AZ private PostgreSQL 17, no extensions, 20 GiB gp3, TCP 5432 from Lambda groups, verified TLS, seven-day backups and one reusable connection per environment. Runtime secrets contain host, port, dbname, username and password. Only bootstrap reads the master secret. Check I-U1-1 with Uday. After staging verify key operations within 15 s including cold start and async refresh acceptance within 5 s. Never share issued keys as evidence.

## Aryan Patel · U2 C5

**Ready.** [C5 refresher](../../../../packages/coursefit-cornell/src/coursefit_cornell/roster/refresher.py) implements a session-level advisory lock. PR #21 explicitly passes `AdvisoryLock(db)` on the job connection. Confirm overlapping calls return `already_running` without a second fetch, one Cornell request per second, the 600-second execution timeout and a failed swap preserving the last snapshot. Scheduler delivery and Lambda function-error retries are configured to zero. The roster Lambda expires async events after 900 seconds. Duplicate delivery remains possible.

## Sai Vamsi Allada · U4

**Model settings.** U8 selected `google/gemini-3.1-flash-lite` for `COURSEFIT_PRIMARY_MODEL`. Review a model ID with Sai if enabling fallback. PR #21 accepts either a plain key or a JSON object with an `api_key` field in the OpenRouter secret.

## Uday Tyagi · U8 relevance follow-up

Separate from deployment, review the [benchmark](../../../../benchmark/results/2026-12-15T06-15-04Z/report.md). Gemini finished S1, S2 and S7 within 60 seconds with zero hard violations but 0/7 expected hits. S1 and S7 interpretation checks failed. Compare expected IDs with eligibility and ranking, and explain the gap before making relevance claims. The report covers three scenarios, not desktop acceptance.

## Aditya Mahesh Chandak · U6 release

**Prepare privately.** Use short-lived AWS credentials in the intended account. Set `COURSEFIT_ACCOUNT`, `COURSEFIT_EMAIL`, `COURSEFIT_OPENROUTER_SECRET_ARN` and `COURSEFIT_PRIMARY_MODEL`. Verify the existing OpenRouter secret and credit eligibility. Confirm scoped deploy permissions in the [runbook](runbook.md), evaluation end date and the account-wide $25 gross monthly budget. Confirm the SNS subscription after controls are created.

**Release only after authorization.** Use us-east-1. Prefer reserved 10/1/1/1/1 with 114 initial slots. For the [temporary exception](../../plans/u6-demo-concurrency-proposal.md), explicitly set `COURSEFIT_CONCURRENCY=demo` on deploy, activate and verify. At 50 slots the private probe must find 55 free after deductions. Supervise sequential use, pause on pressure or capacity change and restore reservations privately. No hard per-function ceilings apply in demo mode.

Stage migration and SP27 first. Give operators `AWS_DEFAULT_REGION=us-east-1`, `COURSEFIT_ADMIN_FUNCTION` and `COURSEFIT_REFRESH_FUNCTION` from the stack. Confirm alerts and IAM isolation. Activate only after private checks. Record one full AWS acceptance pass on the chosen desktop client, then request Code Generation approval before team Build and Test. Teardown follows evaluation.
