# U7 Admin CLI: NFR Requirements Plan

**Unit**: U7 Admin CLI (`apps/admin-cli`, `coursefit-admin`), component C13
**Owner**: Saksham Diwan. Cross-owner items are marked: Aditya Mahesh Chandak (U6 infrastructure), Aryan Patel (C5), Uday Tyagi (U6 handler and bundle entry points).
**Input**: the approved Functional Design (`aidlc-docs/construction/u7-admin-cli/functional-design/`), the U1 database handoff (`u1-platform/nfr-requirements/database-handoff.md`), and the U1, C4 and C5 NFR requirements.
**Depth**: Light, as planned (`unit-of-work.md`: "EXECUTE (light: key handling)"). The user also asked, on 2026-12-14, for this stage to settle **how the CLI reaches the private database in AWS mode** and **which database role it uses**. Those are handoff **open item A**, left open between Saksham and Aditya.
**Extensions**: Security Baseline enabled (blocking). PBT partial (PBT-02, 03, 07, 08 and 09 blocking where they apply). Resiliency disabled.

## Why the database question comes first
FD Q3 A defined **AWS mode** as: read `COURSEFIT_DB_SECRET_ARN`, fetch the secret with the operator's AWS credentials, and connect. The handoff rules that out as it stands:
- **§6:** RDS is in private subnets, not publicly accessible, and its security group allows 5432 **only from the Lambda security group**.
- **§7:** Only the MCP and job Lambdas can read the app secret. The migrator secret is readable by the migrate Lambda only.

A laptop therefore can't open a connection, and can't read the secret either. Question 1 decides the path. Its answer revises FD `domain-entities.md` §2 and BR-U7-CF-1 to CF-4 (Rule 2). If an option changes the handoff (who reads which secret, or a new Lambda or instance), that change is Aditya's to confirm, and is recorded as an open item rather than assumed. **Local mode is unaffected**: a local Postgres for the fallback demo, as in FD Q3.

## Plan Steps
- [x] 1. Analyze the functional design and the handoff (network, roles, secrets, open item A)
- [x] 2. Collect answers to the questions below (letter plus reason, Team Standing Rule 3)
- [x] 3. Resolve any ambiguous answers (none: all nine are A with reasons; no clarification file)
- [x] 4. Write `u7-admin-cli/nfr-requirements/nfr-requirements.md`: security (key path, secrets, operator access, the database role), the AWS-mode access path, reliability (exit codes, interruption), performance targets, maintainability (CI gates), usability
- [x] 5. Write `u7-admin-cli/nfr-requirements/tech-stack-decisions.md`: CLI library, async runner, AWS client, how operators install and run it
- [x] 6. Apply the Q1 outcome to the FD artifacts (domain-entities §2, business-rules CF-*), and to `component-methods.md` if an interface changes (Rule 2). Add the handoff change for Aditya as an open item in `database-handoff.md`.
- [x] 7. Requirements and stories impact check (Rule 1), Security Baseline compliance summary, completion message

---

# Questions

Answer each with a letter **and a reason**, for example `A: no instance to patch`.

## Question 1
How does `coursefit-admin` reach the private RDS database in AWS mode? This is handoff open item A. The commands affected are `keys issue`, `keys revoke`, `keys list` and `roster snapshot`. The `catalog` commands and `roster inspect-fields` never need the database.

A) **Admin Lambda (handoff option 1).** Add one more entry point to the existing bundle, `coursefit_admin.lambda_handler` (U7 code). It runs inside the VPC with the Lambda security group and reads the app secret, the same as the job Lambdas.
- In AWS mode, the CLI calls `lambda:InvokeFunction` with `{"command": "keys.issue", "label": ...}` and prints the result exactly as in the FD (the key alone on stdout).
- The key travels once, over TLS, in the invoke response. The handler never logs it (U1 redaction, BR-U7-KEY-1).
- Laptops never hold database credentials, and no new network path into the VPC is opened.
- **Aditya** adds the function (reserved concurrency 1, the same VPC, subnets and security group as the jobs, a 1-minute timeout).
- (Recommended: no instance to run or patch, and no change to the RDS security group or to who reads secrets. It is the option both you and Aditya leaned toward in the handoff.)

