# U1 → U6 Database Handoff (for Aditya)

**From**: Saksham (U1 Platform) · **To**: Aditya (U6 infrastructure, RDS) · **For**: the U6 Infrastructure Design stage
**Status**: U1 NFR Requirements, 2026-12-12. Background: [nfr-requirements.md](nfr-requirements.md) (IDs U1-NFR-…) and [tech-stack-decisions.md](tech-stack-decisions.md).

This lists what the app needs from the database and the AWS around it. "Open" items need a decision from both of us.

---

## 1. Connection pooling and connection count
- **No RDS Proxy for the demo.** Each Lambda instance opens **one** connection on its first invocation and reuses it. The app reconnects once if the connection was closed while the instance was frozen. (U1-NFR-L2, P3)
- **Please set reserved concurrency**: MCP Lambda **10**; roster-refresh, plan-cleanup, and migrate Lambdas **1 each**. That caps the app at **13 connections**, plus 1–2 for operator commands. *(U7 NFR, 2026-12-14: operator commands in AWS now run in a `coursefit-admin` Lambda with reserved concurrency 1, so the cap is **14**. See open item A.)*
- **Instance size**: `db.t4g.micro` allows roughly 100 connections, which leaves plenty of headroom. Any small instance works. The load is up to 25 clients and 10 concurrent calls.
- **Upgrade path**: if we need more load, raise reserved concurrency, or put RDS Proxy in front. The app's connection settings don't change. (U1-NFR-L3)

## 2. Latency budget
- U1's share of a warm tool call (about 5 small queries) is **at most 50 ms at p95**. Opening a connection on a cold start, with TLS, is **at most 1 s**. (U1-NFR-P1, P2)
- **What this needs from infrastructure**: RDS and the Lambdas in the **same region**. Cross-AZ within the region is fine.
- **Database timeouts are set by the app. No parameter group change is needed for them.** (U1-NFR-T1 to T9)
  - **Request path** (MCP Lambda): each session sets connect 5 s, statement 2 s, lock wait 1 s, idle in transaction 5 s. The `coursefit_app` role carries the same short values as a fail-safe default.
  - **Jobs set their own explicit, longer limits**, always below their Lambda timeout:
    - Plan cleanup: statement 30 s.
    - Roster refresh: set by U2 (Aryan). The placeholder is statement 120 s.
