# U7 Admin CLI: Business Rules

Rule IDs use the prefix `BR-U7-`. "Q" numbers refer to `aidlc-docs/construction/plans/u7-admin-cli-functional-design-plan.md`. U7 adds no rules to the data it wraps. The rules of U1 (BR-KEY-*), C4 (BR-C4-*) and C5 (BR-C5-*) still apply and are not restated here.

## Output (OUT)
- **BR-U7-OUT-1**: stdout carries only the command's result. Log lines and errors go to stderr. Metric lines are discarded (`configure_metrics(None)`), or with `--verbose` sent to stderr. Q4 depends on this rule, and so does piping any command's output.
- **BR-U7-OUT-2**: Output contains only IDs, labels, counts, codes, timestamps, subject codes, rule IDs, course keys, file paths the operator typed, and API field names. It never contains course text (titles, descriptions, prerequisite text), a key hash, a database host or user, or exception text from a library (SECURITY-03, SECURITY-15).
- **BR-U7-OUT-3**: Timestamps are printed in UTC, ISO 8601, to the second.
- **BR-U7-OUT-4**: Lists are sorted (rule IDs alphabetically; clients by `created_at`, then ID), so output is the same for the same state.

## Keys (KEY), US-7.1
- **BR-U7-KEY-1** (Q4): `keys issue` writes the plaintext key to stdout **once**, on its own line, and nowhere else: not in stderr, not in logs, not in a file, and not in any error message. The value is read from `IssuedKey.api_key.get_secret_value()` only at the moment of printing.
- **BR-U7-KEY-2** (Q4): The client ID, label, creation time and the "shown once" warning go to stderr, so the ID stays visible when stdout is piped.
- **BR-U7-KEY-3**: The label is checked with U1's `clean_label` before connecting. An invalid label is a usage error (exit 2), and nothing is written to the database.
- **BR-U7-KEY-4**: `keys revoke --client` must be a UUID (otherwise exit 2). U1's `NotFound` gives `not_found`, exit 1. Revoking an already revoked client succeeds (U1 BR-KEY-6), so the command is safe to repeat. There is no confirmation prompt: revoking is idempotent and scriptable, and a wrongly revoked classmate gets a new key.
- **BR-U7-KEY-5** (Q5): `keys list` shows every client, revoked ones included, with `revoked_at`. It never selects or prints `key_hash`.
- **BR-U7-KEY-6**: No key command takes a key as an argument, so a key never enters shell history from U7.

## Configuration (CF), Q3 (revised 2026-12-14 by NFR Q1 to Q3)
- **BR-U7-CF-1**: The run mode comes only from the environment variables in domain-entities §2. No command-line option takes a host, user, password, connection string, secret ARN or function name.
- **BR-U7-CF-2**: Exactly one mode may be set. `COURSEFIT_ADMIN_FUNCTION` (AWS) together with any `COURSEFIT_DB_HOST`/`_USER`/`_PASSWORD` (local) is `mode_conflict`. Neither is `not_configured`. These cases are also `not_configured`, naming the missing variable:
  - a local mode missing `HOST`, `USER` or `PASSWORD`;
  - an AWS-mode `roster snapshot` without `COURSEFIT_REFRESH_FUNCTION`.

  All of these exit 3. The CLI never reads `COURSEFIT_DB_SECRET_ARN`; only the Lambdas do.

  *Code Generation Step 13 (Rule 2):* either AWS variable (`COURSEFIT_ADMIN_FUNCTION` or `COURSEFIT_REFRESH_FUNCTION`) selects AWS mode. An operator who set only the refresh function is told `set COURSEFIT_ADMIN_FUNCTION` for `keys`, instead of being sent to local mode. The messages are:
  - conflict: `<AWS variables set> (AWS) and <local variables set> (local) are both set; unset one mode`;
  - neither mode: `set <COURSEFIT_ADMIN_FUNCTION or COURSEFIT_REFRESH_FUNCTION> (AWS) or COURSEFIT_DB_HOST, COURSEFIT_DB_USER, COURSEFIT_DB_PASSWORD (local)`.

  Only variable names are printed. `AWS_PROFILE` and the region are read by boto3 and never echoed.
- **BR-U7-CF-6** (NFR Q1 A): In AWS mode, the CLI never connects to the database. The `keys` commands run the same command body inside the admin Lambda, and the CLI prints the returned result exactly as local mode would. The output rules (OUT, KEY) are the same in both modes.
- **BR-U7-CF-3**: Local mode uses `sslmode=disable` only for `localhost`, `127.0.0.1` or `::1`. Any other host uses `verify-full`. A remote database is never reached unencrypted.
- **BR-U7-CF-4**: Configuration is read only by commands that need the database (`keys *`, `roster snapshot`). The `catalog` commands and `roster inspect-fields` run with no database variables set (Q2).
- **BR-U7-CF-5**: The repository holds no credentials. Tests use `FakeAccess`, `StaticCredentials` with the disposable Postgres fixture, and `respx`. Documentation examples use placeholder values only.

