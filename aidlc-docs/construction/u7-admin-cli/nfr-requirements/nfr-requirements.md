# U7 Admin CLI: NFR Requirements

IDs use the prefix `U7-NFR-`. "Q" numbers refer to `aidlc-docs/construction/plans/u7-admin-cli-nfr-requirements-plan.md`, where all nine answers are A. "FD" rules are in `../functional-design/business-rules.md`. U7 is an operator tool that a few teammates use a few times. Load and scalability requirements are therefore N/A, except for the admin Lambda's concurrency (§1).

## 1. AWS-mode access path (Q1, Q2, Q3): handoff open item A

`coursefit-admin` never connects to the AWS database from a laptop. RDS stays private, as handoff §6 requires.

| ID | Requirement | Source |
|---|---|---|
| U7-NFR-A1 | **Admin Lambda.** In AWS mode, `keys issue`, `keys revoke` and `keys list` run inside a new Lambda function, `coursefit-admin`. Its handler, `coursefit_admin.lambda_handler.handler`, is U7 code shipped in the existing workspace bundle. The CLI calls it with `lambda:InvokeFunction`, using the `RequestResponse` invocation type. | Q1 A |
| U7-NFR-A2 | The admin function runs in the **same VPC, private subnets and Lambda security group** as the job Lambdas. The RDS security group needs no change. It reaches Secrets Manager the same way the jobs do. It needs no route to Cornell or OpenRouter. | Q1 A, handoff §6 |
| U7-NFR-A3 | The admin function has **reserved concurrency 1** and a **1-minute timeout**. That brings the app's maximum connection count to 14, plus local operator use, which is well within `db.t4g.micro`. | Q1 A, handoff §1 |
| U7-NFR-A4 | **No Function URL, no API Gateway, and no resource policy for other accounts.** IAM `lambda:InvokeFunction` is the only way to call it. | Q1 A, Q4 A, SECURITY-07 |
| U7-NFR-A5 | **Role: `coursefit_app`** (U1 `request` profile), read from `COURSEFIT_DB_SECRET_ARN` in the function's environment, like the other Lambdas. The admin function can't read the migrator or master secret. | Q2 A, U1-NFR-S4, S5 |
| U7-NFR-A6 | In AWS mode, **`roster snapshot` invokes the existing roster-refresh Lambda asynchronously** (`Event` invocation type). The CLI prints the request ID and the job's log group, and exits 0 once AWS accepts the invocation (HTTP 202). The `RefreshReport` and the outcome appear in the job's log. The refresh Lambda keeps its own settings (C5 summary: 10-minute timeout, 0 retries, reserved concurrency 1, advisory lock). | Q3 A |
| U7-NFR-A7 | **Local mode is unchanged** (FD Q3): `COURSEFIT_DB_HOST`, `_PORT`, `_NAME`, `_USER` and `_PASSWORD`, against a local Postgres, with the FD's full exit codes, including 4 for `already_running`. | FD Q3, Q3 A |
| U7-NFR-A8 | **Mode selection.** AWS mode is `COURSEFIT_ADMIN_FUNCTION` (the function name or ARN), plus `COURSEFIT_REFRESH_FUNCTION` for `roster snapshot`, plus the standard AWS region and profile variables. Local mode is the `COURSEFIT_DB_*` variables. Setting both, or neither, exits 3 (FD CF-2, revised). **The CLI never reads `COURSEFIT_DB_SECRET_ARN`.** Only the Lambdas do. | Q1 A |

## 2. Security

