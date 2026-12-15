# coursefit-admin (U7 Admin CLI)

Operator commands for CourseFit: API keys, catalog rules and SP27 roster data. Run them from a repository checkout:

```sh
uv run coursefit-admin --help
uv run coursefit-admin keys issue --label alice
```

Design: `aidlc-docs/construction/u7-admin-cli/`. Owner: Saksham Diwan.

## Modes

Only `keys *` and `roster snapshot` need a mode. The `catalog` commands and `roster inspect-fields` ignore these variables. The mode is set **only** through environment variables: no option takes a host, password or function name, so none of them ends up in shell history. Set exactly one mode. Setting both, or neither, exits 3 and names the variables, never their values.

**AWS mode.** Your laptop never connects to the database. `keys` commands invoke the admin Lambda, which runs the same code inside the VPC. `roster snapshot` starts the refresh Lambda.

```sh
export COURSEFIT_ADMIN_FUNCTION=coursefit-admin               # keys *: the function name or ARN
export COURSEFIT_REFRESH_FUNCTION=coursefit-roster-refresh    # roster snapshot
export AWS_PROFILE=<your-own-profile>                         # your own identity, with MFA or SSO
export AWS_DEFAULT_REGION=<region>                            # boto3 reads this; it ignores AWS_REGION
aws sso login --profile <your-own-profile>                    # if your profile uses IAM Identity Center
```

**Local mode.** A Postgres you can reach directly, such as Docker on your laptop. It connects as the app role (`coursefit_app`).

```sh
export COURSEFIT_DB_HOST=localhost       # sslmode=disable only for localhost, 127.0.0.1 or ::1; any other host uses verify-full
export COURSEFIT_DB_PORT=5432            # optional, default 5432
export COURSEFIT_DB_NAME=coursefit       # optional, default coursefit
export COURSEFIT_DB_USER=coursefit_app
export COURSEFIT_DB_PASSWORD=<placeholder>
```

The CLI never reads `COURSEFIT_DB_SECRET_ARN`; only the Lambdas do. Don't put real values in a committed file: keep them in your shell or an untracked `.env`.

## Commands

The result goes to stdout and nothing else, so it can be piped. Notes, warnings and errors go to stderr. `--verbose` (before the command) adds INFO logs and metric lines on stderr.

### keys

| Command | stdout | Notes |
|---|---|---|
| `keys issue --label <name>` | the key, alone, once | stderr gets the client ID, label, creation time and "shown once". The label is 1 to 64 characters with no control characters. For a label starting with `-`, write `--label=-name`. |
| `keys revoke --client <uuid>` | `revoked <uuid>` | Safe to repeat. Unknown client: exit 1. |
| `keys list` | tab-separated `client_id label created_at revoked_at` | Oldest first. `-` means not revoked. Never shows a key or its hash. |

```sh
uv run coursefit-admin keys issue --label alice | pbcopy    # copy the key without showing it
uv run coursefit-admin keys list
uv run coursefit-admin keys revoke --client 00000000-0000-0000-0000-000000000000
```

**If `keys issue` fails with `admin_unavailable`** (AWS mode), the request may have run without the key reaching you. The CLI never retries it, because a retry could create a second key that nobody receives. Run `keys list`, then revoke any client you don't recognize, and issue again.

### catalog

The scraper reads pages **saved from a browser only**. It never fetches `catalog.cornell.edu`, and it refuses a URL given as `--html`.

| Command | What it does |
|---|---|
| `catalog scrape --program is-ba\|business-minor --html <saved.html> [--rules rules/2026-27.yaml]` | Merges the saved page into the rule file. Changed rules become `unverified`, with a warning for each verified rule that was reset. The file is unchanged if the scrape fails. |
| `catalog check [rules/2026-27.yaml]` | Validates the file, and that each program has 2 to 3 verified rules. CI runs it on every push. |

To save a page: open it in a browser and use **Save Page As → Web Page, HTML Only**. Review the diff of `rules/2026-27.yaml`, and mark rules `verified` only in a reviewed pull request.

