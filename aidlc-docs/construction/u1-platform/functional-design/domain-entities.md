# U1 Platform: Domain Entities

U1 owns three components: C2 Access and Identity (`coursefit_platform.access`), C3 Plan Store (`coursefit_platform.plans`), and C11 Observability (`coursefit_platform.observability`). It also owns the database schema (`coursefit_platform.db`). U1 imports only U0 (unit-of-work-dependency.md).

The decisions referenced here are Q1–Q17 in `aidlc-docs/construction/plans/u1-platform-functional-design-plan.md` and C1 in `u1-platform-functional-design-clarification-questions.md`. The rules (BR-…) are in [business-rules.md](business-rules.md), and the flows are in [business-logic-model.md](business-logic-model.md).

Types from U0 are used as is: `ClientId`, `PlanId`, `Plan`, `Goal`, `PlanListItem`, `ToolError`, `ErrorCode`.

---

## 1. Access (C2)

### Client
There is one record per issued key. A client has exactly one key, and issuing a new key creates a new client (Q2).

| Field | Type | Notes |
|---|---|---|
| `id` | `ClientId` (UUID4) | Generated at issue |
| `key_hash` | 32 bytes | SHA-256 of the full key string. Unique. The plaintext key is never stored (BR-KEY-2, Q1). |
| `label` | `str`, 1–64 characters | Operator's note, such as a first name. Never logged (Q17, BR-KEY-5). |
| `created_at` | aware `datetime`, UTC | |
| `revoked_at` | aware `datetime` \| `None` | Set once by `revoke_key`. Never cleared (BR-KEY-6). |

A client is **active** when `revoked_at` is null.

### IssuedKey (returned once by `issue_key`)
| Field | Type | Notes |
|---|---|---|
| `client_id` | `ClientId` | |
| `api_key` | secret string | `cfk_` plus 43 base64url characters (BR-KEY-1). Its `repr` and `str` are masked, so it can't be logged by accident. |
| `label` | `str` | |
| `created_at` | aware `datetime` | |

### RateLimitBucket
A fixed set of per-client counters (Q5, Q6):

| Bucket | Window | Limit | Applies to |
|---|---|---|---|
| `all_minute` | 1 minute | 60 | Every tool |
| `model_minute` | 1 minute | 10 | Model-backed tools: `say`, `get_recommendations`, `select_course`, `remove_course` |
| `model_day` | 1 UTC day | 300 | Same model-backed tools |

### RateLimitCounter
| Field | Type | Notes |
|---|---|---|
| `client_id` | `ClientId` | |
| `bucket` | `RateLimitBucket` | |
| `window_start` | aware `datetime`, UTC | The start of the fixed window, rounded down (BR-RL-2) |
| `count` | `int`, ≥ 0 | Accepted requests in this window |

### AuthFailureCounter
Counts failed authentications per source address (Q7, C1).

| Field | Type | Notes |
|---|---|---|
| `ip_hash` | 32 bytes | SHA-256 of the normalized source address (BR-AF-2). **This is not a privacy control**: the IPv4 space is small enough to hash every address, so the hash can be reversed. Short retention is the protection (BR-AF-4). |
| `window_start` | aware `datetime`, UTC | 5-minute fixed window |
| `count` | `int`, ≥ 0 | |

---

## 2. Plan Store (C3)

### StoredPlan (one database row per plan; Q9)
The U0 `Plan` is split into indexed columns and one JSON document.

| Column | Type | Source in `Plan` | Notes |
|---|---|---|---|
| `id` | UUID | `id` | Primary key |
| `client_id` | UUID | `client_id` | References `clients.id`. Never changes. |
| `version` | `int`, ≥ 1 | `version` | Starts at 1 on create and goes up by 1 on each save (BR-PL-4) |
| `term` | text | `term` | |
| `requirement_id` | text \| null | `goal.requirement_id` | A derived copy for `list`. Rewritten on every save and never read back into the plan. |
| `selection_count` | `int` | `len(selections)` | A derived copy, the same way |
| `state` | JSON | `catalog_year`, `goal`, `busy`, `constraints`, `preferences`, `assumption_overrides`, `interview`, `selections` | Serialized by the U0 models. Validated by the U0 `Plan` model on every read (BR-PL-8). |
| `created_at` | aware `datetime`, UTC | `created_at` | |
| `last_activity` | aware `datetime`, UTC | `last_activity` | Set by the database clock (BR-ACT-1) |