- **Lambda timeouts, please** (each must stay above the job's database limits, U1-NFR-T7):

  | Lambda | Timeout |
  |---|---|
  | Plan cleanup | 1 minute |
  | Migrate | 5 minutes |
  | Roster refresh | 15 minutes (placeholder until U2 decides; it fetches at 1 request per second before writing) |
  | MCP | Unchanged; that's U6's call for the 60-second target (R1) |
- The Secrets Manager read happens once per cold start and is outside the 1 s budget, but please make sure the Lambdas can reach Secrets Manager quickly (section 6).

## 3. Encryption at rest
- **Storage encryption on**, with the **AWS-managed key `aws/rds`**. Automated backups and snapshots inherit it. No customer-managed key. (U1-NFR-S3)

## 4. TLS
- The app connects with **`sslmode=verify-full`**, using the AWS RDS certificate bundle shipped in the Lambda bundle and pinned by checksum in the repo. So **the app must connect to the RDS endpoint hostname**, not an IP or a custom DNS name, or certificate verification fails. (U1-NFR-S1, S2)
- **`rds.force_ssl` = 1** in the parameter group, so the database refuses unencrypted connections. On PostgreSQL 15 and later this is already the RDS default; please confirm it in the IaC rather than relying on the default.
- TLS 1.2 or later.

## 5. Engine and storage
- **PostgreSQL 17** (latest 17.x minor on RDS). Tests run against `postgres:17` containers. **No extensions.** (U1-NFR-Q1)
- **Single-AZ**, not publicly accessible. (NFR-3.1, NFR-2.11)
- **Automated backups: 7 days.** Deleted plans can remain in backups for up to that long, and that's documented. (U1-NFR-A2)
- Suggested: turn on deletion protection.

## 6. Network
- RDS in **private subnets**. Its security group allows **port 5432 only from the Lambda security group**. (NFR-2.11, SECURITY-07)
- The Lambdas need to reach **Secrets Manager** from the VPC, through a VPC interface endpoint or the NAT gateway that R3 already needs for OpenRouter and Cornell.
- **Metrics need no network access**: they are written as EMF log lines, so there's no CloudWatch API call and no endpoint for it. (Q12)

## 7. Database roles and secrets
| Role | Rights | Secret | Who can read the secret |
|---|---|---|---|
| RDS master user | Everything | The RDS-managed master secret | Only the one-time bootstrap (Open item B) |
| `coursefit_migrator` | Owns the schema and runs migrations | Its own secret | **The migrate Lambda only** |
| `coursefit_app` | `SELECT`, `INSERT`, `UPDATE`, and `DELETE` on the app's tables only | Its own secret | The MCP Lambda, the job Lambdas, and the `coursefit-admin` Lambda (U7 NFR Q2 A; open item A) |

- **Secret format**: the standard RDS secret JSON (`host`, `port`, `dbname`, `username`, `password`).
- **Environment variables the app reads** (proposed names, to agree with Uday for the handler):
  - `COURSEFIT_DB_SECRET_ARN`: the app secret, on the MCP and job Lambdas.
  - `COURSEFIT_MIGRATOR_SECRET_ARN`: the migrator secret, on the migrate Lambda only.
  - `COURSEFIT_MASTER_SECRET_ARN`: the RDS master secret, **only for the one-time bootstrap** (open item B). The bootstrap also reads the two role secrets above, to set each role's password from its own secret. *(Added in U1 Code Generation, 2026-12-12.)*
- **Schema**: every U1 table lives in the schema `coursefit`, owned by `coursefit_migrator`. Both roles have `search_path = coursefit`. The bootstrap also removes `CREATE` on `public` from everyone. *(U1 Code Generation.)*
- No password goes in environment variables, IaC, or code. (U1-NFR-S4, S5)

## 8. Migrations at deploy
- A **migrate Lambda** (same bundle, its own entry point) applies pending migrations with the migrator role. The deploy **invokes it and waits for success before** switching the MCP Lambda to the new code. (U1-NFR-M1)
- It's safe to run again: with nothing pending it changes nothing. Migrations are backward compatible with the running app version. (U1-NFR-M2, M3)
- Locally and in tests, the same runner runs as a command.

## 9. Monitoring (for the U6 alarms)
- **Namespace**: `CourseFit`. The metrics to alarm on are `auth_failure` and `authz_denied`. The full metric list is in `../functional-design/domain-entities.md` (Metric).
- **Suggested thresholds**, yours to set: `auth_failure` at 20 or more in 5 minutes; `authz_denied` at 5 or more in 5 minutes.
- Log retention of **at least 90 days** on all CourseFit log groups. (NFR-2.7)

## 10. Lambda bundle
- `psycopg[binary]` ships a compiled wheel. The bundle must be built with the **Linux wheel for the Lambda's CPU architecture** (x86_64 or arm64, whichever you choose).
- The RDS certificate bundle file must be included in the bundle.
- **boto3 is bundled** at a pinned version (it reads the database secret), rather than relying on the copy in the Lambda runtime.

## 11. Note for Aryan (U2 C5 roster refresh)
The roster refresh uses the `coursefit_app` role, whose default statement timeout is 2 s. A job session must set its own limits through U1's job profile (U1-NFR-T7, T9). U1 expects three things from the refresh:
- **All Cornell fetches finish before the write transaction opens.** At 1 request per second, a transaction left open across the fetches would sit idle for minutes, holding locks, and the idle-in-transaction limit would end it.
- **The snapshot write is one transaction** with its own explicit statement timeout. The placeholder is 120 s; U2's NFR Requirements sets the real value.
- **The swap holds its locks only briefly**, because request-path reads of the roster cache wait at most 1 s for a lock.

---

## Open items to agree
- **A. Operator commands and the private database.** The admin CLI (U7: `keys issue`, `keys revoke`) needs the database, but RDS isn't publicly reachable. Options:
  1. Run the admin commands as a Lambda invocation, like `migrate`.
  2. Use an SSM port-forwarding session through a small instance.

  I lean toward option 1, because it adds no instance. To settle in U6 Infrastructure Design, with U7's design.

  **Decided on the U7 side, 2026-12-14 (U7 NFR Requirements Q1 A, Q2 A, Q3 A); waiting for Aditya to confirm:** option 1.
  - **The function.** A `coursefit-admin` Lambda built from the same bundle, with entry point `coursefit_admin.lambda_handler.handler`.
  - **Network.** The same VPC, private subnets and Lambda security group as the jobs, so the RDS security group doesn't change. It needs Secrets Manager access only: no Cornell or OpenRouter egress.
  - **Settings.** Reserved concurrency 1, a 1-minute timeout, `COURSEFIT_DB_SECRET_ARN` (the **`coursefit_app`** secret; never the migrator or master secret), and log retention of at least 90 days.
  - **Access.** No Function URL, no API Gateway, and no resource policy for other accounts.
  - **Operators.** Each teammate uses their own AWS identity with MFA, under one policy that allows `lambda:InvokeFunction` on `coursefit-admin` and the roster-refresh function only.
  - **`roster snapshot`.** In AWS mode it invokes the roster-refresh Lambda asynchronously, so that function must keep 0 async retries.

  Details: `aidlc-docs/construction/u7-admin-cli/nfr-requirements/nfr-requirements.md` §1 and §7.
- **B. Creating the two roles.** The roles must be created once with the master user. Options:
  1. A one-time `bootstrap` mode of the migrate Lambda that may read the master secret. Its access is removed afterwards.
  2. You run a one-off script by hand.

  Either works. Option 1 is repeatable for a fresh environment.

  **Now built (U1 Code Generation, 2026-12-12), and it serves both options:** `coursefit_platform.db.bootstrap.bootstrap(master_db, passwords)` creates the two roles (or resets their passwords), creates the `coursefit` schema, and sets the app role's default timeouts. It's safe to run again. By hand it's `python -m coursefit_platform.db bootstrap` with `COURSEFIT_MASTER_SECRET_ARN`, `COURSEFIT_MIGRATOR_SECRET_ARN`, and `COURSEFIT_DB_SECRET_ARN` set. For option 1, U6's migrate Lambda can call the same function. The role passwords are the only values U1 writes into SQL text (`CREATE ROLE ... PASSWORD` can't take a bound parameter), quoted with `psycopg.sql.Literal`.
