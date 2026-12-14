# U7 Admin CLI: Domain Entities

U7 is the operator's command-line tool, `coursefit-admin` (component C13, app `apps/admin-cli`, import name `coursefit_admin`). It owns no domain data. It turns operator input into calls on U1, C4 and C5, and turns their results into terminal output and an exit code. The decisions referenced (Q1 to Q12) are in `aidlc-docs/construction/plans/u7-admin-cli-functional-design-plan.md`. All twelve answers were A.

## 1. Command set

Commands are listed in build order (keys, then catalog, then roster).

| Command | Arguments | Wraps | Needs | Stories |
|---|---|---|---|---|
| `keys issue` | `--label <text>` (1 to 64 characters, no control characters, BR-KEY-5) | U1 `Access.issue_key` | Database (local) or admin Lambda (AWS) | US-7.1 |
| `keys revoke` | `--client <uuid>` | U1 `Access.revoke_key` | Database (local) or admin Lambda (AWS) | US-7.1 |
| `keys list` | none | U1 `Access.list_clients` (**new**, §5) | Database (local) or admin Lambda (AWS) | US-7.1 (Q5) |
| `catalog scrape` | `--program is-ba\|business-minor`, `--html <saved file>`, `[--rules <path>]` (default `rules/2026-27.yaml`) | C4 `scrape_into_file`, `load_rule_file` | Files only | US-7.2 |
| `catalog check` | `[<rules path>]` (default `rules/2026-27.yaml`) | C4 `load_rule_file`, `check_rule_file` (**new**, §5) | Files only | US-7.3 |
| `roster inspect-fields` | `--term SP27`, `[--subject <code>]...` (repeatable; default INFO, CS, STSCI) | C5 `RosterClient.search_classes`, `parse_raw_class`, `map_class` | Network (classes.cornell.edu) | US-7.4 (FR-7.5) |
| `roster snapshot` | `--term SP27`, `[--deadline-minutes <2..15>]` (default 10) | C5 `RosterRefresher` with `PostgresRosterRepository` and `AdvisoryLock` (local); async invoke of the roster-refresh Lambda (AWS) | Database and network (local) or the refresh Lambda (AWS) | US-7.4 |

Global option: `--verbose` (Q12). There is no `--debug` option (Q11), and no option takes a secret (Q3).

The `catalog` commands never touch the database or AWS (Q2). No command fetches catalog.cornell.edu (FR-7.1). Only the `roster` commands make network requests, and only to the public Class Roster API.

## 2. Run configuration (`RunMode`, FD Q3, revised by NFR Q1 to Q3)

> **Revised 2026-12-14 in U7 NFR Requirements (Rule 2).** FD Q3 A's AWS mode had the laptop read the app secret and connect to RDS. The U1 handoff rules that out: RDS is private, accepts 5432 only from the Lambda security group (§6), and only the Lambdas can read the app secret (§7). NFR Q1 A (admin Lambda), Q2 A (`coursefit_app`) and Q3 A (async invoke of the refresh job) replace the AWS mode below. Local mode is unchanged. See `../nfr-requirements/nfr-requirements.md` §1.

The mode is read from the environment, and only by commands that need the database (`keys *` and `roster snapshot`). Exactly one mode must be configured.

