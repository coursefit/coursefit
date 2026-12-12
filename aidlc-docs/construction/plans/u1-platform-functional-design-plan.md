# U1 Platform: Functional Design Plan

**Unit**: U1 Platform (`packages/coursefit-platform`)
**Owner**: Saksham Diwan
**Reviewers**: Aditya Mahesh Chandak (database requirements for RDS), Uday Tyagi (U5 and U6 call `PlanRepository`, `authenticate`, `require_plan_owner`, and `error_boundary`)
**Components**: C2 Access and Identity, C3 Plan Store, C11 Observability, plus the shared database plumbing (schema and migrations)
**Depth**: Standard, kept short for the Dec 16 deadline. U1 is security-critical (keys, ownership, redaction), so its rules are written out in full.

## Inputs
- `aidlc-docs/inception/application-design/unit-of-work.md` (U1 responsibilities and done criteria; the database handoff to Aditya)
- `aidlc-docs/inception/application-design/component-methods.md` (C2, C3, and C11 signatures; the C1 tool chain; `ToolError` codes)
- `aidlc-docs/inception/application-design/services.md` (one transaction per request, fail closed, `not_found` for plans the caller doesn't own)
- `aidlc-docs/inception/requirements/requirements.md` (FR-1.1 to FR-1.4, NFR-2.3, 2.4, 2.5, 2.7, 2.8, 2.9, NFR-3.2)
- `aidlc-docs/inception/user-stories/stories.md` (primary: US-6.1 to US-6.5; contributing: US-1.1, US-2.3, US-5.2, US-7.1)
- `aidlc-docs/construction/u0-contracts/functional-design/domain-entities.md` (`ClientId`, `PlanId`, `Plan`, `PlanListItem`, `ToolError`, `ErrorCode`)
- Extensions: Security Baseline (enabled; SECURITY-03, 05, 08, 09, 11, 12, 13, 14, 15 apply to U1) and Property-Based Testing in Partial mode (PBT-02, 03, 07, 08, 09 blocking)

## Out of scope for this stage
- Connection pooling, the migration tool, the Postgres version, and the hashing library: NFR Requirements and NFR Design.
- RDS, Secrets Manager, CloudWatch alarms, and log retention: U6 Infrastructure Design (Aditya), using the database requirements U1 hands over.

## Plan Steps
- [x] 1. Analyze unit context (unit definition, story map, component methods, services, requirements, U0 domain entities)
- [x] 2. Collect answers to the questions below, each as a letter plus a reason (Team Standing Rule 3)
- [x] 3. Resolve any ambiguous or contradictory answers with follow-up questions (one clarification on Q7, answered A in `u1-platform-functional-design-clarification-questions.md`)
- [x] 4. Write `domain-entities.md`: `ApiKey` and `IssuedKey`, the client record, the stored plan record, rate-limit counters, the exceptions U1 raises, and the database tables and their relationships
- [x] 5. Write `business-rules.md`: key format and hashing, authentication, revocation, rate limits, ownership, optimistic versioning, activity tracking, idle deletion, plan limits, redaction, and the exception-to-`ToolError` mapping
- [x] 6. Write `business-logic-model.md`: the request chain (authenticate, rate limit, ownership, save), key issue and revoke, plan create, read, save, and delete, idle cleanup, `error_boundary`, metrics, and the testable properties (PBT-01 analysis)
- [x] 7. Check whether any decision changes `requirements.md`, `stories.md`, or `component-methods.md`, and propose the edits (Team Standing Rules 1 and 2)
- [x] 8. Check the artifacts against the Security Baseline and PBT rules, then present the completion message

Frontend components: N/A (no UI in this project, per requirements D1).

---

# Questions

Answer each question with a **letter plus a reason**, for example `A: one round trip, no secret to manage`. **(Recommended)** marks the option that best fits the existing design and the deadline. If none fits, choose the last option and describe your preference.

## Question 1
What should an API key look like, and how should it be stored? NFR-2.3 requires high-entropy keys stored only as hashes. SECURITY-12's "adaptive hashing" rule is written for passwords, which are low-entropy and guessable. A 256-bit random key can't be guessed, so a fast hash is enough and allows a direct indexed lookup.

A) A prefixed key, `cfk_` plus 32 random bytes in base64url (about 47 characters). Store SHA-256 of the full key in a unique, indexed column. Authentication hashes the presented key and looks it up in one query. (Recommended)

