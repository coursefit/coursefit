# U7 Admin CLI: Business Logic Model

The flow of each command, in build order. Rule IDs are in [business-rules.md](business-rules.md), and entities are in [domain-entities.md](domain-entities.md).

## 0. Shared run flow (every command)

```text
parse arguments  -- bad --> exit 2 (usage)
configure logging (WARNING, or INFO with --verbose) and metrics (off, or stderr with --verbose)
if the command needs the database:
    read RunMode from the environment  -- bad --> exit 3
    local: open Database (request profile), ensure_ready  -- fails --> exit 3 (db_unavailable)
    AWS:   build the boto3 Lambda client (retries off for keys.issue)  -- no credentials --> exit 3
run the command body
    keys, AWS mode: invoke the admin Lambda with AdminEvent; it runs the same body against Access
    snapshot, AWS mode: async-invoke the refresh Lambda
map the result or exception to (stdout text, stderr line, exit code)
close the database and HTTP client
```

The run flow is the only place that catches exceptions. Command bodies return a result or raise one of the known exceptions in domain-entities §7, and anything else becomes `internal`.

## 1. `keys issue --label L`

1. Check `L` with `clean_label`. If it fails: `invalid_label`, exit 2, before connecting (BR-U7-KEY-3).
2. `issued = await platform.access.issue_key(L)`.
3. stdout: `issued.api_key.get_secret_value()` and a newline.
4. stderr: `client_id`, `label`, `created_at`, and the "shown once" warning.
5. Exit 0.

## 2. `keys revoke --client C`

1. Parse `C` as a UUID. If it fails: exit 2.
2. `await platform.access.revoke_key(C)`. `NotFound` gives `not_found`, exit 1.
3. stdout: `revoked C`. Exit 0.

## 3. `keys list`

1. `clients = await platform.access.list_clients()` (new U1 method).
2. stdout: one row per client, as in domain-entities §3. With no clients, the output is the header only. Exit 0.

## 4. `catalog scrape --program P --html H [--rules R]`

1. If `H` looks like a URL: `html_must_be_a_saved_file`, exit 2. If `H` isn't a readable file: exit 3.
2. If `R` exists, load it and remember the IDs of its verified rules (`was_verified`). If it doesn't load: `rule_file_invalid`, exit 1.
3. `report = scrape_into_file(H, P, R)`. C4 errors map to exit 1 (domain-entities §7), and the file is left unchanged.
4. stdout: the `MergeReport` sections, each with its count and sorted IDs.
5. stderr: a warning for each ID in `report.reset_to_unverified ∩ was_verified`.
6. Exit 0.

## 5. `catalog check [R]`

1. If `R` is missing or unreadable: exit 3.
2. `rule_file = load_rule_file(R)`. A `RuleFileError` prints `rule_file_invalid` with C4's code, field and rule ID, then `failed`, and exits 1.
3. `result = check_rule_file(rule_file)` (C4, BR-C4-LD-9).
4. stdout: one line per program in ID order, then `ok` or `failed`.
5. Exit 0 if `result.ok`, otherwise 1.

**Example: the current `rules/2026-27.yaml`**

```text
business-minor: 3 verified, 3 unverified: ok
is-ba: 3 verified, 26 unverified: ok
ok
```

Exit 0.

**Example: a fixture file with one verified IS BA rule**

```text
business-minor: 3 verified, 0 unverified: ok
is-ba: 1 verified, 4 unverified: too_few_verified
failed
```

Exit 1.

## 6. `roster inspect-fields --term SP27 [--subject S]...`

1. Validate the term and subjects. Remove duplicates and keep the given order (the default is INFO, CS, STSCI).
2. For each subject: `objs = await client.search_classes("SP27", S)`. If the API is unreachable after C5's retries: `roster_unavailable`, exit 3.
3. For each raw object:
   - Walk the levels (class, then `enrollGroups[]`, then `classSections[]`, then `meetings[]`, and `simpleCombinations[]`).
   - At each level, compare the object's keys with `RecordedKeys`. A read key that's absent counts as missing. A key that's neither read nor ignored counts as new.
   - `parse_raw_class(obj)`, then `map_class(raw)`. A `MappingError` is counted under its `SkipReason`.
4. stdout: the `DriftReport`.
5. Exit 1 if any class was skipped or any read key was missing; otherwise exit 0 (BR-U7-RS-3).

**Example** (the counts are illustrative):

```text
term SP27, 3 subjects, 3 requests
INFO   82 classes, 82 mapped, 0 skipped
CS    151 classes, 151 mapped, 0 skipped
STSCI  41 classes, 41 mapped, 0 skipped
missing keys: none
new keys (information): section.waitlistCount (918)
ok
```

## 7. `roster snapshot --term SP27 [--deadline-minutes N]`

