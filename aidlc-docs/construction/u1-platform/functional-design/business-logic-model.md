# U1 Platform: Business Logic Model

This document shows how U1's components behave in each flow. The entities are in [domain-entities.md](domain-entities.md), and the rules (BR-…) are in [business-rules.md](business-rules.md). How the database is reached (pooling, injection of the connection) is decided in NFR Design.

---

## 1. Interfaces U1 provides

These differ from `component-methods.md` in a few places, marked **changed** or **new**. The proposed edit to that document is in the plan file (step 7).

```python
# C2 Access and Identity (coursefit_platform.access)
async def authenticate(bearer_token: str | None, source_ip: str | None) -> ClientId   # changed: source_ip (BR-AF)
async def check_rate_limit(client_id: ClientId, tool: ToolName) -> None               # changed: tool (BR-RL-1)
async def require_plan_owner(client_id: ClientId, plan_id: PlanId) -> None            # now also records activity (BR-OWN-4)
async def issue_key(label: str) -> IssuedKey
async def revoke_key(client_id: ClientId) -> None                                     # raises NotFound for an unknown client

# C3 Plan Store (coursefit_platform.plans): signatures unchanged
class PlanRepository(Protocol):
    async def create(self, client_id: ClientId, goal: Goal) -> Plan                   # raises PlanLimitReached
    async def get(self, client_id: ClientId, plan_id: PlanId) -> Plan | None
    async def list(self, client_id: ClientId) -> list[PlanListItem]
    async def save(self, plan: Plan, expected_version: int) -> Plan                   # raises VersionConflict, NotFound
    async def delete(self, client_id: ClientId, plan_id: PlanId) -> bool
    async def delete_idle(self, older_than: timedelta) -> int                         # older_than >= 1 day
class InMemoryPlanRepository(PlanRepository): ...                                     # same rules, for U5 and U6 tests

# C11 Observability (coursefit_platform.observability)
def get_logger(component: str) -> StructuredLogger
def error_boundary(fn) -> fn                                    # returns the result, or a ToolError
def register_error(exc_type: type[BaseException], code: ErrorCode,
                   message: str | Callable[[BaseException], str]) -> None              # new (BR-ERR-4)
def request_context(request_id: str, tool: ToolName | None) -> ContextManager[None]   # new (BR-LOG-5)
def emit_metric(name: str, value: float, dims: Mapping[str, str]) -> None
```

`ToolName` is a `Literal` of the 12 tool names from U0's tool input models.

---

## 2. The request chain (every tool call)

U6 runs this chain. U1 provides each step except the service call.

```mermaid
sequenceDiagram
    participant H as Host
    participant T as U6 tool
    participant A as C2 Access
    participant S as U5 service
    participant P as C3 Plan Store
    H->>T: tool call with bearer key
    T->>T: request_context(request_id, tool)
    T->>A: authenticate(token, source_ip)
    A-->>T: client_id
    T->>A: check_rate_limit(client_id, tool)
    T->>T: validate input with U0 model
    T->>A: require_plan_owner(client_id, plan_id)
    T->>S: call service
    S->>P: get(client_id, plan_id)
    S->>P: save(plan, expected_version)
    S-->>T: result
    T-->>H: result, or ToolError from error_boundary
```

Text alternative: inside `error_boundary` and a request context, the tool authenticates, checks the rate limit, validates its input, checks plan ownership (for tools with a plan ID), and calls the service. The service loads the plan and saves it once. Any exception at any step becomes a `ToolError`.

**Order and why**:
1. **Authenticate first**, so nothing else runs for an unknown caller.
2. **Rate limit before validation**, so floods of invalid requests still use up quota.
3. **Validate before ownership**, so a malformed plan ID never reaches the database.
4. **Ownership before the service**, so the service only ever sees plans the caller owns.

---

## 3. Flows