| ID | Requirement | Source |
|---|---|---|
| U7-NFR-S1 | **The key path.** The plaintext key exists in exactly three places, all transient: the admin Lambda's memory, the invoke response (TLS, inside the AWS SDK), and the CLI's stdout. The handler never logs the event or the response. U1's `key_issued` event logs the client ID only. | FD KEY-1, U1-NFR-S7, S8, SECURITY-03 |
| U7-NFR-S2 | **No SDK retry on `keys.issue`.** The admin invoke for `keys issue` uses a client with retries off: botocore `retries={"total_max_attempts": 1}`. A retried invoke could create a second client whose key nobody receives. `keys revoke` and `keys list` are idempotent, so they keep the SDK's default retries. *(Corrected 2026-12-14 in Code Generation Step 12, Rule 2. The earlier text said `max_attempts=1`, but botocore counts `max_attempts` as retries after the first attempt, so that setting allows one retry. `total_max_attempts` counts the first attempt, so `1` means no retry. An explicit client `Config` also overrides `AWS_MAX_ATTEMPTS` in the operator's environment. The admin clients use `read_timeout=75` s and `connect_timeout=10` s, so the CLI waits past the admin function's 1-minute timeout and does not give up while the function may still be running.)* | Q1 A |
| U7-NFR-S3 | **The admin event is validated** in the handler with a Pydantic model (`extra="forbid"`; the `command` is one of `keys.issue`, `keys.revoke`, `keys.list`; label and UUID rules as in FD KEY-3 and KEY-4). Unknown input is rejected with `invalid_input` before any database work. | SECURITY-05 |
| U7-NFR-S4 | **The handler's response** is `{"ok": true, "result": ...}` or `{"ok": false, "error": {"code", "message"}}`, with messages from the FD's safe error table (§7). It contains no stack trace and no library text. An unexpected exception returns `internal`. It is logged at ERROR with U1's `exception_type` and `exception_frames` only (BR-U7-ER-2, as changed in Code Generation Step 2). | FD ER-1, ER-2, SECURITY-15 |
| U7-NFR-S5 | **Operator access.** Each teammate uses their own AWS identity (IAM Identity Center or an IAM user) with **MFA**. One managed policy grants `lambda:InvokeFunction` on the admin function and the roster-refresh function only. There are no shared operator credentials, and no access keys in the repository or in `.env` files. | Q4 A, SECURITY-06, SECURITY-12 |
| U7-NFR-S6 | **Audit trail.** Key events are recorded by the admin function's log lines (`key_issued` and `key_revoked` with the client ID, under U1's redaction) and kept for at least 90 days (NFR-2.7). They can be correlated with CloudTrail. | Q4 A, SECURITY-14 |
| U7-NFR-S7 | **No secrets on the command line or in the repository.** No option takes a key, password, connection string or secret ARN. Tests use fakes (a stubbed Lambda client, `FakeAccess`, respx) and the disposable Postgres. | FD CF-1, CF-5, KEY-6, SECURITY-12 |
| U7-NFR-S8 | **Dependencies**: U7 adds no runtime dependency beyond the workspace and boto3, which is already pinned by U1. They are locked in `uv.lock` and scanned by pip-audit. | Q5 A, SECURITY-10 |
| U7-NFR-S9 | `catalog scrape` never makes a network request. `roster inspect-fields` calls only `classes.cornell.edu`, through C5's `RosterClient` (at most 1 request per second, caps, generic User-Agent). | FD SC-1, RS-2, FR-7.4 |

## 3. Reliability

| ID | Requirement | Source |
|---|---|---|
| U7-NFR-R1 | Exit codes as in FD §6. AWS-mode additions: AWS credentials missing or expired, access denied, function not found, or throttling are **exit 3** (`aws_unavailable` or `aws_access_denied`). A handler `{"ok": false}` maps to the FD code and exit status for that error. A Lambda `FunctionError` or a timeout is **exit 3** (`admin_unavailable`). | FD Q11, Q1 A |
| U7-NFR-R2 | **An uncertain `keys issue`.** If the invoke fails after it may have run (timeout or `FunctionError`), the CLI says so: "the key may have been created but was not received; run `keys list` and revoke any unknown client". It does not retry (S2). | Q1 A |
| U7-NFR-R3 | **Interruption** (Ctrl-C) exits 130. Local database work rolls back (FD ER-4). In AWS mode, a request already sent runs to completion in Lambda. The same R2 message is printed for `keys issue`. | FD ER-4 |
| U7-NFR-R4 | **One refresh at a time** in both modes: the advisory lock (C5) and the refresh Lambda's reserved concurrency 1. Cornell sees at most 1 request per second in total. | FD RS-6, FR-7.4 |

### Code Generation Step 12 decisions (2026-12-14, Rule 2)

These refine A6, A8, R1 and R3 without changing what they require. The code is in `coursefit_admin.transport`.

- **R1, the error map.** An invoke that was rejected before it ran becomes `aws_unavailable` or `aws_access_denied`, with the AWS error code as the only message. That covers:
  - missing or expired credentials;
  - access denied;
  - function not found;
  - throttling;
  - an endpoint that can't be reached, or a connect timeout.

  An invoke that was sent but gave no usable answer may have run, so it becomes `admin_unavailable`. That covers:
  - a read timeout or a dropped connection;
  - any 5xx from Lambda, such as `ServiceException` or the ENI and KMS start-up errors;
  - a `FunctionError`;
  - a response that doesn't parse as `AdminResponse`.

  `NoRegionError` and `ProfileNotFound` become `not_configured`, naming the variable. An AWS error code that isn't shaped like one prints as `Unknown`. The exception text is never used, because it can hold the caller's ARN and account ID.
- **A6, no retry for the refresh start either.** The `Event` invoke of the refresh function also uses `total_max_attempts=1`. An accepted invoke that the SDK retried would queue a second full refresh against Cornell's API (about 174 requests). The CLI prints `started` only on HTTP 202. The log group is `/aws/lambda/<name>`, taken from the function's name. An ARN's account ID is never printed.
- **A8, the region variable.** boto3 reads `AWS_DEFAULT_REGION`, or the region of the selected `AWS_PROFILE`. It does not read `AWS_REGION`. The README and the `not_configured` message name `AWS_DEFAULT_REGION`.
- **R3, Ctrl-C.** The SDK call runs in a daemon thread, so Ctrl-C stops the CLI at once. With `asyncio.to_thread`, the exit would wait up to the 75 s read timeout. A request already sent still completes in Lambda. For `keys issue` the R2 hint is printed.
- **The event the refresh function receives.** `{"term": "SP27"}`, as FD business-logic-model §4 states. U6's `roster_refresh_handler` (C12, Uday) must accept it alongside its scheduled event. This is added to §7 as an item to confirm.

