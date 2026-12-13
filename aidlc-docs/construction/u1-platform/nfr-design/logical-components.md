# U1 Platform: Logical Components

These are the parts of `packages/coursefit-platform`, what each owns, and how other units get them. Patterns are in [nfr-design-patterns.md](nfr-design-patterns.md). Decisions Q1–Q10 are in `aidlc-docs/construction/plans/u1-platform-nfr-design-plan.md`.

Interfaces marked **new** or **changed** are proposed for `component-methods.md` in the plan's step 7. Those used by Uday and Aryan are marked **[confirm: …]**.

---

## 1. Wiring

```mermaid
flowchart TB
    U6["U6 handler and tools"]
    U5["U5 services"]
    U2["U2 roster refresher"]
    U7["U7 admin commands"]
    P["Platform"]
    A["Access (C2)"]
    R["PlanRepository (C3)"]
    D["Database"]
    S["SecretsProvider"]
    M["MigrationRunner"]
    O["Observability (C11)"]
    U6 --> P
    U5 --> P
    U2 --> P
    U7 --> P
    P --> A
    P --> R
    P --> D
    A --> D
    R --> D
    D --> S
    M --> D
    A --> O
    R --> O
    D --> O
```

Text alternative: U6, U5, U2, and U7 each get a `Platform` object. The platform holds Access (C2), the `PlanRepository` (C3), and the `Database`. Access and the repository use the database, which gets its credentials from `SecretsProvider`. The migration runner also uses the database. Access, the repository, and the database write logs and metrics through Observability (C11).

**One `Platform` per Lambda instance** (Q9). U6 builds it once at startup and passes it to services. There is no global instance, so tests can build as many as they need.

---

## 2. Components