B) **Port forwarding (handoff option 2).** An SSM Session Manager port-forwarding session to RDS, through a small instance (or an EC2 Instance Connect Endpoint) in the private subnets. The CLI connects to `127.0.0.1:<local port>`.
- **TLS:** it must still verify the RDS hostname (U1-NFR-S1). It does this with libpq's `hostaddr=127.0.0.1` next to `host=<RDS endpoint>`, which is a small U1 `Database` addition.
- **Operator IAM:** operators would need `secretsmanager:GetSecretValue` on the app secret, which changes handoff §7.
- **Network:** the RDS security group must also allow the instance or endpoint, which changes handoff §6.

C) **Public RDS with an IP allow-list.** This contradicts NFR-2.11 ("not publicly accessible") and SECURITY-07, and would need a requirements change. Listed for completeness, not recommended.

D) Other (please describe after [Answer]: tag below)

[Answer]: A: an admin Lambda needs no instance to patch and no change to the RDS security group or to who reads secrets. Laptops never hold database credentials. It's the option you and Aditya both leaned toward in the handoff. Option C contradicts NFR-2.11.

## Question 2
Which database role do the admin commands use? The handoff has two application roles, `coursefit_app` and `coursefit_migrator`, plus the RDS master user, which is for bootstrap only.

A) **`coursefit_app`**. It already has exactly what U7 needs: `SELECT, INSERT, UPDATE` on `clients` (migration 0004) and the roster tables (0005), and nothing more. Its 2 s default statement timeout suits the key commands. `roster snapshot` sets its own job limits through U1's job profile, as the refresh job does. (Recommended: least privilege. The migrator owns the schema and can drop tables, which no admin command needs.)

B) `coursefit_migrator`, so one secret covers both admin work and migrations

C) A new third role, `coursefit_admin`, with rights on `clients` only. Roster work would go through the refresh Lambda (see Question 3). This needs a new migration, a bootstrap change and a new secret.

D) Other (please describe after [Answer]: tag below)

[Answer]: A: coursefit_app already has exactly the rights U7 needs. The migrator can drop tables, which no admin command needs, so A is least privilege.

## Question 3
If Question 1 is A, where does `roster snapshot` run in AWS mode? A refresh fetches at 1 request per second for about 3 minutes, then swaps.

A) **Invoke the existing roster-refresh Lambda** asynchronously, and report that it started. The CLI prints the invocation's request ID and the job's log group, where the `RefreshReport` appears. It exits 0 once the job has started. The job already has the NAT egress to Cornell, a 10-minute timeout, reserved concurrency 1 and the advisory lock. The admin Lambda then needs only the key commands. (Recommended: one refresh path, and no second function needs Cornell egress or a long timeout.)

B) Invoke the roster-refresh Lambda **synchronously** and wait (up to about 10 minutes) to print the full `RefreshReport`. The exit codes stay as in the FD (0, 1 or 4). The CLI's HTTP read timeout must be raised past the AWS SDK default.

C) Run the refresh in the admin Lambda itself, which then needs Cornell egress and a 10-minute timeout

D) Other (please describe after [Answer]: tag below)

[Answer]: A: the existing refresh job already has the egress, the timeout, the lock and reserved concurrency 1, so there is one refresh path. A also adds no new dependency on Uday's handler returning a full report. Local mode keeps the full exit codes, and the job's log group shows the outcome.

## Question 4
Who may run the AWS-mode commands, and how is that controlled? Anyone who can run them can mint keys, so this access is equivalent to admin access to the demo.