## Catalog scrape (SC), US-7.2, Q8
- **BR-U7-SC-1**: `--html` must name a local file. A value that starts with `http://` or `https://` (any case) is refused with `html_must_be_a_saved_file` (exit 2). The command never fetches catalog.cornell.edu. C4's `scrape_into_file` reads the file (at most 5 MiB, strict UTF-8).
- **BR-U7-SC-2**: Before scraping, the command records which rules in the existing rule file are `verified` (if the file exists). After a successful merge it warns on stderr about every rule in `MergeReport.reset_to_unverified` that was verified before: "verified rule <id> reset to unverified; its page section changed; re-verify it (`catalog check` fails if a program has fewer than 2 verified rules)". *(Wording corrected in Code Generation Step 6: one reset doesn't always fail the check. Dropping from 3 to 2 verified rules still passes.)*
- **BR-U7-SC-3**: A successful merge exits 0 even when it reset verified rules. `catalog check` is the single gate (Q8).
- **BR-U7-SC-4**: When the scrape fails, the rule file is left unchanged (C4 writes it atomically, only after the whole merge succeeds).

## Catalog check (CK), US-7.3, Q6, Q7
- **BR-U7-CK-1**: The check fails (exit 1) when the file doesn't load: any `RuleFileError`, which covers the schema, the verified-requires-`verification` rule (BR-C4-LD-6), `source_url` under its program's page (`url_outside_program`), and every other load rule.
- **BR-U7-CK-2**: The check fails (exit 1) when any listed program has fewer than 2 or more than 3 verified rules (BR-C4-LD-9), as computed by C4's `check_rule_file`. This is the one implementation. The C4 test and the CLI both call it.
- **BR-U7-CK-3**: Unverified rules never fail the check. They are counted and printed, because they are expected (FR-7.2) and are ignored when the service loads.
- **BR-U7-CK-4**: The verified rules **are** the demo set (Q6). There is no second list of demo rule IDs.
- **BR-U7-CK-5** (Q7): The command's tests use fixture rule files only. CI runs `coursefit-admin catalog check rules/2026-27.yaml` as its own step on every PR. It must pass on the current file (6 verified rules: 3 IS BA, 3 Business minor).

## Roster (RS), US-7.4, Q9, Q10
- **BR-U7-RS-1**: `--term` accepts only `SP27` (U0 `Term`).
- **BR-U7-RS-2** (Q9): `inspect-fields` takes 1 to 10 subjects, each 2 to 8 uppercase letters (U0 BR-CO-6), with duplicates removed. It makes one `search_classes` request per subject through `RosterClient`, which keeps C5's limit of 1 request per second (FR-7.4), its retries and its size caps. It writes nothing: no database and no files.
- **BR-U7-RS-3** (Q9): `inspect-fields` exits 1 if any class was skipped (`bad_raw` or any mapping `SkipReason`), or if any key in the read set was missing at its level. New keys are printed for information and never change the exit code.
- **BR-U7-RS-4** (Q10; AWS mode revised by NFR Q3 A): in AWS mode, `snapshot` invokes the roster-refresh Lambda asynchronously, prints `started`, the request ID and the log group, and exits 0 once the invoke is accepted. In local mode, `snapshot` runs exactly the refresh the U6 job runs: `RosterRefresher(RosterClient(), PostgresRosterRepository(db), lock=AdvisoryLock(db)).refresh(term, deadline=...)`. U7 adds no refresh logic of its own.
- **BR-U7-RS-5** (Q10): `--deadline-minutes` is 2 to 15, with a default of 10 (the job's Lambda timeout). Below 2 minutes, C5's swap reserve leaves no fetch time.
- **BR-U7-RS-6** (Q10, local mode): `swapped` exits 0, `failed_kept_previous` exits 1, and `already_running` exits 4. The advisory lock means the CLI and the scheduled job never fetch at the same time, so Cornell sees at most 1 request per second in total.
- **BR-U7-RS-7**: If `snapshot` is interrupted, the previous snapshot stays: the swap is one transaction (C5), and the advisory lock is released when the connection closes.

## Errors and logging (ER), Q11, Q12
- **BR-U7-ER-5**: Usage errors use the same one-line format (`error: usage: <argparse message>`). The value the operator typed is replaced with `'...'` where argparse would echo it (invalid choice, invalid type value, unrecognized arguments), so a mistyped secret isn't printed back (OUT-2). *(Code Generation Step 2.)*
- **BR-U7-ER-1**: Every failure prints exactly one line to stderr, `error: <code>: <safe message>`, from the table in domain-entities §7, and exits with that code's exit status. Tracebacks are never printed.
- **BR-U7-ER-2**: An unexpected exception is `internal` (exit 1). It is logged at ERROR through U1's redacted logger, as the `admin_internal_error` event. U1 adds only `exception_type` and `exception_frames` (`module:function:line`), never the message. *(Code Generation Step 2, 2026-12-14: U1's logger takes an exception only through `error(exc=...)`. The FD said "class name at WARNING".)*
- **BR-U7-ER-3** (Q12): Logging is U1's `configure_logging(level=WARNING, stream=stderr)`. `--verbose` sets INFO. Everything logged passes U1's redaction allow-list. U1's existing `key_issued` and `key_revoked` events log the client ID only.
- **BR-U7-ER-4**: Ctrl-C exits 130 with `error: interrupted`. Database work in progress rolls back.

## Security Baseline compliance (FD level)

| Rule | Status | Where |
|---|---|---|
| SECURITY-03 (no sensitive data in logs or errors) | Compliant | OUT-2, KEY-1, ER-1 to ER-3 |
| SECURITY-05 (input validation) | Compliant | KEY-3, KEY-4, SC-1, RS-1, RS-2, RS-5; C4 and C5 caps apply |
| SECURITY-12 (secrets management) | Compliant | CF-1, CF-5, KEY-6; AWS mode reads Secrets Manager |
| SECURITY-15 (fail closed, safe errors) | Compliant | CK-1, SC-4, RS-7, ER-1, ER-2 |
| Other SECURITY rules (network, IaC, headers, auth of requests) | N/A | U7 is a local operator tool with no server, endpoint or infrastructure |