### roster

| Command | What it does |
|---|---|
| `roster inspect-fields --term SP27 [--subject CODE]...` | Compares live Class Roster fields with the recorded mapping. The default subjects are INFO, CS and STSCI, at most 10, at 1 request per second. It writes nothing. Exits 1 if the fields drifted. |
| `roster snapshot --term SP27 [--deadline-minutes 2..15]` | **Local:** runs the refresh here (about 3 minutes, 174 requests) and prints the refresh report. **AWS:** starts the refresh Lambda and prints `started`, `request_id: …` and `log_group: /aws/lambda/…`. The outcome is in that log group. `--deadline-minutes` is local only. |

## Exit codes and errors

Every failure is one line on stderr, `error: <code>: <message>`. A message names variables, paths, IDs or AWS error codes only, never a value, secret or ARN.

| Exit | Meaning | Codes |
|---|---|---|
| 0 | Success | |
| 1 | The operation ran and failed | `not_found`, `rule_file_invalid`, `not_a_catalog_page`, `catalog_year_mismatch`, `scrape_conflict`, `internal`; also drift found, or a refresh that failed and kept the previous snapshot |
| 2 | Usage | `usage`, `invalid_label`, `html_must_be_a_saved_file`, `invalid_input` |
| 3 | Configuration or environment | `not_configured`, `mode_conflict`, `db_unavailable`, `file_not_found`, `file_unreadable`, `roster_unavailable`, `aws_unavailable`, `aws_access_denied`, `admin_unavailable` |
| 4 | Another refresh holds the lock (local `roster snapshot`) | `already_running` |
| 130 | Interrupted (Ctrl-C) | `interrupted` |

In AWS mode:
- `aws_unavailable` covers missing or expired credentials (run `aws sso login`), a function that doesn't exist, and throttling. The message is the AWS error code, for example `ExpiredTokenException`.
- `aws_access_denied` means your identity can't invoke the function.
- `admin_unavailable` means the Lambda failed, timed out or gave an unreadable answer, so the request may have run.

## For U6 (deploying the admin Lambda)

- **Handler:** `coursefit_admin.lambda_handler.handler`, shipped in the existing workspace bundle.
  - Its environment is `COURSEFIT_DB_SECRET_ARN` (the **app** secret) and the region, as for the other Lambdas.
  - It builds U1's `Platform` on the first invocation.
- **Event in:** `{"command": "keys.issue", "label": "..."}`, `{"command": "keys.revoke", "client_id": "<uuid>"}` or `{"command": "keys.list"}`.
- **Response out:** `{"ok": true, "result": ...}` or `{"ok": false, "error": {"code", "message"}}`.
- **Logging:** the event and response are never logged, because the response holds the new key.
- **Function settings** (NFR A1 to A5): same VPC and security group as the other Lambdas, reserved concurrency 1, 1-minute timeout, no Function URL, 90-day log retention.
- **Refresh function:** `roster snapshot` sends `{"term": "SP27"}` as an `Event` invoke, which `roster_refresh_handler` must accept. Keep its async retries at 0.

**Operator IAM permission** (a requirement for Aditya's infrastructure, NFR S5; not IaC):
- Each operator uses their own identity, through IAM Identity Center or an IAM user with MFA. No credentials are shared, and no access keys are kept in the repository or in `.env` files.
- One managed policy allows **only** `lambda:InvokeFunction`, on exactly two resources:
  - `arn:aws:lambda:<region>:<account-id>:function:coursefit-admin`
  - `arn:aws:lambda:<region>:<account-id>:function:<roster-refresh-function>`
- There is no database, Secrets Manager or other Lambda permission.

## Tests

```sh
uv run pytest apps/admin-cli     # Docker is needed for the Postgres tests; without it they are skipped locally and fail in CI
```

Tests never call AWS or Cornell. They use the handler in-process, botocore's `Stubber`, a local HTTP endpoint, recorded roster responses and fixture rule files.
