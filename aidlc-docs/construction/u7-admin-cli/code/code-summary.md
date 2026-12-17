# U7 Admin CLI: Code Summary

**Owner**: Saksham Diwan. **Component**: C13. **App**: `apps/admin-cli`, distribution `coursefit-admin`, console script `coursefit-admin`.
**Plan**: `aidlc-docs/construction/plans/u7-admin-cli-code-generation-plan.md` (Steps 1–16).
**PRs**: PR 1, local mode (Steps 1–10): https://github.com/coursefit/coursefit/pull/16. PR 2, the admin Lambda and AWS mode (Steps 11–16): merged in PR #17.
**Status**: Code Generation complete (2026-12-16). AWS-mode `keys issue/list/revoke` verified on the live AWS deploy in [U6 Step 17](../../u6-mcp-server/code/code-summary.md#step-17-live-aws-verification).

## Implemented behavior

| Area | Implementation |
|---|---|
| `keys issue`, `revoke`, `list` (US-7.1) | `commands/keys.py`. The cores take U1's `Access`. Both modes print the same way: the key alone on stdout, everything else on stderr. Local mode runs the core in process. AWS mode invokes the admin Lambda, which runs the same core. |
| Admin Lambda (NFR A1 to A5, S1, S3, S4) | `lambda_handler.handler`: `AdminEvent` in, `AdminResponse` out (`events.py`, Pydantic, `extra="forbid"`). It builds the `Platform` once per instance, on the first invocation, and calls `begin_invocation()` each time. A bad event gets `invalid_input` before any database work. It never logs the event or the response. |
| AWS transport (NFR S2, R1 to R3, M3) | `transport.py`: `InProcessTransport` for tests and `Boto3Transport` for real use. `keys.issue` sends exactly one request (`total_max_attempts=1`). AWS errors map to `aws_unavailable`, `aws_access_denied` or `admin_unavailable`, naming the AWS code only. The SDK call runs in a daemon thread, so Ctrl-C returns at once. |
| `catalog scrape`, `check` (US-7.2, 7.3) | `commands/catalog.py` over C4. Saved HTML only: a URL is refused, and `catalog.cornell.edu` is never fetched. `check` uses C4's `check_rule_file`, the single LD-9 implementation, and is a CI step. |
| `roster inspect-fields`, `snapshot` (US-7.4) | `commands/roster.py` and `drift.py` over C5. Local snapshot: C5's refresher with the advisory lock, and a deadline of 2 to 15 minutes. AWS snapshot: one `Event` invoke of the refresh function, printing `started`, the request ID and the log group. |
| Run modes (FD CF-1 to CF-6, NFR A8) | `config.py`: environment only, exactly one mode. `mode_conflict` and `not_configured` name variables, never values. `sslmode=disable` only on loopback. The CLI never reads `COURSEFIT_DB_SECRET_ARN`. |
| Shared run flow | `cli.py` (`SafeArgumentParser`: usage errors never echo the typed value), `runner.py` (one place that catches exceptions; exit codes 0/1/2/3/4/130), `output.py` (the only terminal writer; ruff T20). |
| Changes in other units (all Saksham's) | U1: `Access.list_clients`, `ClientInfo` and `configure_metrics`. C4: `check_rule_file`. These are separate commits in PR 1, and Uday was asked to review the `Access` change. |

## Design decisions during generation

Each one is recorded in the U7 design documents (Rule 2) and logged in `audit.md`.

- **Step 2.** An unexpected exception is logged through U1's `error(exc=...)`: exception type and frames only. Usage errors scrub the echoed value.
- **Step 3.** U1 gained `configure_metrics(stream)`, so metric lines never mix with stdout.
- **Step 5.** C4 gained `check_rule_file`, the single LD-9 implementation.
- **Step 6.** The reset warning wording was corrected: dropping from 3 to 2 verified rules still passes.
- **Step 8.** The drift read set comes from C5's `Raw*` models. Two real section keys are missing from `field-mapping.md`; that is raised with Aryan.
- **Step 11.**
  - Added `invalid_input` (exit 2) for an event the handler refuses.
  - The issued key is a pydantic `SecretStr`, shown only in the JSON payload.
  - The `Platform` is built on the first invocation, not at import.
- **Step 12.**
  - **NFR S2 corrected.** botocore's `max_attempts=1` allows one *retry*. `total_max_attempts=1` is the setting that means no retry, and a test against a local endpoint proves it sends one request, even with `AWS_MAX_ATTEMPTS=2` in the environment.
  - Read timeout 75 s, longer than the function's 1-minute timeout.
  - The refresh start is never retried either.
  - boto3 reads the region from `AWS_DEFAULT_REGION`, not `AWS_REGION`.
  - The log group comes from the function name, so an ARN's account ID is never printed.
- **Step 13.**
  - Either AWS variable selects AWS mode.
  - A handler code this CLI doesn't know becomes `internal`.
  - A wrong result kind becomes `admin_unavailable`.
  - Ctrl-C during `keys issue` prints the R2 hint.

## Verification (Step 15, branch `u7-admin-cli-aws`)

| Check | Result |
|---|---|
| `uv lock --check` (uv 0.11.32), `uv sync --locked --all-packages` | OK. Part B adds no dependency. |
| Ruff lint and format | Passed (173 files) |
| Strict mypy, U0–U4 and U7, fresh cache | No issues in 170 source files |
| Whole workspace, `HYPOTHESIS_PROFILE=ci`, `CI=1`, Postgres 17 | **830 passed**, 0 failed |
| U7 tests | 126 in total: runner, keys, catalog and roster from Part A (57); handler 17; properties 2; transport 31; AWS mode 19 |
| `pip-audit --skip-editable` | No known vulnerabilities |
| `catalog check rules/2026-27.yaml` (the CI step) | `ok` |
| P1 `catalog check` (≤ 1 s) | 0.44 s |
| P2 `catalog scrape` of one page (≤ 5 s) | 0.46 to 0.50 s. The rescrape is byte-identical. |
| P3 `keys *`, local (≤ 5 s) | 0.32 to 0.36 s |
| P4 `inspect-fields` (≈ 1 s per subject) | 2.60 s for 3 subjects, live |
| Live local `roster snapshot` (Step 10) | Swapped. 174 requests in 174.2 s, 4,607 courses, 14 classes skipped as `invalid_model` |
| AWS mode on the live deploy (U6 Step 17) | `keys issue/list/revoke` succeeded; `key_issued`/`key_revoked` logged with zero key material; non-admin roles `implicitDeny` on `Admin` invoke. P3/P5 latency was not separately timed. |

No test calls AWS or `catalog.cornell.edu`. AWS is covered by the in-process handler, botocore's `Stubber`, fake clients and a local HTTP endpoint. Catalog tests use the committed saved pages and fixture rule files. The only live calls were the manual roster runs against the public Class Roster API, at 1 request per second.

## Notes for U6 (Uday: handler wiring; Aditya: infrastructure)

- **Admin function.**
  - Entry point `coursefit_admin.lambda_handler.handler`, in the existing workspace bundle.
  - Environment: `COURSEFIT_DB_SECRET_ARN` (the **app** secret) and the region.
  - Settings, per NFR A1 to A5: same VPC and security group as the other Lambdas, reserved concurrency 1, 1-minute timeout, no Function URL, 90-day log retention.
- **Contract.**
  - Event: `{"command": "keys.issue", "label"}`, `{"command": "keys.revoke", "client_id"}` or `{"command": "keys.list"}`.
  - Response: `{"ok": true, "result"}` or `{"ok": false, "error": {"code", "message"}}`.
  - The event and response must never be logged by any wrapper, because the response holds the new key.
- **Refresh function.** The CLI sends `{"term": "SP27"}` as an `Event` invoke. `roster_refresh_handler` must accept it alongside its schedule event, and keep its async retries at 0.
- **Operator access** (NFR S5). Each operator has their own identity with MFA or SSO. One policy allows only `lambda:InvokeFunction` on the admin function and the refresh function. The exact requirement is in `apps/admin-cli/README.md`.

## Open items

| Item | Owner | Status |
|---|---|---|
| Create the `coursefit-admin` function (A1 to A5) and the operator policy with MFA identities (S5) | Aditya | Open, to confirm. It resolves `database-handoff.md` open item A. |
| `roster_refresh_handler` accepts `{"term": "SP27"}`; 0 async retries | Uday, Aditya | Open, to confirm |
| Measure P3 (≤ 15 s, including a cold start) and P5 (≤ 5 s) in AWS mode | Saksham | Functional check done in U6 Step 17; latency not timed (open, non-blocking) |
| `field-mapping.md` lacks `exploreCriteriaIds` and `instrModeDescrshort`; 14 live classes are skipped as `invalid_model` | Aryan | Raised in PR #16 |
| Review of the `Access.list_clients` protocol addition | Uday | Requested in PR #16 |
| Tick US-7.1's four criteria (Rule 1 answer B, 2026-12-14) | Saksham | Done 2026-12-16, after the AWS-mode test in U6 Step 17 |
| Open PR 2 (rebase `u7-admin-cli-aws` onto master) | Saksham | Done: merged as PR #17 |

## Extension compliance

**Security Baseline**

| Rule | Status | Evidence in code |
|---|---|---|
| SECURITY-03 (no sensitive data in logs) | Compliant | The handler never logs the event or response. A Postgres-backed test shows the key and label absent from every log line (`test_admin_handler.py`). |
| SECURITY-05 (input validation) | Compliant | `AdminEvent` uses `extra="forbid"` plus the label and UUID rules. E21 and 11 invalid-event cases reach no database. The argparse types are checked before any connection. |
| SECURITY-06 (least privilege) | Compliant | Both modes use the `coursefit_app` role. The operator policy is invoke-only on two functions (README requirement for Aditya). |
| SECURITY-07 (network exposure) | Compliant | The laptop never connects to RDS in AWS mode. There is no Function URL. |
| SECURITY-10 (dependencies) | Compliant | No new runtime dependency. Locked, and pip-audit is clean. |
| SECURITY-12 (secrets) | Compliant | No option takes a secret. The CLI never reads the secret ARN. Tests use placeholders and random passwords. |
| SECURITY-14 (audit and monitoring) | Compliant | U1's `key_issued` and `key_revoked` events (client ID only) are logged in the admin function. Retention is Aditya's 90 days. |
| SECURITY-15 (fail closed, safe errors) | Compliant | Every failure is one safe line. Unknown codes become `internal`. AWS messages are codes only, with tests showing no account ID, ARN or exception text. |
| Others (HTTP headers, web authentication, IaC scanning) | N/A | U7 has no web endpoint, and its IaC is U6's. |

**PBT**

| Rule | Status |
|---|---|
| PBT-02 (round trip) | Compliant: `test_admin_properties.py` (event and response through JSON, key shown only in the payload) |
| PBT-03, PBT-07 (invariants, oracle) | Compliant: the key-output invariant, the `catalog check` oracle and the drift invariants (Part A) |
| PBT-08, PBT-09 | Compliant: the shared Hypothesis `ci` and `dev` profiles, with seeds printed on failure |
