# CourseFit Component Methods

These signatures describe interfaces only. Detailed business rules come later in Functional Design, per unit. Types are Pydantic models or frozen dataclasses, named in `PascalCase`. "Plan" is the persisted planning session.

---

## C1 — MCP Interface

The U6 AWS runtime requires `COURSEFIT_PRIMARY_MODEL`. Its optional `COURSEFIT_FALLBACK_MODEL` environment variable is supplied only when a fallback model ID is configured.

Every tool runs through the same chain: `authenticate` → `check_rate_limit` → validate the input schema → (for tools with a plan) `require_plan_owner` → call the service → `error_boundary`.

| # | Tool | Input | Output | Stories |
|---|---|---|---|---|
| 1 | `list_requirements` | `catalog_year: str = "2026-27"` | `list[RequirementSummary]` (id, program, category, catalog_year, source_url) | US-1.2 |
| 2 | `start_plan` | `term: Literal["SP27"]`, `target_credits: int`, `per_course_credit_limit: int \| None`, `requirement_id: str \| None` | `PlanSummary` | US-1.1, 1.3 |
| 3 | `update_goal` | `plan_id`, `target_credits?`, `per_course_credit_limit?`, `requirement_id?` (use `null` to clear) | `PlanSummary` | US-1.3 |
| 4 | `set_busy_blocks` | `plan_id`, `weekly: list[WeeklyBlockIn]`, `dated: list[DatedBlockIn]` (size limits; extra fields are rejected) | `BusyBlocksSummary` (counts, active date range) | US-2.1, 2.3 |
| 5 | `say` | `plan_id`, `message: str` (max length) | `TurnResult` | US-2.4, 2.5, 3.1–3.3, 4.5 |
| 6 | `get_recommendations` | `plan_id` | `TurnResult` (kind `results` or `conflict`) | US-3.3, 4.1, 4.2, 4.4, 4.6 |
| 7 | `list_section_options` | `plan_id`, `course_id` | `list[SectionCombination]` | US-4.3 |
| 8 | `select_course` | `plan_id`, `course_id`, `combination_id`, `credits: int \| None` | `SelectionResult` (plan summary plus refreshed `TurnResult`) | US-5.1–5.3 |
| 9 | `remove_course` | `plan_id`, `course_id` | `SelectionResult` | US-5.4 |
| 10 | `list_plans` | — | `list[PlanListItem]` | US-6.2 |
| 11 | `get_plan` | `plan_id` | `PlanDetail` (goal, busy-block counts, constraints, preferences, assumptions, selections, pending question) | US-6.2 |
| 12 | `end_plan` | `plan_id` | `{deleted: true}` | US-6.4 |