B) Same key format, but store HMAC-SHA256 with a server-side secret ("pepper") from Secrets Manager, so a leaked database copy can't even be checked against a guessed key

C) A key with a public lookup ID and a secret part (`cfk_<id>_<secret>`). Look up the row by ID, then verify the secret with Argon2id (the password-style approach)

D) Other (please describe after [Answer]: tag below)

[Answer]: A: A 256-bit random key can't be guessed, so a fast SHA-256 hash with an indexed lookup is enough, and there's no pepper secret to manage.

## Question 2
How do clients and keys relate? The current interface is `revoke_key(client_id)`.

A) One active key per client. Issuing a key creates a new client. Revoking disables that client, and there's no rotation. This matches the current interface. (Recommended)

B) A client can hold several keys. `revoke_key` takes a key ID, and a new key can be attached to an existing client, so a student can rotate a key and keep their plans. This changes the C2 interface.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: It matches the current C2 interface, and a lost key just means getting a new one. Rotation isn't worth the interface change by Dec 16.

## Question 3
What happens to a revoked client's plans?

A) They stay in the database and are deleted by the normal 30-day idle cleanup. Nobody can reach them, because the key no longer works. (Recommended)

B) Revoking deletes all of the client's plans at once

C) They are kept until an operator deletes them by hand

D) Other (please describe after [Answer]: tag below)

[Answer]: A: The key no longer works, so the plans are unreachable, and the existing 30-day cleanup removes them. No extra code.

## Question 4
How fast must revocation take effect? US-7.1 says requests with a revoked key "fail right away".

A) Immediately. Every request looks up the key in the database, with no caching of authentication results. (Recommended)

B) Within 60 seconds. Each Lambda instance caches successful lookups for up to 60 seconds, saving one query per request.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: US-7.1 says revocation fails right away. One indexed query per request is cheap, and caching would break that guarantee.

## Question 5
Where should per-key rate-limit counters live? The service runs on many short-lived Lambda instances, so in-memory counters don't see each other.

A) In Postgres: one fixed-window counter row per client per minute, incremented with one atomic upsert per request. Accurate across instances, at the cost of one small write per request. (Recommended)

B) In memory, per Lambda instance. Approximate, since each instance counts separately, but with no database write

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Lambda instances don't share memory, so only Postgres counts accurately. The cost is one small write per request.

## Question 6
What limits should apply per key? The model-backed tools (`say`, `get_recommendations`, `select_course`, `remove_course`) cost money on every call.

A) 60 requests per minute across all tools, plus 10 per minute and 300 per day for the model-backed tools (Recommended)

B) A single limit of 30 requests per minute across all tools

C) A single limit of 60 requests per minute, with no separate model-backed limit

D) Other (please describe after [Answer]: tag below)

[Answer]: A: The model-backed tools cost real money, so the separate 10 per minute and 300 per day cap protects the OpenRouter budget.

## Question 7
How should repeated failed authentication be handled? US-6.1 says that when failed attempts cross a threshold "an operator alert fires and the requests are rate-limited". A failed request has no client ID to count against.

A) Count failures per source IP (stored as a hash, not the raw address) in a fixed 5-minute window. After 20 failures, that IP gets `rate_limited` even with a valid key until the window ends. Every failure also emits an `auth_failure` metric, which the alarm watches. (Recommended)

B) Emit the `auth_failure` metric and alarm only, with no throttling in the app. A 256-bit key can't be brute-forced in practice. This only partly meets US-6.1's "rate-limited".

C) Other (please describe after [Answer]: tag below)

[Answer]: A: US-6.1 explicitly says "rate-limited", and option B only partly meets it. Hashing the IP keeps the raw address out of the database.

## Question 8
How should `require_plan_owner` tell "not yours" from "doesn't exist"? Both must return `not_found` to the caller (NFR-2.4). US-6.3 also asks that an access to someone else's plan "logs an authorization failure".

A) Look the plan up by ID. If it exists but belongs to another client, log an `authz_denied` event and emit a metric, with the plan ID but no plan contents. Either way, raise `NotFound`. Every `PlanRepository` query is also scoped by client ID, as a second layer. (Recommended)