### 3.1 `authenticate(bearer_token, source_ip)`
```text
1. if source_ip: ip_key = sha256(normalize(source_ip))                       BR-AF-2
       if failures(ip_key, current 5-min window) >= 20:
           emit auth_ip_blocked; raise RateLimited                            BR-AF-3
2. if token missing or not matching ^cfk_[A-Za-z0-9_-]{43}$: fail             BR-AUTH-2
3. row = clients where key_hash = sha256(token) and revoked_at is null       BR-AUTH-3 (no cache)
4. if no row: fail
5. return row.id

fail:
   if source_ip: in one transaction, insert-or-increment (ip_key, window)
                 and delete rows from ended windows                         BR-AF-1, BR-AF-4
   log auth_failure; emit auth_failure                                       BR-AUTH-5
   raise Unauthenticated (same message for every cause)                      BR-AUTH-4
```

### 3.2 `check_rate_limit(client_id, tool)`
```text
buckets = [all_minute] + ([model_minute, model_day] if tool is model-backed)  BR-RL-1
in one transaction:
    delete this client's counter rows from ended windows                    BR-RL-5
    for each bucket, in the fixed order all_minute, model_minute, model_day:
        insert (client_id, bucket, current window, count 0) if absent      BR-RL-4
        read its count, locking the row
    if any count >= its limit: roll back; log and emit rate_limited(bucket); raise RateLimited   BR-RL-4
    else: increment every bucket and commit
```

**Why insert first**: the first request in a new window has no row to lock. If two requests only read, both would see no row, both would pass, and the limit could be exceeded. Inserting the row first (doing nothing if it already exists) means a row always exists to lock. A second request that tries the same insert waits until the first transaction commits or rolls back, and then locks the row and sees the up-to-date count. Locking in a fixed bucket order means two requests from the same client can't deadlock. If the call is refused, the rollback also removes any row it inserted, which is harmless.

### 3.3 `require_plan_owner(client_id, plan_id)`
```text
updated = UPDATE plans SET last_activity = now()
          WHERE id = plan_id AND client_id = client_id                      BR-OWN-4, BR-ACT-2
if updated: return
owner = SELECT client_id FROM plans WHERE id = plan_id
if owner exists (it belongs to someone else):
    log authz_denied(client_id, plan_id, tool); emit authz_denied            BR-OWN-2
raise NotFound
```
The usual case (the caller owns the plan) takes one statement.

### 3.4 Key issue and revoke (called by U7)
```text
issue_key(label):
    validate label                                                          BR-KEY-5
    key = "cfk_" + base64url(32 random bytes)                               BR-KEY-1
    insert client(id = uuid4, key_hash = sha256(key), label, created_at)
    log key_issued(client_id)            # never the key or label           BR-KEY-3
    return IssuedKey(client_id, key, label, created_at)

revoke_key(client_id):
    no row: raise NotFound
    set revoked_at = now() if it is null                                    BR-KEY-6
    log key_revoked(client_id)
```

### 3.5 Plans
```text
create(client_id, goal):
    in one transaction, locking the client row:                             BR-PL-2
        if count(plans for client) >= 20: raise PlanLimitReached
        insert plan(version 1, empty state, now, now)                       BR-PL-1
    return the Plan

save(plan, expected_version):
    require plan.version == expected_version                                BR-PL-6
    UPDATE plans SET state, requirement_id, selection_count,
                     version = expected_version + 1, last_activity = now()
    WHERE id = plan.id AND client_id = plan.client_id AND version = expected_version
    no row updated:
        plan exists for this client -> emit plan_version_conflict; raise VersionConflict   BR-PL-5
        otherwise                    -> raise NotFound
    return the stored Plan

get(client_id, plan_id): row scoped by client -> validate with U0 Plan, or raise StoredPlanInvalid   BR-PL-8
delete(client_id, plan_id): DELETE scoped by client -> rows removed > 0                            BR-PL-11
delete_idle(older_than): require >= 1 day; DELETE WHERE last_activity < now() - older_than; log count   BR-ACT-3..5
```

**How a retried selection stays safe (US-5.2)**: if the host sends the same `select_course` twice at the same time, both requests load version *n*. The first save writes version *n+1*. The second save finds version *n+1* and raises `VersionConflict`, and the host sees "please try again". A retry, or a repeat sent later, loads the new plan, and U3's idempotent `apply_selection` leaves the selections unchanged. Either way the credits are counted once.