**`TurnResult`** is a discriminated union on `kind`:
- `question`: `{question, why_it_matters, questions_asked, interpretation_notes}` (`interpretation_notes` added by I-U0-1, U5 FD Q3: optional, default empty, at most 10; its own commit in the U5 PR, for Aryan's review)
- `results`: `{recommendations: list[Recommendation] (≤5), interpretation_notes, can_refine: bool}`
- `conflict`: `{blocking_constraints: list[BlockingConstraint], suggestions}`
- `ack`: `{interpretation_notes}`. U5 returns it from `select_course` and `remove_course` when the credit target is met, or when the shortlist couldn't be refreshed after a saved selection (U5 FD Q4, Q5). A `say` message that only edits constraints or overrides returns refreshed results, not `ack` (U5 FD Q2).

**`Recommendation`** has these fields:
- `course_id`, `subject`, `number`, `title`, `credits`, `assumed_credits`
- `recommended_combination: SectionCombination`, `other_feasible_count`
- `matched_requirement`
- `explanation`, `evidence_quotes`, `tradeoffs`
- `assumptions: list[Assumption]`
- `prerequisite_text`, `restriction_text` (labeled not checked)
- `is_async`

**Errors**: one generic `ToolError{code, message}` for all tools. Codes: `unauthenticated`, `rate_limited`, `not_found` (also used for plans the caller doesn't own), `invalid_input`, `infeasible_selection`, `model_unavailable`, `internal`.

> **Update (U6 NFR Design, 2026-12-15):** the chain is split across two U6 components (design in `aidlc-docs/construction/u6-mcp-server/nfr-design/`).
> - `HttpGate` authenticates **every** HTTP request before MCP, including `initialize` and `tools/list` (Q2). It also enforces the 256 KB body limit.
> - `ToolDispatcher` runs on the SDK's low-level `Server` (Q1; `MCPServer`, formerly FastMCP, is not used). It runs `check_rate_limit` → validate the U0 input model → `require_plan_owner` → the U5 service → `error_boundary`.
> - A validation error returns `invalid_input` naming at most 5 field paths and never values.
> - Results and `ToolError`s are both returned as `CallToolResult`, with the JSON in `structuredContent` and in one text item. `isError` is true for a `ToolError`.
> - Model-backed tools pass `deadline = monotonic() + 55`.

> **Update (U6 Code Generation, 2026-12-16):** implemented in `apps/mcp-server` (`coursefit_server`).
> - Tools whose result is a list return `{"items": [...]}`, because MCP's `structuredContent` must be an object.
> - `list_section_options` returns `{"combinations": [...], "total": n}`.
> - The body of an SDK error response is replaced with a generic JSON-RPC error.
> - Details: `aidlc-docs/construction/u6-mcp-server/nfr-design/logical-components.md` §6.

---

## Platform and shared database (U1)

> **Update (U1 NFR Design, 2026-12-12):** added as I-12 and I-13, and confirmed by Aryan Patel (U2, T-2) and Uday Tyagi (U5 and U6, T-4) on 2026-12-12. Design: `aidlc-docs/construction/u1-platform/nfr-design/`.

> **Update (U1 Code Generation, 2026-12-12):** additions only, nothing existing removed: `Platform.for_database(db)`; the `Database` constructor; `Database.execute` returns the row count; `Database.execute_script` for packaged SQL. `run_migrations` lives in `coursefit_platform.db.migrate`. The test doubles are in `coursefit_platform.testing`: `InMemoryPlanRepository(clock=...)` and `FakeAccess(tokens, *, plans=None, max_calls=None)`. Details: `aidlc-docs/construction/u1-platform/nfr-design/logical-components.md`.

```python
class Platform:                                                            # one per Lambda instance; no global instance
    @classmethod
    def create(cls, settings: PlatformSettings) -> "Platform"              # synchronous; does not connect
    async def begin_invocation(self) -> None                               # call first in every invocation, on the instance's one event loop
    access: Access                                                         # C2, as methods
    plans: PlanRepository                                                  # C3
    db: Database
    @classmethod
    def for_tests(cls, *, plans: PlanRepository, access: Access) -> "Platform"   # e.g. InMemoryPlanRepository(), FakeAccess(tokens)
    @classmethod
    def for_database(cls, db: Database) -> "Platform"                    # added in U1 Code Generation: an existing Database (tests, local tools)

# coursefit_platform.db
class Database:
    def __init__(self, credentials: CredentialSource, *, profile: Literal["request", "migrator", "bootstrap"] = "request",
                 sslmode: Literal["verify-full", "disable"] = "verify-full", ca_file: Path = RDS_CA_BUNDLE)   # U1 CG
    async def ensure_ready(self) -> None                                   # loop check, SELECT 1 or reconnect once
    def transaction(self, timeouts: JobTimeouts | None = None,
                    deadline: timedelta | None = None) -> AsyncContextManager[None]   # job limits via SET LOCAL; both or neither
    async def execute(self, sql: str, params: Sequence[object] = ()) -> int    # the row count (U1 CG; was None)
    async def execute_script(self, script: str | sql.Composed) -> None        # U1 CG: trusted packaged SQL only (migrations, bootstrap)
    async def fetch_one(self, sql: str, params: Sequence[object] = ()) -> Row | None
    async def fetch_all(self, sql: str, params: Sequence[object] = ()) -> list[Row]
    async def copy_rows(self, table: str, columns: Sequence[str],
                        rows: Iterable[Sequence[object]]) -> int             # added in U2 C5 CG: COPY FROM STDIN, identifiers quoted; the row count
@dataclass(frozen=True)
class JobTimeouts:                                                         # each > 0; statement and idle < deadline
    statement: timedelta
    lock: timedelta
    idle_in_transaction: timedelta
async def run_migrations(db: Database) -> list[str]                        # coursefit_platform.db.migrate; versions applied; idempotent; migrator role
```

## C2 — Access and Identity

Called as methods of `platform.access`. The signatures below are unchanged.

```python
async def authenticate(bearer_token: str | None,
                       source_ip: str | None) -> ClientId                    # raises Unauthenticated; RateLimited if the address has 20+ failures in 5 min
async def check_rate_limit(client_id: ClientId, tool: ToolName) -> None      # raises RateLimited; model-backed tools have extra limits
async def require_plan_owner(client_id: ClientId, plan_id: PlanId) -> None   # raises NotFound (never reveals existence); also updates last_activity
async def issue_key(label: str) -> IssuedKey                                 # plaintext key returned once; only the hash is stored
async def revoke_key(client_id: ClientId) -> None                            # idempotent; raises NotFound for an unknown client
async def list_clients() -> list[ClientInfo]                                 # U7 FD Q5: client_id, label, created_at, revoked_at; never the hash
```

> **Update (U7 Functional Design, 2026-12-14):** `list_clients` added for `coursefit-admin keys list`, so a leaked key can be revoked even if its client ID was lost. It is implemented in the Postgres access service and in `FakeAccess`. Design: `aidlc-docs/construction/u7-admin-cli/functional-design/domain-entities.md` §5.

> **Update (U1 Functional Design, 2026-12-12):** `authenticate` takes `source_ip` for failed-login throttling, `check_rate_limit` takes the tool name, and `require_plan_owner` records activity on the plan (so reads reset the 30-day timer). Rules: `aidlc-docs/construction/u1-platform/functional-design/business-rules.md`.

## C3 — Plan Store

```python
class PlanRepository(Protocol):
    async def create(self, client_id: ClientId, goal: Goal) -> Plan        # raises PlanLimitReached (20 per client)
    async def get(self, client_id: ClientId, plan_id: PlanId) -> Plan | None
    async def list(self, client_id: ClientId) -> list[PlanListItem]
    async def save(self, plan: Plan, expected_version: int) -> Plan        # optimistic concurrency; updates last_activity; raises VersionConflict or NotFound
    async def delete(self, client_id: ClientId, plan_id: PlanId) -> bool
    async def delete_idle(self, older_than: timedelta) -> int              # older_than must be at least 1 day
```

Available as `platform.plans`. U1 also ships an `InMemoryPlanRepository` with the same rules, for tests in other units.

The `Plan` aggregate holds:
- `id`, `client_id`, `version`, `term`, `catalog_year`, `goal`
- `busy: BusySet`, `constraints: list[Constraint]`, `preferences: Preferences`
- `assumption_overrides`, `interview: InterviewState` (answers, pending question, count)
- `selections: list[Selection]`
- `last_activity`

## C4 — Catalog Rules

```python
class RuleCatalog(Protocol):
    def list_supported(self, catalog_year: str) -> list[RequirementSummary]
    def get(self, requirement_id: str) -> RequirementRule | None            # verified only
    def eligible_course_ids(self, rule: RequirementRule) -> set[CourseKey]
    def match(self, rule: RequirementRule, course: Course,
              overrides: Mapping[str, bool]) -> RuleMatch                     # matched?, assumptions
def load_rule_file(path: Path) -> RuleFile                                    # validates schema; fail closed (RuleFileError)
def dump_rule_file(rule_file: RuleFile) -> str                                # canonical YAML, byte-stable
class FileRuleCatalog(RuleCatalog):                                           # keeps verified rules only
    @classmethod
    def from_file(cls, path: Path) -> "FileRuleCatalog"                     # built once per instance by U6 at cold start
    @classmethod
    def from_rules(cls, rules: Iterable[RequirementRule]) -> "FileRuleCatalog"   # tests; keeps verified rules
# offline: reads browser-saved HTML, never fetches (catalog.cornell.edu blocks automated requests)
def scrape_program(html: str, source_url: str, program: ProgramId) -> list[CandidateRule]   # deterministic for same HTML
def merge_candidates(existing: RuleFile, program: ProgramId,
                     candidates: list[CandidateRule]) -> tuple[RuleFile, MergeReport]
def scrape_into_file(html_path: Path, program: ProgramId, rules_path: Path) -> MergeReport  # U7's `catalog scrape` body
def check_rule_file(rule_file: RuleFile) -> RuleFileCheck                     # U7's `catalog check` body: BR-C4-LD-9 (2-3 verified per program)
```

*Updated 2026-12-14 in U7 Functional Design (Q6): `check_rule_file` is the one implementation of BR-C4-LD-9. U7's `catalog check` and the C4 rule-file test both call it. It lives in C4 because a package can't import an app. `RuleFileCheck` holds per-program verified and unverified counts and a problem code (`too_few_verified`, `too_many_verified`, or none).*

*Updated 2026-12-13 in U2 C4 Functional Design: `scrape_program` takes saved HTML instead of a URL; added `merge_candidates`, `dump_rule_file`, `FileRuleCatalog`; verified-only filtering moved from `load_rule_file` to `FileRuleCatalog`. `RuleCatalog` itself is unchanged. NFR Design (2026-12-13) added `FileRuleCatalog.from_rules` for tests. Code Generation Step 9 (2026-12-14) listed `scrape_into_file`, which the Code Generation plan names: it reads a saved page (at most 5 MiB, strict UTF-8), scrapes, merges, and writes the file canonically. See `aidlc-docs/construction/u2-cornell/c4-catalog/functional-design/business-logic-model.md`.*

## C5 — Roster Data

```python
# coursefit_cornell.roster
class RosterClient:                                   # httpx, ≤1 request/s, 2 retries; refresh job only
    def __init__(self, http: httpx.AsyncClient | None = None, limiter: RateLimiter | None = None, ...)
    async def subjects(self, roster: str) -> list[str]
    async def search_classes(self, roster: str, subject: str) -> list[Mapping[str, Any]]   # raw class objects
def parse_raw_class(obj: Mapping[str, Any]) -> RawClass                       # MappingError(bad_raw) per class
def map_class(raw: RawClass, field_map: FieldMap = SP27_FIELD_MAP, term: Term = "SP27") -> Course
class RosterRepository(Protocol):                     # reads come from the cached snapshot; never call Cornell
    async def all_courses(self, term: str) -> list[Course]
    async def get_course(self, term: str, course_id: str) -> Course | None
    async def resolve_cross_listing(self, term: str, key: CourseKey) -> str | None
    async def linked_listings(self, term: str, course_id: str) -> list[Course]   # other listings of the same course
    async def snapshot_info(self, term: str) -> SnapshotInfo | None
    async def replace_snapshot(self, term: str, courses: Sequence[Course], carry_forward_subjects: Sequence[str] = (), *,
                               skipped_classes: int = 0, subject_count: int | None = None,
                               deadline: timedelta = ...) -> SnapshotInfo       # atomic swap
class PostgresRosterRepository(RosterRepository): def __init__(self, db: Database)   # per-instance cache by snapshot ID
class InMemoryRosterRepository(RosterRepository): def __init__(self, courses: Iterable[Course] = (), term: str = "SP27")
class RosterRefresher:
    def __init__(self, client: RosterSource, repository: RosterRepository, *, lock: RefreshLock | None = None,
                 field_map: FieldMap = SP27_FIELD_MAP, clock: Callable[[], float] = time.monotonic)
    async def refresh(self, term: Term = "SP27", *, deadline: timedelta) -> RefreshReport   # counts only; keeps previous snapshot on failure
class AdvisoryLock(RefreshLock): def __init__(self, db: Database)            # production; NullLock for tests
```

*Updated 2026-12-14 in U2 C5 Functional Design and Code Generation (Team Standing Rule 2):*
- *`get_course` no longer calls Cornell on a miss (FR-7.3 as changed).*
- *`search_classes` returns raw objects, parsed one by one with `parse_raw_class`, so one bad class can't fail its subject.*
- *Added `linked_listings` and `snapshot_info`.*
- *`replace_snapshot` takes carry-forward subjects and the refresh counts.*
- *`refresh` takes the job's `deadline`.*
- *The lock is pluggable.*
- *Course IDs are `str` (U0 `CourseId` pattern).*

*See `aidlc-docs/construction/u2-cornell/c5-roster/functional-design/domain-entities.md` and carry-back rows 18 and 20.*

## C6 — Scheduling Engine (pure)

```python
def expand_busy(busy: BusySet, term_window: DateRange, tz: ZoneInfo) -> list[Interval]
def expand_meetings(section: Section, term_window: DateRange, tz: ZoneInfo) -> list[Interval]
def overlaps(a: Interval, b: Interval) -> bool                                # exclusive end
def enumerate_combinations(course: Course) -> list[SectionCombination]
def check_combination(combo: SectionCombination, blocked: BlockedTime) -> FitResult   # ok | conflicts[]
def feasible_combinations(course: Course, blocked: BlockedTime) -> list[SectionCombination]
def blocked_time(plan: Plan, courses_by_id: Mapping[CourseId, Course], term_window: DateRange) -> BlockedTime
def credit_fit(course: Course, remaining: int, per_course_limit: int | None) -> CreditFit  # assumed credits or reason
def apply_selection(plan: Plan, selection: Selection, course: Course) -> Plan  # idempotent; raises InfeasibleSelection
def remove_selection(plan: Plan, course_id: CourseId) -> Plan
def remaining_credits(plan: Plan) -> int
def explain_infeasibility(candidates: list[Course], blocked: BlockedTime,
                          plan: Plan) -> list[BlockingConstraint]
```

## C7 — Retrieval

```python
class Retriever(Protocol):
    def search(self, terms: Iterable[str], *, limit: int,
               restrict_to: set[CourseId] | None = None) -> list[ScoredCourse]
class Bm25Retriever(Retriever):
    @classmethod
    def build(cls, courses: Iterable[Course]) -> "Bm25Retriever"
```

## C8 — Model Gateway

```python
class ModelGateway:
    async def complete_structured(self, task: TaskName, prompt: PromptPayload,
                                  schema: type[T], *, budget: TurnBudget,
                                  allow_fallback: bool = True) -> ModelResult[T]
# ModelResult: value, model ID, latency, reported cost, fallback flag, safe attempt history
# PromptPayload: typed fields only (course evidence, preference text, transcript snippets); no busy/identity fields exist
```

## C9 — Interview Engine

```python
class InterviewEngine:
    async def interpret(self, plan: Plan, message: str, *, budget: TurnBudget,
                        assumption_keys: tuple[str, ...] = ()) -> InterpretedTurn
    def apply(self, plan: Plan, interp: InterpretedTurn) -> Plan
    async def decide_next(self, plan: Plan, *, budget: TurnBudget,
                          interpretation: InterpretedTurn | None = None) -> Ask | Stop
def record_question(plan: Plan, question: Ask) -> Plan
# InterpretedTurn exposes wants_results, clarification, and interpretation notes.
```

## C10 — Recommender

```python
class Recommender:
    async def recommend(self, plan: Plan, *, budget: TurnBudget,
                        limit: int = 5) -> ResultsTurn | ConflictTurn
    async def section_options(self, plan: Plan, course_id: CourseId) -> FeasibleSet
    async def assumption_keys(self, plan: Plan) -> tuple[str, ...]   # I-U4-1 (U5 CG Q1): overridable eligibility keys, no model call; <= 50
# FeasibleSet includes up to 50 options and the full feasible total from U3.
def choose_combination(combinations: Iterable[SectionCombination],
                       preferences: Preferences) -> SectionCombination
def validate_ranked(items: Iterable[RankedItem],
                    feasible: Iterable[CandidateEvidence]) -> tuple[RankedItem, ...]
```

## C11 — Observability

```python
def get_logger(component: str) -> StructuredLogger                             # JSON, request_id, redaction filter
def error_boundary(fn) -> fn                                                    # maps exceptions -> ToolError, logs safely
def register_error(exc_type: type[BaseException], code: ErrorCode,
                   message: str | Callable[[BaseException], str]) -> None       # U6 registers U3/U4 exceptions at startup
def request_context(request_id: str, tool: ToolName | None) -> ContextManager[None]   # request_id and tool for every log line
def emit_metric(name: str, value: float, dims: Mapping[str, str]) -> None
def configure_metrics(stream: TextIO | None | Literal["stdout"] = "stdout") -> None   # U7: "stdout" = sys.stdout at write time (Lambda EMF); None discards
```

> **Update (U7 Functional Design, 2026-12-14):** `configure_metrics` was added because `emit_metric` writes EMF lines to stdout, which would mix with the admin CLI's results (for example, the roster refresher's `roster_*` metrics in `roster snapshot`). The CLI discards metrics, or with `--verbose` sends them to stderr. Lambda behavior is unchanged.

> **Update (U1 Functional Design, 2026-12-12):** `register_error` exists because U1 can't import U3 or U4, so their exceptions (for example `InfeasibleSelection` → `infeasible_selection`) are mapped by U6 at startup. `VersionConflict` and `PlanLimitReached` map to `invalid_input`.

## C12 — Scheduled Jobs

```python
def roster_refresh_handler(event, context) -> dict                              # counts only
def plan_cleanup_handler(event, context) -> dict                                # {"deleted": n}
def migrate_handler(event, context) -> dict                                     # applies pending migrations; {"applied": [versions]}
```

> **Update (U6 NFR Design, 2026-12-15):** the three handlers live in `coursefit_server.jobs` and share the MCP Lambda bundle. Each one keeps one event loop per instance, calls `begin_invocation()` first, and on failure re-raises a generic `RuntimeError("job failed")` after logging the exception type only.

> **Update (U6 Code Generation, 2026-12-16):** the entry points and events match the infrastructure handoff (PR #20):
> - roster refresh: `{"term": "SP27"}` → numeric counts, with `AdvisoryLock(db)` and a deadline of the remaining time minus 10 s;
> - plan cleanup: `{}` → `{"deleted": n}` (plans idle 30 days);
> - migrate: `{}` → `{"applied": [...]}`.
>
> Timeouts: 600 s, 60 s and 300 s.

> **Update (U1 NFR Requirements, 2026-12-12):** `migrate_handler` runs as its own deploy step, with the migrator role, before new code takes traffic (U1-NFR-M1). Job handlers open database sessions with explicit, longer timeouts than the request path (U1-NFR-T7).

The roster Lambda's asynchronous invocation configuration expires queued events at 900 seconds and sets function-error retries to zero. The handler has a 600-second execution timeout.

## C13 — Admin CLI

```
coursefit-admin [--verbose] <command>
coursefit-admin keys issue --label <name>      # key alone on stdout, once; client ID and warning on stderr
coursefit-admin keys revoke --client <uuid>    # idempotent; unknown client -> exit 1
coursefit-admin keys list                      # client_id, label, created_at, revoked_at; never the hash
coursefit-admin catalog scrape --program is-ba|business-minor --html <saved page> [--rules rules/2026-27.yaml]
coursefit-admin catalog check [rules/2026-27.yaml]     # loads (schema, verified metadata, source_url) + check_rule_file (2-3 verified per program)
coursefit-admin roster inspect-fields --term SP27 [--subject CODE]...   # drift check; writes nothing
coursefit-admin roster snapshot --term SP27 [--deadline-minutes 2..15]  # the U6 refresh, with the advisory lock
# exit codes: 0 ok, 1 failed, 2 usage, 3 configuration/environment, 4 already running, 130 interrupted
# mode: environment only. AWS: COURSEFIT_ADMIN_FUNCTION (+ COURSEFIT_REFRESH_FUNCTION for roster snapshot);
#       local: COURSEFIT_DB_HOST/_PORT/_NAME/_USER/_PASSWORD. The CLI never reads COURSEFIT_DB_SECRET_ARN.
```

```python
# coursefit_admin.lambda_handler: the admin Lambda (U7 code, shipped in the U6 bundle; U7 NFR Q1 A)
def handler(event: dict, context) -> dict    # AdminEvent -> AdminResponse; keys.issue | keys.revoke | keys.list
# AdminEvent (extra="forbid"): {"command": "keys.issue", "label"} | {"command": "keys.revoke", "client_id"} | {"command": "keys.list"}
# AdminResponse: {"ok": true, "result": ...} | {"ok": false, "error": {"code", "message"}}; never logged
# Built once per instance on the first invocation (Platform + event loop), not at import (U7 CG Step 11)
# Bad event -> {"ok": false, "error": {"code": "invalid_input"}} before any database work
# CLI side (coursefit_admin.transport): async AdminTransport.invoke(event) -> AdminResponse (InProcessTransport | Boto3Transport);
#   async RefreshStarter.start(term) -> StartedRefresh(request_id, log_group); Event invoke with payload {"term": "SP27"}
```

*Updated 2026-12-14 in U7 NFR Requirements (Q1 to Q3, Rule 2):*
- *In AWS mode, the `keys` commands run in the admin Lambda, which uses `coursefit_app`; the laptop never connects to RDS.*
- *AWS-mode `roster snapshot` invokes the roster-refresh Lambda asynchronously.*

*Design: `aidlc-docs/construction/u7-admin-cli/nfr-requirements/nfr-requirements.md` §1.*

*Updated 2026-12-14 in U7 Functional Design. Compared with the inception version:*
- *`catalog scrape` takes `--html` (the saved page) and `--rules` instead of `--out`.*
- *`keys list` was added (Q5).*
- *Arguments, exit codes and the database configuration are now fixed.*

*Design: `aidlc-docs/construction/u7-admin-cli/functional-design/`.*

## S1–S4 — Planning Services (U5)

> **Added (U5 Functional Design, 2026-12-14):** the service signatures, which this document didn't have before. Each method takes the caller's `client_id` and returns U0 types only. Model-backed methods take the caller's absolute monotonic `deadline` (U6 sets it at request start + 55 s; changed from 60 s by U6 NFR Requirements Q2, 2026-12-15, so the reply beats a 60 s host cut-off) and build one `TurnBudget` per request, with a model deadline 3 s earlier (`SAVE_RESERVE = 3.0`, a constant) so the save and the reply always fit (U5 NFR-U5-P2). S2, S3 and S4 take an optional `clock` (default `time.monotonic`) that is passed to each `TurnBudget`, so tests can fix time (U5 NFR Design Q4). Design and rules: `aidlc-docs/construction/u5-planning/functional-design/`.

```python
# coursefit_planning
class PlanService:                                                         # S1
    def __init__(self, plans: PlanRepository, catalog: RuleCatalog) -> None
    async def start_plan(self, client_id: ClientId, request: StartPlanInput) -> PlanSummary
    async def update_goal(self, client_id: ClientId, request: UpdateGoalInput) -> PlanSummary
    async def set_busy_blocks(self, client_id: ClientId, request: SetBusyBlocksInput) -> BusyBlocksSummary
    async def list_plans(self, client_id: ClientId) -> tuple[PlanListItem, ...]
    async def get_plan(self, client_id: ClientId, plan_id: PlanId) -> PlanDetail
    async def end_plan(self, client_id: ClientId, plan_id: PlanId) -> EndPlanResult
class ConversationService:                                                 # S2
    async def say(self, client_id: ClientId, request: SayInput, *, deadline: float) -> TurnResult
class RecommendationService:                                               # S3
    async def get_recommendations(self, client_id: ClientId, plan_id: PlanId, *,
                                  deadline: float) -> ResultsTurn | ConflictTurn
    async def list_section_options(self, client_id: ClientId, plan_id: PlanId,
                                   course_id: CourseId) -> FeasibleSet      # up to 50 plus the total; U6 maps it (carry-back #8)
    async def shortlist(self, plan: Plan, *, budget: TurnBudget) -> ResultsTurn | ConflictTurn   # for S2 and S4
    async def assumption_keys(self, plan: Plan) -> tuple[str, ...]   # for S2; wraps Recommender.assumption_keys (I-U4-1)
class SelectionService:                                                    # S4
    async def select_course(self, client_id: ClientId, request: SelectCourseInput, *,
                            deadline: float) -> SelectionResult
    async def remove_course(self, client_id: ClientId, request: RemoveCourseInput, *,
                            deadline: float) -> SelectionResult
class PlanningServices:                                                    # wiring for U6 and U8
    @classmethod
    def build(cls, plans: PlanRepository, roster: RosterRepository, catalog: RuleCatalog,
              gateway: ModelGateway, *, clock: Callable[[], float] = time.monotonic,
              ) -> "PlanningServices"                                     # .plan, .conversation, .recommendation, .selection; clock for tests (U5 NFR Design Q4)
class PlanningInputError(Exception):                                       # public_message (<= 300 chars) -> invalid_input
    ...                                                                    # RequirementNotSupported, GoalBelowSelections, BusyBlocksOutsideTerm
```

U6 registers `PlanningInputError` with `register_error(PlanningInputError, ErrorCode.INVALID_INPUT, lambda e: e.public_message)`. The U1, U3 and U4 errors pass through with their existing mappings. U5 needs one addition from U4 (I-U4-1): a public way to compute a plan's eligible-course assumption keys without a model call (`Recommender.assumption_keys(plan)`, chosen in U5 CG Q1), made as its own commit in the U5 PR, pending Sai's review.

## C14 — Benchmark Harness

```python
class ProfileResponder(Protocol):                                       # MVP: ScriptedResponder (U8 FD Q3)
    def answer(self, profile: StudentProfile, question: str) -> ResponderAnswer   # text + matched keyword or "default"
async def run_scenario(scenario: Scenario, model_id: str, responder: ProfileResponder, *,
                       roster: RosterRepository, catalog: RuleCatalog,
                       gateway: ModelGateway, usage: UsageCollector) -> RunRecord
async def run_benchmark(models: list[str], scenarios: list[Scenario], *,
                        snapshot: Path) -> BenchmarkReport                 # fallback disabled; in-memory plans
def check_hard_constraints(shortlist: Sequence[Recommendation], plan: Plan,
                           courses: Mapping[str, Course]) -> list[Violation]   # U3 check on the stored plan
async def build_snapshot(subjects: list[str], *, term: str, out: Path) -> int   # C5 RosterClient + map_class; returns course count
```

*(U8 FD, 2026-12-15: the responder is synchronous and returns which keyword matched (Q3 A). `run_scenario` takes the shared roster snapshot (Q5 A) and the per-model gateway. `check_hard_constraints` needs the stored plan for its busy blocks and constraints. Types are in `construction/u8-benchmark/functional-design/domain-entities.md`.)*

*(I-U4-2, U8 CG, 2026-12-15: C8 `OpenRouterGateway` sends providers `provider_schema(schema)`, a simplified schema with every field required and no validation-only keywords, and still validates every reply against the full model. Every provider had rejected the full `Interpretation` schema as too complex.)*

*(U8 CG, 2026-12-15: `check_hard_constraints` takes the final shortlist and the snapshot's courses by ID instead of the whole `RunRecord`, because the record stores a trimmed `ShortlistItem` without the section combination U3 needs. `build_snapshot` added. It fetches the snapshot file once with C5's client (CG Q1 and Q2), because U2's saved fixtures are too small.)*