The columns are authoritative for `id`, `client_id`, `version`, `term`, `created_at`, and `last_activity`. `state` holds everything else.

---

## 3. Observability (C11)

### LogEvent
One JSON object per line. Only the allow-listed fields below can appear (Q14, BR-LOG-1).

| Field | Type | Notes |
|---|---|---|
| `timestamp` | ISO 8601, UTC | Added by the logger |
| `level` | `debug`, `info`, `warning`, or `error` | |
| `request_id` | `str` | From the request context (BR-LOG-5) |
| `component` | `str` | From `get_logger(component)` |
| `event` | `str` | snake_case identifier, up to 64 characters, such as `authz_denied` |
| `tool` | one of the 12 tool names | |
| `client_id`, `plan_id` | UUID | Logged as is (Q15). Dropped if the value isn't a UUID. |
| `error_code` | `ErrorCode` | |
| `latency_ms` | number | |
| `deleted_count`, `result_count`, `question_count`, `weekly_count`, `dated_count`, `selection_count`, `applied_count` | `int` | Counts only. `applied_count` (migrations applied) was added in Code Generation. |
| `sqlstate` | five-character Postgres error code | Added in Code Generation, for database errors. A code, never the error's text. |
| `verified_count`, `unverified_count`, `removed_count` | `int` | Counts only. Added in U2 C4 Code Generation (2026-12-14) for the `catalog_rules_loaded` event (C4-NFR-O1). |
| `term`, `outcome`, `reason`, `subject` | `SP27`; `swapped` / `failed_kept_previous` / `already_running`; a short snake_case code; a roster subject code such as `INFO` | Added in U2 C5 Code Generation (2026-12-14) for roster refresh and cache events (NFR-C5-M1 to M4). Public codes only. |
| `snapshot_id`, `course_count`, `subject_count`, `failed_count`, `skipped_count`, `carried_count`, `request_count` | `int` | Counts only. Added in U2 C5 Code Generation (2026-12-14). |
| `rules_sha256` | `sha256:` plus 64 lowercase hex characters | The SHA-256 of the rule file's bytes, so a deploy can be traced to a rule file version. Added in U2 C4 Code Generation (2026-12-14, C4-NFR-O1). |
| `http_method`, `http_path`, `http_status`, `mcp_method`, `sdk_logger` | `GET`/`POST`/`DELETE`/`OPTIONS`/`other`; `/mcp` or `other`; an integer 100–599; `initialize`/`notifications/initialized`/`tools/list`/`tools/call`/`ping`/`other`; a logger name matching `^mcp(\.[a-z_]+)*$` | Added in U6 Code Generation (2026-12-16, I-U1-1) for the `http_request` access-log event and the `sdk_log` bridge. Fixed sets only: no paths, query strings, headers or bodies. |
| `model_id` | `str`, up to 100 characters | |
| `model_task`, `model_outcome` | Fixed U4 task and attempt outcome values | Model attempt events |
| `input_tokens`, `output_tokens` | Nonnegative integers | Included when reported by the provider |
| `cost_usd` | number | |
| `used_fallback` | `bool` | |
| `bucket` | `RateLimitBucket`, or `auth_failures` | `auth_failures` is the failed-login block: `RateLimited("auth_failures")` from `authenticate` (Code Generation) |
| `exception_type` | `str` | The class name only |
| `exception_frames` | list of `module:function:line` | Code locations only, with no message and no local values |
| `dropped_fields` | list of `str` | Names of fields the filter removed. Names come from code, never from data. |