B) Only ever query by both client ID and plan ID, so the two cases can't be told apart. Log every miss as a possible authorization failure.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Returning not_found either way protects the plan IDs. Logging authz_denied satisfies US-6.3, and scoping every query by client is a second layer.

## Question 9
How should a plan be stored?

A) One `plans` row per plan. Columns for what the database must query or index (`id`, `client_id`, `version`, `term`, `created_at`, `last_activity`, plus `requirement_id` and `selection_count` for `list_plans`), and a single JSON column holding the rest of the U0 `Plan`. The JSON is validated against the U0 model on every read. U0's round-trip tests (PBT-02) already cover this format. (Recommended)

B) Fully normalized tables: plans, weekly blocks, dated blocks, constraints, selections, and so on

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Only the fields we query get their own columns. The U0 model validates the JSON on every read, and U0's round-trip tests already cover it.

## Question 10
When `save` finds the version has changed (another request saved the plan first), what should the caller see? U0's `ErrorCode` has no "conflict" code.

A) U1 raises `VersionConflict`. `error_boundary` maps it to `invalid_input` with the message "This plan was changed by another request. Please try again." No change to U0. (Recommended)

B) Add a `conflict` code to U0's `ErrorCode`. That's a U0 contract change, reviewed by all owners.

C) U5 reloads the plan and retries the request once, and returns `internal` if it conflicts again

D) Other (please describe after [Answer]: tag below)

[Answer]: A: It needs no change to the merged U0 contract. The message is clear enough for the host assistant to retry.

## Question 11
What counts as activity that resets the 30-day idle timer? US-6.5 says "any activity resets the 30-day timer".

A) Any tool call that names the plan, including reads such as `get_plan` and `list_section_options`. A read updates `last_activity` but not `version`. `list_plans` doesn't touch any plan. (Recommended)

B) Only changes. `save` updates `last_activity`, and reads don't.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: US-6.5 says any activity resets the timer. Reads touch last_activity but not version, so they can't cause conflicts.

## Question 12
Should a client have a maximum number of plans? SECURITY-11 asks the design to consider misuse, such as a script creating plans in a loop.

A) Yes, 20 plans per client. A 21st `start_plan` returns `invalid_input` asking the student to end an old plan first. (Recommended)

B) No limit. The rate limit and the 30-day cleanup are enough.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: A 20-plan cap stops a script from filling the database, and it's a few lines of code.

## Question 13
Should `PlanRepository` expose transactions? Services work on one plan per request (services.md: "one request, one plan transaction").

A) No. Each repository method is atomic on its own, and `save` with its version check is the commit point. A service loads, works on the frozen plan in memory, and saves once. This keeps the interface as designed. (Recommended)

B) Yes. Add a unit-of-work context manager so a service can group several repository calls into one transaction. This changes the C3 interface.

C) Other (please describe after [Answer]: tag below)

[Answer]: A: One load and one save with a version check keeps the C3 interface as designed. A transaction manager adds a contract change that U5 and U6 would then have to follow.

## Question 14
How should log redaction work? NFR-2.7: logs never include API keys, request bodies, busy blocks, or student free text.

A) An allow-list. A log event may contain only named safe fields: `timestamp`, `level`, `request_id`, `component`, `event`, `tool`, `client_id`, `plan_id`, `error_code`, `latency_ms`, counts, and model ID and cost. Any other field is dropped before writing. Exception messages and tracebacks are logged by exception type and location only, because messages can echo input values. (Recommended)

B) A deny-list filter that scans each event for key-shaped strings and known sensitive field names, and masks them

C) Other (please describe after [Answer]: tag below)

[Answer]: A: An allow-list fails safe: a new field leaks nothing until someone approves it. A deny-list misses patterns it hasn't seen.

## Question 15
Should `client_id` appear in logs? It's a random UUID, not a secret, but it identifies a student's account.

A) Yes, as is. It is needed to investigate abuse and authorization failures, and it can only be linked to a person through the operator's own record of who got which key. (Recommended)

B) Log a short hash of it instead

C) Never log it

D) Other (please describe after [Answer]: tag below)