### 3.6 `error_boundary(fn)`
```text
with timing:
    try: return await fn(...)
    except e:
        entry = registry lookup for type(e), walking up its base classes       BR-ERR-4
        if ValidationError: code invalid_input, message from paths            BR-ERR-3
        elif entry:         code and message from the entry                   BR-ERR-2
        else:               code internal, fixed message; log exception type and frames at error   BR-LOG-4
        log tool_error(code); emit tool_error(tool, code)                     BR-ERR-5
        return ToolError(code, message)
    finally: emit tool_latency_ms(tool)
```

### 3.7 Logging
`get_logger(component).info(event, **fields)` adds `timestamp`, `level`, `component`, and the request context. It then keeps only fields that are allow-listed and pass their type checks, records the names of anything dropped in `dropped_fields`, and writes one JSON line (BR-LOG-1, BR-LOG-2).

---

## 4. Testable properties (PBT-01)

The blocking rules for U1 are PBT-02 and PBT-03, with generators and settings from U0's shared Hypothesis strategies (PBT-07, PBT-08, PBT-09).

| # | Property | Kind | Rule | Test against |
|---|---|---|---|---|
| P1 | Any valid U0 `Plan` → stored row (columns and `state`) → `Plan` gives an equal plan | Round trip | PBT-02 | The pure row mapping, then the disposable Postgres |
| P2 | For any sequence of call times and tools, accepted calls per bucket and window never exceed the limit, and refused calls increment nothing | Invariant | PBT-03 | The pure window logic, and Postgres for a short sequence |
| P2c | For any starting count in the current window (including **no row yet**, the fresh-window case) and any number of concurrent calls from one client, the number accepted is exactly the room left under the limit, never more. P2 runs calls one after another, so it can't catch the race between two first requests. P2c is the property that covers it. | Invariant | PBT-03 | Postgres only, with concurrent sessions and a small number of Hypothesis examples, because the race needs real row locks |
| P3 | For any dictionary of fields with arbitrary names and string values, every output field is allow-listed and type-valid, and no input string from a non-allowed field appears anywhere in the output line | Invariant | PBT-03 | The pure log filter |
| P4 | For any exception with any message, `error_boundary` returns a `ToolError` whose message is one of the fixed messages or a validation-path message, and never contains the exception's message | Invariant | PBT-03 | Pure |
| P5 | For any two different clients and any plan of the first, the second's `get` returns `None`, `save` and `require_plan_owner` raise `NotFound`, and `delete` returns `False` | Invariant | PBT-03 | `InMemoryPlanRepository` and Postgres (the in-memory one acts as an oracle, PBT-05 advisory) |
| P6 | After *n* successful saves the version is *n + 1*, and a save with any other expected version raises `VersionConflict` without writing | Invariant | PBT-03 | Both repositories |
| P7 | Any key from `issue_key` matches BR-KEY-1, and `authenticate` returns its client until it's revoked, then raises `Unauthenticated` | Round trip | PBT-02 | Postgres |
| P8 | Any two IPv6 addresses with the same /64 prefix give the same `ip_key`, and different IPv4 addresses give different keys | Invariant | PBT-03 | Pure |

**Example tests** (complementing the properties):
- A revoked key fails on the very next request.
- At the start of a new minute, with no counter rows, 100 concurrent calls from one client accept exactly 60 (P2c's fixed regression case).
- The 21st `create` raises `PlanLimitReached`, and two concurrent creates at 19 plans produce exactly one success.
- `delete_idle(30 days)` keeps a plan exactly 30 days old and deletes one older by a second, and `delete_idle(1 hour)` raises `ValueError`.
- The 21st failure from one address is refused even with a valid key, and failure rows from an ended window are gone after the next write.
- A malformed token never reaches the `clients` lookup.
- A redaction test (unit-of-work.md "done when"): run a full `set_busy_blocks` and `say` request through the chain with a logger capture, and assert that the key, the busy block times, and the message text appear in no log line.
- Ownership isolation (unit-of-work.md "done when"): P5, plus `authz_denied` is logged when client B uses client A's plan ID.
