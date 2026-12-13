# U1 Platform: Business Rules

Rule IDs are referenced from [domain-entities.md](domain-entities.md) and [business-logic-model.md](business-logic-model.md). Q1–Q17 refer to `aidlc-docs/construction/plans/u1-platform-functional-design-plan.md`, and C1 refers to `u1-platform-functional-design-clarification-questions.md`.

**One rule for every SQL statement**: values are always passed as parameters and never concatenated into the SQL text (SECURITY-05, NFR-2.5).

---

## API keys (C2)

| ID | Rule | Source |
|---|---|---|
| BR-KEY-1 | A key is `cfk_` followed by 32 bytes from the operating system's cryptographic random source, encoded as unpadded base64url (43 characters). The full key matches `^cfk_[A-Za-z0-9_-]{43}$`. | Q1, NFR-2.3 |
| BR-KEY-2 | Only `SHA-256(key)` of the full key string is stored. A fast hash is enough because the key has 256 bits of entropy and can't be guessed. SECURITY-12's adaptive-hashing rule is written for low-entropy passwords, and CourseFit has no passwords. | Q1 |
| BR-KEY-3 | The plaintext key exists only in the `IssuedKey` returned by `issue_key`. It is never stored, logged, or returned again. `IssuedKey` masks the key in `repr` and `str`. | NFR-2.3, US-7.1 |
| BR-KEY-4 | A client has exactly one key. There is no rotation: a student who loses a key gets a new client, and their old plans expire under the idle rule. | Q2, Q3 |
| BR-KEY-5 | `label` is 1–64 characters after trimming. Control characters are rejected. It is never logged. | Q17 |
| BR-KEY-6 | `revoke_key(client_id)` sets `revoked_at` to the current time if it is null. Revoking an already revoked client changes nothing and succeeds. An unknown client raises `NotFound`. Revocation can't be undone. | Q2, Q17 |
| BR-KEY-7 | A revoked client's plans are not deleted at revocation. They can't be reached and are removed by the 30-day idle cleanup. | Q3 |

## Authentication (C2)

| ID | Rule | Source |
|---|---|---|
| BR-AUTH-1 | A request is authenticated only if the bearer token is present, matches BR-KEY-1, and its hash belongs to an active client. Anything else raises `Unauthenticated`. | FR-1.1, US-6.1 |
| BR-AUTH-2 | A malformed token is rejected without a database lookup, but it still counts as a failure (BR-AF-1). | Q7 |
| BR-AUTH-3 | Every request does its own lookup. Authentication results are never cached, so a revocation takes effect on the next request. | Q4, US-7.1 |
| BR-AUTH-4 | Every failure raises the same `Unauthenticated` with the same message, whether the token was missing, malformed, unknown, or revoked. The cause is not revealed. | SECURITY-09 |
| BR-AUTH-5 | Every failure emits an `auth_failure` metric and an `auth_failure` log event. The event never includes the token, its hash, or the source address. | NFR-2.8 |

## Failed-authentication throttling (C2)

| ID | Rule | Source |
|---|---|---|
| BR-AF-1 | Each authentication failure increments the counter for (`ip_hash`, current 5-minute window) with a single insert-or-increment statement, so concurrent failures are never lost, including the first one in a window. | Q7 |
| BR-AF-2 | The address is normalized before hashing: an IPv4 address as is, and an IPv6 address reduced to its /64 prefix (one subscriber can hold a whole /64). | Q7 |
| BR-AF-3 | Before checking the key, `authenticate` checks the counter. If the current window for this address already has 20 or more failures, the request raises `RateLimited`, **even if the key is valid**, until the window ends. It also emits `auth_ip_blocked`. This is a soft threshold: the check is a plain read, so a burst of concurrent requests can reach a few failures past 20 before the block applies. Every failure is still counted (BR-AF-1), and the alarm watches the `auth_failure` metric, not this table. Unlike the per-client limits (BR-RL-4), an exact cap here would add a lock to every authentication for no real gain. | Q7, US-6.1 |
| BR-AF-4 | **Short retention is the privacy control, not the hash.** A plain SHA-256 of an IPv4 address can be reversed by hashing all 2^32 addresses. So every write to the table also deletes every row whose window has ended, in the same transaction. At any moment the table holds at most the current 5-minute window. | C1 |
| BR-AF-5 | If no source address is available (in-process tests, local runs), failure throttling is skipped. Failures are still counted in metrics and logs. | Q7 |

## Per-client rate limits (C2)