| Mode | Environment | How the command runs | Database access |
|---|---|---|---|
| **AWS** | `COURSEFIT_ADMIN_FUNCTION` (the admin Lambda's name or ARN); `COURSEFIT_REFRESH_FUNCTION` (the roster-refresh Lambda, for `roster snapshot`); the standard AWS region and profile variables | `keys *`: synchronous invoke of the admin Lambda, which runs the same command body inside the VPC. `roster snapshot`: asynchronous invoke of the refresh Lambda. | None from the laptop. The Lambdas use `coursefit_app` from `COURSEFIT_DB_SECRET_ARN` in their own environment. |
| **Local** | `COURSEFIT_DB_HOST`, `COURSEFIT_DB_PORT` (default 5432), `COURSEFIT_DB_NAME` (default `coursefit`), `COURSEFIT_DB_USER`, `COURSEFIT_DB_PASSWORD` | In process | `StaticCredentials(DbCredentials(...))`, with the password held as `SecretStr`. `sslmode=disable` only when the host is `localhost`, `127.0.0.1` or `::1`; otherwise `verify-full`. |

Both modes use the `request` profile (the `coursefit_app` role, NFR Q2 A). That role already has the rights U7 needs: `SELECT, INSERT, UPDATE` on `clients` (0004) and the roster tables (0005). Setting both modes, or neither, is a configuration error (exit 3, BR-U7-CF-2). The CLI never reads `COURSEFIT_DB_SECRET_ARN`.

**The admin Lambda event and response** (`AdminEvent`, `AdminResponse`; Pydantic, `extra="forbid"`):
- `{"command": "keys.issue", "label": str}`, `{"command": "keys.revoke", "client_id": UUID}`, `{"command": "keys.list"}`
- Success: `{"ok": true, "result": {...}}`. The result is `IssuedKey` fields with the key as plain text, or `{"client_id"}`, or a list of `ClientInfo`.
- Failure: `{"ok": false, "error": {"code": <§7 code>, "message": <safe message>}}`.

*Wire details settled in Code Generation Step 11 (`coursefit_admin.events`, Rule 2):*
- The list result is a JSON array of client rows. A row's `revoked_at` is `null` when the client is active, and it is kept. Only the unused top-level `result` or `error` key is left out.
- The issued key is a pydantic `SecretStr`. It is revealed only when the response is serialized to JSON for the invoke, so `repr`, `str` and a plain `model_dump()` mask it.
- Times carry a zone (`AwareDatetime`). A key that doesn't match U1's `KEY_PATTERN` is rejected when the CLI parses the response.
- Error codes match `^[a-z][a-z_]{0,39}$`. Messages are at most 200 characters with no control characters, so a response can't put terminal escapes on the operator's screen.
- *CLI side (Step 13):*
  - A handler error whose code this CLI doesn't know becomes `internal`, so an older CLI never prints an unknown code.
  - A successful response with the wrong kind of result becomes `admin_unavailable`. For `keys issue` that includes the R2 hint.
  - For `keys issue`, Ctrl-C after the invoke was sent prints the R2 hint as a warning, then `error: interrupted` (NFR R3).
- The handler builds `Platform.create(PlatformSettings.from_env())` and its event loop on the **first invocation** (still the cold start), not at import, so importing the module never reads the environment. A database that can't be reached gives `db_unavailable`. Any other exception gives `internal` (BR-U7-ER-2).

## 3. Results printed by each command

Every result is printed from counts, IDs, codes and labels. No course text, no busy data and no key hash is ever printed.

| Command | stdout | stderr |
|---|---|---|
| `keys issue` | **The key only**, on one line (Q4) | `client_id`, `label`, `created_at` (UTC, ISO 8601), and the warning "This key is shown once. Store it now; it can't be shown again." |
| `keys revoke` | `revoked <client_id>` | none |
| `keys list` | A header line, then one tab-separated row per client, oldest first: `client_id`, `label`, `created_at`, `revoked_at` (or `-`). *(Tabs, because labels may contain spaces; Code Generation Step 4.)* | none |
| `catalog scrape` | The `MergeReport`: a count and the sorted rule IDs for each of added, unchanged, reset to unverified, removed from source, and orphaned review conditions (`rule_id`, `key`, `kind`) | A warning naming every **previously verified** rule that was reset (Q8) |
| `catalog check` | One line per program: `<program>: <v> verified, <u> unverified: ok\|<problem code>`, then `ok` or `failed` | none |
| `roster inspect-fields` | A `DriftReport` (§4) | none |
| `roster snapshot` | Local: the `RefreshReport` (outcome, term, subjects total and failed (subject codes), classes fetched and skipped by reason, requests made, snapshot ID and time). AWS: three lines, `started`, `request_id: <id>` and `log_group: /aws/lambda/<name>` (Code Generation Step 13). | AWS: one note that the outcome and report are in the job's log |

Errors go to stderr as one line, `error: <code>: <safe message>` (Q11).

## 4. `DriftReport` (`roster inspect-fields`, Q9)

This report is built by U7 and is never stored.

| Field | Meaning |
|---|---|
| `term` | `SP27` |
| `subjects` | Per subject: classes fetched, classes mapped, classes skipped by `SkipReason` (`bad_raw` or a mapping reason) |
| `missing_keys` | `level.key` for each key C5 **reads** that was absent (not just `null`) from an object at that level, with a count. Levels: `class`, `enrollGroup`, `section`, `meeting`, `combination`. |
| `new_keys` | `level.key` for keys that are neither read by C5 nor on the recorded ignore list, with a count. **Information only.** C5 ignores extra fields by design. |
| `requests_made` | One per subject, at most 1 per second |

**The baseline (`RecordedKeys`)** is a constant in U7. For each level it lists:
- **The read set:** the field names of C5's `RawClass`, `RawGroup`, `RawSection`, `RawMeeting` and `RawCombination`, taken from those models so it can't drift from C5.
- **The ignore list:** the keys `field-mapping.md` names as ignored, with its prefix patterns (`gradingBasis*`, `campus*`, `location*`, `addConsent*`, `catalog*`).

**Two keys added from real data** (Code Generation Step 8): the SP27 fixtures' sections carry `exploreCriteriaIds` and `instrModeDescrshort`. `field-mapping.md` doesn't name them (it lists `exploreCriteriaIds` only for classes and groups), and C5 doesn't read them. They are on U7's ignore list, so a live run doesn't report them as new. The mapping doc is Aryan's; the gap was raised with him rather than edited.

Key names are public API field names, not course data, so printing them is safe.

## 5. Interface additions this design needs (Rule 2)

These additions are recorded in `component-methods.md` and built in U7 Code Generation. All three are in units Saksham owns.

1. **U1 `Access.list_clients() -> list[ClientInfo]`** (Q5). `ClientInfo` is frozen and holds `client_id`, `label`, `created_at`, and `revoked_at: datetime | None`. It never holds `key_hash`. It is implemented in `PostgresAccess` (`SELECT id, label, created_at, revoked_at FROM clients ORDER BY created_at, id`) and in `FakeAccess`.
2. **C4 `check_rule_file(rule_file: RuleFile) -> RuleFileCheck`** in `coursefit_cornell.catalog` (Q6). `RuleFileCheck` holds, per program ID, the `verified` and `unverified` counts and a `problem: Literal["too_few_verified", "too_many_verified"] | None`; `ok` is true when no program has a problem. **Why it lives in C4, not the CLI:** Q6 A asks for one implementation called by both the CLI and the existing C4 test. A package can't import an app (`unit-of-work-dependency.md`: U7 → U2, never U2 → U7), so the single implementation sits in C4 and the CLI wraps it. `test_ld9_each_program_has_two_to_three_verified_rules` is rewritten to call it.
3. **U1 `configure_metrics(stream: TextIO | None | Literal["stdout"] = "stdout")`** in `coursefit_platform.observability`. The Lambda default is unchanged: `"stdout"` writes EMF lines to whatever `sys.stdout` is at write time, so U1's capture-based tests keep working. `None` discards metric lines. *(The `"stdout"` default was added in Code Generation Step 3.)* **Why:** `emit_metric` writes to `sys.stdout`, and the roster refresher emits `roster_*` metrics. Without this, `roster snapshot` output would be mixed with JSON lines, and any future metric on the key path would break `keys issue | pbcopy` (BR-U7-OUT-1).

## 6. Exit codes (Q11)

| Code | Meaning | Examples |
|---|---|---|
| 0 | Success | Key issued; check passed; snapshot swapped; no drift |
| 1 | The operation ran and failed | `catalog check` failed (load error or LD-9); scrape refused the page; unknown client on `revoke`; refresh failed and kept the previous snapshot; drift found |
| 2 | Usage error | Missing or bad argument; invalid label; not a UUID; `--html` given a URL; subject code not 2 to 8 letters; deadline out of range |
| 3 | Configuration or environment error | Mode not set or set twice; database unreachable; a file that is missing or unreadable; Cornell API unreachable after retries; AWS credentials missing or expired, access denied, function not found, or a Lambda error or timeout (NFR R1) |
| 4 | Already running | `roster snapshot` in local mode found another refresh holding the lock. In AWS mode the outcome is in the refresh job's log. |
| 130 | Interrupted (Ctrl-C) | Any command |

## 7. Error codes printed (`error: <code>: ...`)

| Code | Exit | Message holds only |
|---|---|---|
| `usage` | 2 | The argument name |
| `invalid_label` | 2 | The rule broken (length, control character) |
| `html_must_be_a_saved_file` | 2 | none |
| `invalid_input` | 2 | The fixed text "the admin event is not valid". Returned by the admin handler for an event that fails `AdminEvent` (NFR S3), never echoing it. The CLI checks the same rules first, so an operator sees this only if the CLI and the deployed Lambda disagree. *(Added in Code Generation Step 11.)* |
| `not_configured`, `mode_conflict` | 3 | Variable names, never values |
| `aws_unavailable`, `aws_access_denied` | 3 | The AWS error code (for example `ExpiredToken`), never the identity or ARN |
| `admin_unavailable` | 3 | none. For `keys issue`, add "the key may have been created but was not received; run `keys list` and revoke any unknown client" (NFR R2) |
| `db_unavailable` | 3 | none (no host, user or driver text) |
| `file_not_found`, `file_unreadable` | 3 | The path the operator typed |
| `roster_unavailable` | 3 | The HTTP status code, if there was one |
| `not_found` | 1 | The client ID the operator typed |
| `rule_file_invalid` | 1 | C4's `error` code, `field` path and `rule_id` (already safe, C4 SECURITY-03) |
| `not_a_catalog_page`, `catalog_year_mismatch`, `scrape_conflict` | 1 | C4's reason code |
| `already_running` | 4 | none |
| `internal` | 1 | none (the exception class name is logged, redacted, at WARNING) |