In **AWS mode** (NFR Q3 A): invoke `COURSEFIT_REFRESH_FUNCTION` with the `Event` invocation type and `{"term": "SP27"}`. Print `started`, the request ID and the log group, and exit 0 when AWS returns 202. `--deadline-minutes` is refused in AWS mode (exit 2), because the job sets its own deadline. The steps below are **local mode**:


1. Validate the term, and that `N` is between 2 and 15 (default 10).
2. Open the database (§0) and `RosterClient()`.
3. `report = await RosterRefresher(client, PostgresRosterRepository(db), lock=AdvisoryLock(db)).refresh("SP27", deadline=timedelta(minutes=N))`.
4. stdout: the `RefreshReport` fields (domain-entities §3).
5. Exit by outcome: `swapped` 0, `failed_kept_previous` 1, `already_running` 4.

## 8. Testable properties (PBT-01 analysis)

PBT is partially enabled. PBT-02, 03, 07, 08 and 09 are blocking where they apply, and the rest are advisory.

| Property | Kind | Applies to U7? |
|---|---|---|
| Key output: for any label that is accepted, stdout is exactly one line equal to the issued key, and stderr never contains it | Invariant | **Yes**: a Hypothesis test over labels, with `FakeAccess` (PBT-03) |
| `catalog check` agrees with an oracle: the exit code is 0 exactly when every program has 2 to 3 verified rules, for generated rule files | Oracle | **Yes**: uses C4's existing rule-file strategies (PBT-07, PBT-03) |
| `catalog scrape` run twice on the same page gives the same file | Idempotence | Already covered by C4's property tests. U7 adds one example test |
| Output is safe: no generated marker value placed in a label, a course title or an exception message appears in stderr | Invariant | **Yes**: a marker-value test in the style of C4's SECURITY-03 tests |
| Round trip (PBT-02) | | N/A: U7 serializes nothing it reads back |
| Drift report with generated extra keys: new keys never change the exit code; a removed read key always gives exit 1 | Invariant | **Yes**: generated from C5's raw-class strategy (PBT-07) |

PBT-08 (shrinking and reproducible seeds) and PBT-09 (Hypothesis, with the shared `ci` and `dev` profiles) are met by using the repository's existing Hypothesis setup.

## 9. Example test cases (for Code Generation)

| # | Case | Expected |
|---|---|---|
| E1 | `keys issue --label alice` with `FakeAccess` | stdout is the key only; stderr has the ID and the warning; exit 0 |
| E2 | `keys issue --label ""` | exit 2; the fake records no call |
| E3 | `keys revoke --client <unknown uuid>` | `error: not_found`, exit 1 |
| E4 | `keys revoke --client <revoked uuid>` twice | exit 0 both times |
| E5 | `keys list` on Postgres with one active and one revoked client | 2 rows; no hash column |
| E6 | Database variables unset, or both modes set | exit 3, naming the variables; no value printed |
| E7 | Local mode with a remote host | `verify-full` is used |
| E8 | `catalog scrape --html https://catalog.cornell.edu/...` | exit 2; no network |
| E9 | Scrape the IS BA fixture page into a copy of a fixture rule file where a verified rule's page block changed | exit 0; warning names the rule; IS BA drops from 3 to 2 verified, so `catalog check` still passes |
| E10 | `catalog check` on the passing fixture | exit 0 |
| E11 | `catalog check` on the too-few, too-many, `url_outside_program` and schema-error fixtures | exit 1 each, with the right code |
| E12 | `catalog check` on a missing path | exit 3 |
| E13 | `inspect-fields` with respx fixtures (C5's trimmed SP27 envelopes) | exit 0; requests spaced by at least 1 s on the fake clock |
| E14 | `inspect-fields` with a read key removed from one section | exit 1; `section.<key>` listed |
| E15 | `snapshot` with a fake source and the in-memory repository: swapped, failed, already running | exit 0, 1 and 4 |
| E16 | `snapshot --deadline-minutes 1` | exit 2 |
| E17 | Any command with `--verbose`: metric lines appear on stderr, never stdout | stdout holds the result only |
| E18 | AWS mode, `keys issue` through the in-process transport | Same stdout and stderr as E1; the event is validated |
| E19 | AWS mode, `keys issue` where the transport raises a timeout | exit 3 `admin_unavailable` with the "may have been created" hint; no retry |
| E20 | AWS mode with expired credentials | exit 3 `aws_unavailable`, naming the AWS error code only |
| E21 | Admin handler given `{"command": "keys.issue", "label": "x", "extra": 1}` | `{"ok": false, "error": {"code": "invalid_input"}}`; no database call |
| E22 | AWS-mode `roster snapshot` | One `Event` invoke on the refresh function; exit 0; `--deadline-minutes` refused |