| ID | Rule | Source |
|---|---|---|
| BR-RL-1 | Every tool call counts against `all_minute` (60). The model-backed tools `say`, `get_recommendations`, `select_course`, and `remove_course` also count against `model_minute` (10) and `model_day` (300). | Q6 |
| BR-RL-2 | Windows are fixed and aligned to the database clock in UTC: a minute window starts at the minute, and a day window starts at 00:00 UTC. | Q5 |
| BR-RL-3 | Counters live in Postgres and are shared by all Lambda instances. | Q5 |
| BR-RL-4 | All the buckets a call applies to are checked and incremented together, in one transaction. For each bucket, in a fixed order, the counter row for the current window is **created first if absent** (count 0), then locked and read. The limit therefore holds under concurrency, including for the first request of a new window, when there is no row yet to lock. If any bucket is full, the call raises `RateLimited` (naming the bucket in the log and metric, not in the user message), and **no** bucket is incremented, so a refused call doesn't use up quota. | Q5, Q6 |
| BR-RL-5 | The same transaction deletes this client's counter rows for windows that have ended. | Q5 |
| BR-RL-6 | Property: in any window, the number of accepted calls for a bucket never exceeds its limit, including when calls run concurrently. | PBT-03 |

## Ownership (C2)

| ID | Rule | Source |
|---|---|---|
| BR-OWN-1 | Every tool that takes a `plan_id` calls `require_plan_owner(client_id, plan_id)` before anything else touches the plan. Access is denied by default. | NFR-2.4, SECURITY-08 |
| BR-OWN-2 | If the plan doesn't exist, raise `NotFound`. If it belongs to another client, log `authz_denied` with `client_id`, `plan_id`, and `tool` (never plan contents), emit the `authz_denied` metric, and raise the **same** `NotFound`. The caller can't tell the two cases apart. | Q8, US-6.3 |
| BR-OWN-3 | Defense in depth: every `PlanRepository` method also filters by `client_id`, so a plan stays private even if a caller forgets `require_plan_owner`. | Q8, SECURITY-11 |
| BR-OWN-4 | On success, `require_plan_owner` also records activity on the plan (BR-ACT-2). | Q11 |

## Plans (C3)

| ID | Rule | Source |
|---|---|---|
| BR-PL-1 | `create(client_id, goal)` generates a UUID4 plan ID, sets `version` to 1, uses the empty defaults for busy blocks, constraints, preferences, overrides, interview, and selections, and sets `created_at` and `last_activity` to now. | FR-1.2 |
| BR-PL-2 | A client may have at most **20** plans. `create` counts the client's plans and inserts in one transaction, serialized per client, so two concurrent creates can't both pass at 19. The 21st raises `PlanLimitReached`. | Q12, SECURITY-11 |
| BR-PL-3 | `get(client_id, plan_id)` returns `None` when the plan doesn't exist or belongs to another client. It doesn't record activity (`require_plan_owner` already did). | Q8 |
| BR-PL-4 | `save(plan, expected_version)` writes only if the stored row has the same `id`, `client_id`, and `version == expected_version`. It sets `version = expected_version + 1` and `last_activity` = now, rewrites `state`, `requirement_id`, and `selection_count`, and returns the plan as stored. | FR-6.4, US-5.2 |
| BR-PL-5 | If `save` matches no row and the plan still exists for this client, raise `VersionConflict` and emit `plan_version_conflict`. If it no longer exists for this client (deleted meanwhile), raise `NotFound`. Nothing is written in either case. | Q10, NFR-3.2 |
| BR-PL-6 | `save` requires `plan.version == expected_version`. A mismatch is a programming error in the caller and raises `ValueError` (it maps to `internal`). | Q13 |
| BR-PL-7 | Each repository method is atomic on its own. There is no transaction across methods. A service loads, changes the frozen plan in memory, and saves once. The save is the commit point. | Q13 |
| BR-PL-8 | On every read, `state` plus the columns are validated by the U0 `Plan` model. If validation fails, raise `StoredPlanInvalid`, log `stored_plan_invalid` with the `plan_id`, and return nothing from that row (fail closed). | Q9, SECURITY-13 |
| BR-PL-9 | Because U0 models are frozen and forbid extra fields, any change to the U0 `Plan` shape needs a data migration that rewrites the stored `state` of existing rows. | Q9 |
| BR-PL-10 | `list(client_id)` returns that client's plans as `PlanListItem`, newest `last_activity` first. At most 20 can exist (BR-PL-2). | US-6.2 |
| BR-PL-11 | `delete(client_id, plan_id)` removes the row at once (a hard delete) and returns whether a row was removed. Afterwards every call with that ID behaves as if the plan never existed. | FR-1.4, US-6.4 |

## Activity and idle deletion (C3)

| ID | Rule | Source |
|---|---|---|
| BR-ACT-1 | `last_activity` is always set from the database clock, so Lambda clock drift doesn't matter. | US-6.5 |
| BR-ACT-2 | Any tool call that names a plan records activity, through `require_plan_owner`. That includes reads such as `get_plan` and `list_section_options`. Recording activity changes `last_activity` but never `version`, so a read can't cause a version conflict. `list_plans` doesn't record activity on any plan. | Q11, US-6.5 |
| BR-ACT-3 | `delete_idle(older_than)` deletes every plan whose `last_activity` is strictly older than now minus `older_than`, and returns the count. The scheduled job passes 30 days. | FR-1.4, US-6.5 |
| BR-ACT-4 | `delete_idle` refuses `older_than` below 1 day with `ValueError`, so a mistaken argument can't wipe active plans. | SECURITY-11 |
| BR-ACT-5 | The cleanup logs only `deleted_count` and emits `plans_deleted_idle`. Plan IDs and contents are not logged. | US-6.5 |