A) Each teammate uses **their own AWS identity** (IAM Identity Center or IAM user) with **MFA**. A single managed policy grants `lambda:InvokeFunction` on the admin function (and the refresh function, if Question 3 is A or B) and nothing else for U7. No shared credentials, and no long-lived access keys stored in the repository or in `.env` files. An audit trail comes from the admin Lambda's own log lines (`key_issued` and `key_revoked` with the client ID, U1) and from CloudTrail. (Recommended: per-person accountability, and the narrowest grant that works.)

B) One shared "operator" IAM user whose access keys the team passes around

C) Other (please describe after [Answer]: tag below)

[Answer]: A: per-person identity with MFA and an invoke-only policy gives accountability, because anyone who can mint keys is effectively an admin. Option B means shared keys passed around the team.

## Question 5
Which command-line library should the CLI use?

A) **`argparse`** (standard library). It adds no dependency to audit (SECURITY-10). It already exits 2 on usage errors, matching FD Q11. Subcommands (`keys issue` and so on) are supported natively. (Recommended: seven commands don't justify a dependency.)

B) **Typer**: type-hint driven, with rich help output. It adds `typer`, `click` and `rich`.

C) **Click**: mature, with good testing helpers (`CliRunner`). It adds one dependency.

D) Other (please describe after [Answer]: tag below)

[Answer]: A: argparse adds no dependency to audit (SECURITY-10), and seven commands don't justify one. It already exits 2 on usage errors.

## Question 6
How do operators install and run `coursefit-admin`?

A) **From a repository checkout only**: `uv run --package coursefit-admin coursefit-admin <command>`, using the locked dependencies in `uv.lock`. It is not published anywhere, and there is no separate install. (Recommended: everyone who runs it is on the team and has the repository; the versions match CI exactly.)

B) Also installable as a tool (`uv tool install ./apps/admin-cli`), so `coursefit-admin` is on the PATH

C) Other (please describe after [Answer]: tag below)

[Answer]: A: everyone running it is on the team and has the repo, and the versions match CI exactly through uv.lock.

## Question 7
What response-time targets should U7 have? These are operator commands, not the student path (NFR-1.1 doesn't apply).

A) Light targets, measured once and recorded, with no performance tests in CI:
- `catalog check` within 1 s on the real file. C4's load target is 100 ms.
- `catalog scrape` within 5 s for a saved page.
- `keys *` within 5 s locally, or 15 s in AWS mode including a Lambda cold start.
- `inspect-fields` at about 1 s per subject, set by the rate limit.
- `roster snapshot` bounded by its deadline (Question 3).

(Recommended: catches a pathological regression without flaky timing tests.)

B) No targets. Operator commands are interactive and rare.

C) As A, plus timing tests in CI

D) Other (please describe after [Answer]: tag below)

[Answer]: A: light targets catch a pathological regression without flaky timing tests in CI.

## Question 8
Should commands offer machine-readable output?

A) **Human-readable text only.** The FD's stable, sorted output and its exit codes already serve scripts and CI. (Recommended: two days left; nothing consumes JSON from U7.)

B) Add `--json` to every command (a stable schema per command, tested)

C) Other (please describe after [Answer]: tag below)

[Answer]: A: the sorted output and exit codes already serve scripts, nothing consumes JSON, and there are two days left.

## Question 9
Which quality gates apply to U7 in CI?

A) The same gates as U0 to U3:
- `ruff check` and `ruff format --check`
- `mypy` strict, with `apps/admin-cli` added to the CI mypy paths
- `pytest` with `HYPOTHESIS_PROFILE=ci`
- `pip-audit`

Plus the FD's own CI step, `coursefit-admin catalog check rules/2026-27.yaml`. The Postgres tests for `keys list` and the database run use the existing disposable Postgres 17 fixture. No line-coverage threshold, matching the other units. (Recommended: consistent with every merged unit.)

B) As A, plus a coverage threshold for U7 (for example 90%)

C) Other (please describe after [Answer]: tag below)

[Answer]: A: these are the same gates as every merged unit, plus the catalog check CI step from the FD.