[Answer]: A: A random UUID isn't a secret, and you need it to investigate abuse.

## Question 16
What should an `invalid_input` error tell the caller? Pydantic's default messages include the rejected input value, which could contain a busy block or student text.

A) The field path and a short reason, such as `weekly[3].end: must be after start`, but never the input value. The host's assistant can then fix the call. (Recommended)

B) Always the same generic message, "The request was not valid."

C) Other (please describe after [Answer]: tag below)

[Answer]: A: Field path plus reason without the input value avoids echoing busy blocks or student text, and the assistant can still fix its call.

## Question 17
What should a key record hold besides the hash? SECURITY-13 asks that critical changes be auditable (who changed what, and when).

A) A `label` (free text up to 64 characters, such as the classmate's first name; never logged), `created_at`, and `revoked_at`. Issuing and revoking also write a log event with the client ID and action, but never the key or the label. (Recommended)

B) The same, plus a separate append-only audit table of every issue and revoke action

C) No label. The operator keeps their own record of who got which client ID.

D) Other (please describe after [Answer]: tag below)

[Answer]: A: A label, created_at, revoked_at and log events cover SECURITY-13 at the scale of a class demo. A separate audit table is extra work.

---

# Step 7: Impact on Inception documents (Team Standing Rules 1 and 2)

The design changes these documents. **Status (Q18 answered A)**: I-1 to I-5 applied to `component-methods.md`; I-6 to I-8 added to `inception-carry-back-plan.md` as rows 12 to 14.

| # | Decision | Document and proposed edit |
|---|---|---|
| I-1 | Failed-auth throttling needs the source address (Q7) | `component-methods.md` C2: `authenticate(bearer_token, source_ip)` |
| I-2 | The model-backed limit depends on the tool (Q6) | `component-methods.md` C2: `check_rate_limit(client_id, tool)` |
| I-3 | Reads record activity (Q11) | `component-methods.md` C2: note that `require_plan_owner` also updates `last_activity` |
| I-4 | U1 can't import U3 or U4, so their exceptions are mapped through a registry; request IDs come from a request context (BR-ERR-4, BR-LOG-5) | `component-methods.md` C11: add `register_error(exc_type, code, message)` and `request_context(request_id, tool)` |
| I-5 | New exceptions (Q10, Q12) | `component-methods.md` C3: `create` raises `PlanLimitReached`; `save` raises `VersionConflict` or `NotFound`; `delete_idle` requires at least 1 day. C2: `revoke_key` raises `NotFound`. |
| I-6 | 20 plans per client (Q12) | **`requirements.md` FR-1.2**: add "A client can have at most 20 plans." **`stories.md` US-1.1**: add the criterion "Given a client with 20 plans, when the assistant starts another, then CourseFit asks the student to end one first and creates nothing." |
| I-7 | Failed authentications are throttled per address (Q7, C1) | **`requirements.md` NFR-2.8**: add "Repeated failed authentications from one source address (20 in 5 minutes) are refused for the rest of that window. The stored address hash is kept only for that window." US-6.1 already says "rate-limited": no change. |
| I-8 | What counts as activity (Q11) | **`stories.md` US-6.5**: change "Any activity resets the 30-day timer" to "Any tool call that names the plan, including reads, resets the 30-day timer." |
| I-9 | Revoked clients' plans expire normally (Q3) | `requirements.md` FR-1.4: consistent; no change needed |

## Question 18
When should these edits be applied?

A) Apply the `component-methods.md` edits (I-1 to I-5) now, with this design, because U5 and U6 are coding against those signatures in parallel. Add the requirement and story edits (I-6 to I-8) as rows to `inception-carry-back-plan.md`, so they're reviewed with the other carry-back changes. (Recommended)

B) Apply all of them now, with this design

C) Add all of them to `inception-carry-back-plan.md` and apply them after U3 Code Generation

D) Other (please describe after [Answer]: tag below)

[Answer]: A: apply the component-methods.md edits (I-1 to I-5) now, with this design. It's the interface source of truth, and the next owners (Uday for U5/U6, Sai for U4) will read it when they start. Fixing it now is a few lines, and it avoids a later mismatch with U1's real signatures. The requirements and stories edits (I-6 to I-8) go into the carry-back plan, to be reviewed with the other changes.