## Logging (C11)

| ID | Rule | Source |
|---|---|---|
| BR-LOG-1 | Log events are built from an **allow-list** of fields (domain-entities.md, LogEvent). Any other field is removed before writing, and its name is added to `dropped_fields`. A new field leaks nothing until it is added to the allow-list in a reviewed change. | Q14, NFR-2.7 |
| BR-LOG-2 | Allowed fields are also type-checked. `client_id` and `plan_id` must be UUIDs, `tool` one of the 12 tool names, `error_code` an `ErrorCode`, `event` snake_case up to 64 characters, and count fields integers. A value that fails its check is dropped like an unknown field. This stops free text from reaching the logs through an allowed field name. | Q14 |
| BR-LOG-3 | API keys, key hashes, labels, source addresses, request bodies, busy blocks, student messages, constraint text, and preference text are never logged. None of them has an allowed field. | NFR-2.7, US-7.1 |
| BR-LOG-4 | An exception is logged as `exception_type` and `exception_frames` (`module:function:line`) only. The exception message, the traceback text, and local variables are never logged, because a message can echo input. | Q14 |
| BR-LOG-5 | `request_id` and `tool` come from a request context set at the start of each request (U6 uses the Lambda request ID). Events outside a request (jobs, CLI) have no `request_id`. | NFR-2.7 |
| BR-LOG-6 | `client_id` is logged as is. It's a random UUID and not a secret, and it is needed to investigate abuse. | Q15 |

## Errors (C11)

| ID | Rule | Source |
|---|---|---|
| BR-ERR-1 | `error_boundary` turns every exception into a U0 `ToolError`. Nothing escapes it, and nothing that isn't in the mapping below is shown to the caller. | NFR-2.9, SECURITY-15 |
| BR-ERR-2 | The mapping, with each fixed user message: | Q10, Q16 |

| Exception | `code` | `message` |
|---|---|---|
| `Unauthenticated` | `unauthenticated` | "Missing or invalid API key." |
| `RateLimited` | `rate_limited` | "Too many requests. Please wait a moment and try again." |
| `NotFound` | `not_found` | "Not found." |
| `PlanLimitReached` | `invalid_input` | "You already have 20 plans. End one with end_plan before starting another." |
| `VersionConflict` | `invalid_input` | "This plan was changed by another request. Please try again." |
| Pydantic `ValidationError` | `invalid_input` | Field paths and short reasons (BR-ERR-3) |
| Exceptions registered by other units (BR-ERR-4) | as registered | as registered |
| Anything else, including `StoredPlanInvalid` | `internal` | "Something went wrong. Please try again." |

| ID | Rule | Source |
|---|---|---|
| BR-ERR-3 | An `invalid_input` message for a validation error lists up to 5 errors as `path: reason`, such as `weekly[3].end: must be after start`, each up to 200 characters, and at most 300 characters in all, because U0's `ToolError.message` is `LineText` (found in Code Generation). It never includes the rejected input value or Pydantic's `input` or `ctx` data. U0 and other units' validators must not put input values into their error text (checked in Code Generation). | Q16, SECURITY-05 |
| BR-ERR-4 | U1 can't import U3 or U4. Other units' exceptions are mapped through an **error registry**: `register_error(exception_type, code, message)` where `message` is a fixed string or the exception's own `public_message`. U6 registers them at startup, for example U3 `InfeasibleSelection` → `infeasible_selection` with its `public_message`, and U4's model-unavailable error → `model_unavailable`. A subclass matches its registered parent. | SECURITY-11 |
| BR-ERR-5 | `rate_limited`, `unauthenticated`, `not_found`, and `invalid_input` are logged at `info`, and `internal` at `error` with the exception type and frames. Every mapped error emits `tool_error`. | NFR-2.7 |
| BR-ERR-6 | Fail closed: `error_boundary` never retries and never returns a partial result. Because the plan's save is the commit point (BR-PL-7), an error before the save leaves the plan unchanged. | NFR-3.2 |

## Metrics (C11)

| ID | Rule | Source |
|---|---|---|
| BR-MET-1 | `emit_metric` accepts only the metric names and dimension keys listed in domain-entities.md. An unknown name or dimension key is not emitted, and a `metric_rejected` warning is logged instead. A metric can never break a request. | NFR-2.8 |
| BR-MET-2 | The alarms on `auth_failure` and `authz_denied` are defined in U6 Infrastructure Design. U1 only emits the metrics. | SECURITY-14 |