### Metric
| Name | Value | Dimensions | Emitted when |
|---|---|---|---|
| `auth_failure` | 1 | none | An authentication fails (alarm source, NFR-2.8) |
| `auth_ip_blocked` | 1 | none | A request is refused because its address crossed the failure threshold |
| `authz_denied` | 1 | `tool` | A client names a plan that another client owns (alarm source, US-6.3) |
| `rate_limited` | 1 | `bucket` | A per-client limit refuses a request |
| `tool_error` | 1 | `tool`, `error_code` | `error_boundary` returns a `ToolError` |
| `tool_latency_ms` | ms | `tool` | Every tool call |
| `plan_version_conflict` | 1 | `tool` | `save` finds a stale version |
| `plans_deleted_idle` | n | none | The idle cleanup finishes |
| `model_latency_ms`, `model_cost_usd` | ms, USD | `model_id` | U4 reports a model call |
| `roster_refresh_outcome` | 1 | `outcome`, `term` | A roster refresh ends (U2 C5; alarm source: two non-`swapped` in a row) |
| `roster_refresh_requests`, `roster_refresh_failed_subjects`, `roster_refresh_skipped_classes` | n | `term` | A roster refresh ends (U2 C5) |
| `roster_refresh_duration_ms`, `roster_cache_load_ms` | ms | `term` | A refresh ends; a Lambda instance loads the roster cache (U2 C5) |
| `roster_snapshot_age_hours` | hours | `term` | After a swap and on each cache load (U2 C5; alarm source: over 36) |

Metric names and dimension keys come from this fixed set (BR-MET-1). How metrics reach CloudWatch is decided in NFR Design.

### Request context
`request_id` and `tool` for the current request, held in a context variable that the logger reads (BR-LOG-5).

---

## 4. Exceptions raised by U1

Each one maps to a U0 `ErrorCode` in `error_boundary` (BR-ERR-1).

| Exception | Raised by | `ErrorCode` |
|---|---|---|
| `Unauthenticated` | `authenticate` | `unauthenticated` |
| `RateLimited` | `authenticate` (address blocked), `check_rate_limit` | `rate_limited` |
| `NotFound` | `require_plan_owner`, `PlanRepository.save`, `revoke_key` | `not_found` |
| `PlanLimitReached` | `PlanRepository.create` | `invalid_input` |
| `VersionConflict` | `PlanRepository.save` | `invalid_input` (Q10) |
| `StoredPlanInvalid` | `PlanRepository.get` (stored JSON fails U0 validation) | `internal` |

---

## 5. Database schema (logical)

```mermaid
erDiagram
    CLIENTS ||--o{ PLANS : owns
    CLIENTS ||--o{ RATE_LIMIT_COUNTERS : counts
    CLIENTS {
        uuid id PK
        bytes key_hash UK
        text label
        timestamptz created_at
        timestamptz revoked_at
    }
    PLANS {
        uuid id PK
        uuid client_id FK
        int version
        text term
        text requirement_id
        int selection_count
        json state
        timestamptz created_at
        timestamptz last_activity
    }
    RATE_LIMIT_COUNTERS {
        uuid client_id PK
        text bucket PK
        timestamptz window_start PK
        int count
    }
    AUTH_FAILURE_COUNTERS {
        bytes ip_hash PK
        timestamptz window_start PK
        int count
    }
```

Text alternative: `clients` (primary key `id`, unique `key_hash`) owns many `plans` and many `rate_limit_counters`, both referencing `clients.id`. `auth_failure_counters` stands alone, keyed by `ip_hash` and `window_start`, because a failed request has no client.

| Table | Indexes besides the primary key | Delete behavior |
|---|---|---|
| `clients` | unique `key_hash` | Never deleted. Revocation sets `revoked_at` (Q2, Q3). |
| `plans` | `(client_id, last_activity desc)` for `list`; `(last_activity)` for `delete_idle` | Hard delete by `delete` or `delete_idle`. The foreign key to `clients` restricts deletes. |
| `rate_limit_counters` | none | Expired windows are deleted by `check_rate_limit` (BR-RL-5) |
| `auth_failure_counters` | none | Expired windows are deleted on every write (BR-AF-4) |

The migration bookkeeping table and the migration tool are chosen in NFR Requirements.