### Platform (`coursefit_platform.platform`) — **new** **[confirm: Uday, T-4]**
| | |
|---|---|
| **Owns** | Building and holding the instance's U1 objects |
| **Interface** | `Platform.create(settings: PlatformSettings) -> Platform` (synchronous: it doesn't connect)<br>`await platform.begin_invocation()`: call first in every invocation, inside the running loop; runs `Database.ensure_ready()` and sets nothing else<br>`platform.access: Access`, `platform.plans: PlanRepository`, `platform.db: Database`<br>`Platform.for_tests(plans=InMemoryPlanRepository(), access=FakeAccess(...))`: no database<br>`Platform.for_database(db)`: builds on an existing `Database` (tests against a disposable Postgres, local tools) *(Code Generation, 2026-12-12)* |
| **Used by** | U6 (MCP and job handlers), U5 services (passed in), U2's refresher (`platform.db`), U7 |

### PlatformSettings (`coursefit_platform.settings`)
| | |
|---|---|
| **Owns** | Reading configuration from the environment once |
| **Fields** | `db_secret_arn`, `aws_region` (from `AWS_REGION` or `AWS_DEFAULT_REGION`), `migrator: bool`. `PlatformSettings.from_env()` reads `COURSEFIT_DB_SECRET_ARN`; `from_env(migrator=True)` reads `COURSEFIT_MIGRATOR_SECRET_ARN` into the same `db_secret_arn` field and makes `Platform.create` connect with the migrator profile. *(Code Generation, 2026-12-12)* The RDS certificate bundle isn't a setting: it's the packaged constant `RDS_CA_BUNDLE` in `coursefit_platform.db.database`, checked by a SHA-256 test (CG Question 2). |
| **Rule** | A missing required variable fails at startup with a clear message naming the variable, never its value |

### SecretsProvider (`coursefit_platform.db.secrets`)
| | |
|---|---|
| **Owns** | Reading and caching the database secret with boto3 (Q6, Q7) |
| **Interface** | `await get(force_refresh: bool = False) -> DbCredentials` (the password is masked) |
| **Rule** | One read per instance, plus one forced re-read after an authentication failure |

### Database (`coursefit_platform.db`) — **new** **[confirm: Uday, T-4; Aryan, T-2]**
| | |
|---|---|
| **Owns** | The single connection, its checks, reconnects, loop tracking, and transactions (sections 1–3 of the patterns) |
| **Interface** | `Database(credentials: CredentialSource, *, profile="request" \| "migrator" \| "bootstrap", sslmode="verify-full" \| "disable", ca_file=RDS_CA_BUNDLE)`: only tests against a local container pass `sslmode="disable"`; only the `request` profile sets the 2 s startup options *(Code Generation, 2026-12-12)*<br>`await ensure_ready()` (called through `begin_invocation`)<br>`db.transaction(timeouts: JobTimeouts \| None = None, deadline: timedelta \| None = None)`: async context manager. `timeouts` and `deadline` go together; both are required for a job transaction.<br>`await db.execute(sql, params) -> int` (the row count), `await db.fetch_one(...)`, `await db.fetch_all(...)`: thin helpers over the connection, with parameters always bound<br>`await db.execute_script(script)`: trusted SQL shipped in the package (migrations, bootstrap), no parameters *(Code Generation, 2026-12-12)*<br>`JobTimeouts(statement, lock, idle_in_transaction)`: a frozen value object that validates against the deadline (U1-NFR-T7) |
| **Used by** | Access, PostgresPlanRepository, MigrationRunner, U2 (roster tables and refresh), U6's cleanup handler (through `platform.plans.delete_idle`) |

### MigrationRunner (`coursefit_platform.db.migrate`)

Named `migrate`, not `migrations`, because `db/migrations/` is the folder of SQL files *(Code Generation, 2026-12-12)*. The local command is `python -m coursefit_platform.db migrate`; `python -m coursefit_platform.db bootstrap` runs the one-time role setup (handoff open item B).
| | |
|---|---|
| **Owns** | Applying `migrations/NNNN_*.sql` in order and recording them in `schema_migrations` (U1-NFR-M1 to M4) |
| **Interface** | `await run_migrations(db: Database) -> list[str]` (the versions applied, empty if none). U6's `migrate_handler` and a local command call it. |
| **Rule** | Each migration runs in its own transaction, with the migrator role. It's idempotent. |

### Access (C2, `coursefit_platform.access`) — **changed: functions become methods** **[confirm: Uday, T-4]**
| | |
|---|---|
| **Owns** | Key issue and revoke, authentication, the failed-login throttle, per-client rate limits, ownership |
| **Interface** | `await access.authenticate(bearer_token, source_ip) -> ClientId`<br>`await access.check_rate_limit(client_id, tool)`<br>`await access.require_plan_owner(client_id, plan_id)`<br>`await access.issue_key(label) -> IssuedKey`<br>`await access.revoke_key(client_id)`<br>The signatures are the ones already in `component-methods.md` C2; only the call form changes. |
| **Internal parts** | `KeyHasher` (format, generation, SHA-256), `FailedAuthThrottle` (BR-AF), `RateLimiter` (BR-RL), `OwnershipGuard` (BR-OWN) |
| **Test double** | `FakeAccess(tokens: Mapping[str, ClientId] \| None = None, *, plans: InMemoryPlanRepository \| None = None, max_calls: int \| None = None)`: in-memory, with the same exceptions; ownership checks go through `plans`; no rate limit unless `max_calls` is set (then `all_minute` after that many calls) *(Code Generation, 2026-12-12)* |

### PlanRepository (C3, `coursefit_platform.plans`)
| | |
|---|---|
| **Owns** | Plan storage (BR-PL, BR-ACT) |
| **Implementations** | `PostgresPlanRepository(db)`; `InMemoryPlanRepository(clock=...)` (the clock is replaceable, to test idle deletion *(Code Generation, 2026-12-12)*), which passes the same ownership and version tests (U1-NFR-Q5) |
| **Interface** | Unchanged from `component-methods.md` C3 |

### Observability (C11, `coursefit_platform.observability`)
| | |
|---|---|
| **Owns** | Logging setup, the allow-list filter, the JSON formatter, the request context, EMF metrics, the error registry, `error_boundary` |
| **Interface** | `configure_logging()` (once per instance; replaces root handlers), `get_logger(component)`, `request_context(request_id, tool)`, `emit_metric(name, value, dims)`, `register_error(...)`, `error_boundary(fn)` |
| **Note** | These stay module-level functions, because Python's logging is per process anyway. They hold no database. The logging module is `observability/logs.py`, not `logging.py`, so it doesn't shadow the standard library *(Code Generation, 2026-12-12)*. |

---

## 3. Per-invocation sequence (MCP Lambda)

```mermaid
sequenceDiagram
    participant L as Lambda runtime
    participant H as U6 handler
    participant P as Platform
    participant D as Database
    L->>H: invoke (same event loop as before)
    H->>H: request_context(request_id, tool)
    H->>P: begin_invocation()
    P->>D: ensure_ready()
    D->>D: loop check, then SELECT 1 or reconnect
    H->>P: access.authenticate, check_rate_limit, require_plan_owner
    H->>H: service call using platform.plans
    H-->>L: result or ToolError (error_boundary)
```

Text alternative: on each invocation, on the instance's one event loop, the handler sets the request context, calls `begin_invocation` (which checks or reopens the connection), runs the access checks and the service, and returns the result or a `ToolError`.

---

## 4. What other units need to know

| Unit | What it uses | Confirmation |
|---|---|---|
| U6 (Uday) | `Platform.create` at startup; `begin_invocation` first in every invocation; **one event loop per instance**; `configure_logging` at startup; `register_error` for U3 and U4 exceptions | T-3, T-4 |
| U5 (Uday) | Services receive the `Platform` (or just `platform.plans`); tests use `Platform.for_tests` | T-4 |
| U2 (Aryan) | `platform.db` for roster tables; `db.transaction(timeouts=JobTimeouts(...), deadline=...)` for the snapshot write; fetch everything before opening it | T-1, T-2 |
| U7 (Saksham) | `platform.access.issue_key` and `revoke_key`, run with `asyncio.run` | — |
| U6 infrastructure (Aditya) | No change to the handoff apart from: the connection opens on the first invocation, and boto3 is bundled | — |