## 4. Performance (Q7 A): measured once, recorded, not timed in CI

| ID | Command | Target |
|---|---|---|
| U7-NFR-P1 | `catalog check` on `rules/2026-27.yaml` | ≤ 1 s (C4's load target is 100 ms) |
| U7-NFR-P2 | `catalog scrape` of one saved page | ≤ 5 s |
| U7-NFR-P3 | `keys *` | ≤ 5 s local; ≤ 15 s in AWS mode, including an admin Lambda cold start |
| U7-NFR-P4 | `roster inspect-fields` | about 1 s per subject (set by the rate limit) |
| U7-NFR-P5 | `roster snapshot` | Local: bounded by `--deadline-minutes` (default 10). AWS: returns within 5 s of the async invoke being accepted. |

The results are recorded in the U7 code summary.

## 5. Usability (Q6, Q8)

| ID | Requirement | Source |
|---|---|---|
| U7-NFR-U1 | Run from a repository checkout: `uv run --package coursefit-admin coursefit-admin <command>`. It is not published, and there is no separate install. | Q6 A |
| U7-NFR-U2 | Human-readable text only, stable and sorted (FD OUT-3, OUT-4). There is no `--json`. | Q8 A |
| U7-NFR-U3 | `--help` on every command lists its arguments, and the environment variables the command reads (names only). The app README documents both modes with placeholder values. | Q6 A |

## 6. Maintainability and testability (Q9)

| ID | Requirement | Source |
|---|---|---|
| U7-NFR-M1 | CI gates as for U0 to U3: `ruff check`, `ruff format --check`, strict `mypy` (with `apps/admin-cli` added to the CI mypy paths), `pytest` with `HYPOTHESIS_PROFILE=ci`, and `pip-audit`. There is no coverage threshold. | Q9 A |
| U7-NFR-M2 | CI runs `coursefit-admin catalog check rules/2026-27.yaml` as its own step. | FD CK-5 |
| U7-NFR-M3 | Every command and the admin handler are tested without AWS. The Lambda client is a stub behind a small `AdminTransport` seam with two implementations: in-process, which calls the handler directly, and boto3. The CLI's AWS-mode tests exercise the full request and response through the in-process transport. | Q1 A, Q9 A |
| U7-NFR-M4 | The Postgres tests (`keys list`, local-mode keys and snapshot) use the existing disposable Postgres 17 fixture. | Q9 A |
| U7-NFR-M5 | The PBT properties in FD §8 use the shared Hypothesis profiles (PBT-08, PBT-09). | FD §8 |

## 7. Cross-owner items

| Item | Owner | Status |
|---|---|---|
| Create the `coursefit-admin` function per A1 to A5 (same bundle, VPC, security group, app secret, concurrency 1, 1-minute timeout, no Function URL, 90-day logs) | Aditya | **Open: to confirm.** Recorded as resolving open item A in `database-handoff.md` |
| The operator IAM policy and MFA identities (S5) | Aditya | **Open: to confirm** |
| The bundle entry point `coursefit_admin.lambda_handler.handler`, alongside the U6 handlers | Uday and Aditya (bundle), Saksham (handler) | **Open: to confirm** |
| The roster-refresh Lambda: 0 async retries, so an operator invoke never refreshes twice (A6) | Aditya | Already in the C5 notes for U6; reconfirm |
| `roster_refresh_handler` accepts the operator's event `{"term": "SP27"}` as well as its EventBridge schedule event (A6; added in Code Generation Step 12) | Uday | **Open: to confirm** |

## Security Baseline compliance (NFR Requirements stage)

| Rule | Status | Where |
|---|---|---|
| SECURITY-03 (no sensitive data in logs) | Compliant | S1, S4 |
| SECURITY-05 (input validation) | Compliant | S3; FD validation rules |
| SECURITY-06 (least privilege) | Compliant | A5 (`coursefit_app`), S5 (invoke-only policy) |
| SECURITY-07 (network exposure) | Compliant | A2, A4: RDS stays private; no public endpoint |
| SECURITY-10 (dependencies) | Compliant | S8 |
| SECURITY-12 (secrets) | Compliant | A8, S5, S7 |
| SECURITY-14 (audit and monitoring) | Compliant | S6 |
| SECURITY-15 (fail closed, safe errors) | Compliant | S4, R1, R2 |
| Other SECURITY rules (HTTP headers, user authentication of a web app, IaC scanning) | N/A | U7 has no web endpoint. Its IaC is Aditya's (U6 ID stage). |

## PBT compliance

| Rule | Status |
|---|---|
| PBT-02 (round trip) | Applies to the admin event and response models: parse(dump(x)) == x. Added as a property. |
| PBT-03, 07, 08, 09 | As in FD §8 |
