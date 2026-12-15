# U5 Planning: Domain Entities

U5 lives in `packages/coursefit-planning` (import name `coursefit_planning`). It owns no persistent entity of its own: the `Plan` aggregate is U0's and U1 stores it. U5 holds the four services, the few value types they pass around internally, and the exceptions they add. Decisions Q1–Q10 are in `aidlc-docs/construction/plans/u5-planning-functional-design-plan.md`. Design defaults D1–D5 are in the same file.

## 1. Services and their dependencies (D1)

Each service is a class built once per Lambda instance (U6) or per benchmark run (U8). There are no module-level instances. Every public method takes the caller's `client_id` and returns U0 types only.

```python
# coursefit_planning.plan  (S1)
class PlanService:
    def __init__(self, plans: PlanRepository, catalog: RuleCatalog) -> None
    async def start_plan(self, client_id: ClientId, request: StartPlanInput) -> PlanSummary
    async def update_goal(self, client_id: ClientId, request: UpdateGoalInput) -> PlanSummary
    async def set_busy_blocks(self, client_id: ClientId, request: SetBusyBlocksInput) -> BusyBlocksSummary
    async def list_plans(self, client_id: ClientId) -> tuple[PlanListItem, ...]
    async def get_plan(self, client_id: ClientId, plan_id: PlanId) -> PlanDetail
    async def end_plan(self, client_id: ClientId, plan_id: PlanId) -> EndPlanResult

# coursefit_planning.recommendation  (S3)
class RecommendationService:
    def __init__(self, plans: PlanRepository, roster: RosterRepository, catalog: RuleCatalog,
                 recommender: Recommender, *, clock: Callable[[], float] = time.monotonic) -> None
    async def get_recommendations(self, client_id: ClientId, plan_id: PlanId, *,
                                  deadline: float) -> ResultsTurn | ConflictTurn
    async def list_section_options(self, client_id: ClientId, plan_id: PlanId,
                                   course_id: CourseId) -> FeasibleSet          # D5: U3/U4 type, passed through
    # used by S2 and S4 on a plan they already loaded (no load, no save):
    async def shortlist(self, plan: Plan, *, budget: TurnBudget) -> ResultsTurn | ConflictTurn
    async def assumption_keys(self, plan: Plan) -> tuple[str, ...]   # for S2 (BR-ASM-1); wraps I-U4-1 (CG Step 7)

# coursefit_planning.conversation  (S2)
class ConversationService:
    def __init__(self, plans: PlanRepository, roster: RosterRepository, catalog: RuleCatalog,
                 interview: InterviewEngine, recommendations: RecommendationService, *,
                 clock: Callable[[], float] = time.monotonic) -> None
    async def say(self, client_id: ClientId, request: SayInput, *, deadline: float) -> TurnResult

# coursefit_planning.selection  (S4)
class SelectionService:
    def __init__(self, plans: PlanRepository, roster: RosterRepository, catalog: RuleCatalog,
                 recommendations: RecommendationService, *,
                 clock: Callable[[], float] = time.monotonic) -> None
    async def select_course(self, client_id: ClientId, request: SelectCourseInput, *,
                            deadline: float) -> SelectionResult
    async def remove_course(self, client_id: ClientId, request: RemoveCourseInput, *,
                            deadline: float) -> SelectionResult
```

- `deadline` is the caller's absolute **monotonic** deadline (D3). Each model-backed method builds exactly one `TurnBudget(deadline=deadline - SAVE_RESERVE)` and passes it to every U4 call in that request. `SAVE_RESERVE = 3.0` is a module constant in `coursefit_planning`, not a setting (NFR Design Q6), so the save and the reply always fit after the model work (NFR-U5-P2). The optional `clock` is passed to every `TurnBudget` so tests can fix time (NFR Design Q4); production uses `time.monotonic`.
- `Recommender` and `InterviewEngine` are U4 objects. Both are built with the same `ModelGateway`: `OpenRouterGateway` in production, `FakeModelGateway` in U5 and U8 tests, and a fallback-disabled gateway in U8 runs.
- A convenience bundle `PlanningServices(plan, conversation, recommendation, selection)` plus a factory `PlanningServices.build(plans, roster, catalog, gateway, *, clock=time.monotonic)` wires the four services together for U6 and U8.

## 2. Upstream types U5 uses (not redefined)

| From | Types and functions |
|---|---|
| U0 | `Plan`, `Goal`, `BusySet`, `Selection`; the inputs `StartPlanInput`, `UpdateGoalInput`, `SetBusyBlocksInput`, `SayInput`, `SelectCourseInput`, `RemoveCourseInput`; the outputs `PlanSummary`, `BusyBlocksSummary`, `PlanListItem`, `PlanDetail`, `EndPlanResult`, `TurnResult` (`QuestionTurn`, `ResultsTurn`, `ConflictTurn`, `AckTurn`), `SelectionResult`; the helpers `plan_summary`, `plan_detail`, `busy_blocks_summary` |
| U1 | `PlanRepository`; the errors `NotFound`, `PlanLimitReached`, `VersionConflict` (passed through) |
| U2 | `RuleCatalog` (`get`, `list_supported`); `RosterRepository` (`get_course`, `all_courses`) |
| U3 | `apply_selection`, `remove_selection`, `selection_conflicts`, `remaining_credits`, `SP27_CALENDAR`, `FeasibleSet`; the errors `InvalidSelection`, `InfeasibleSelection`, `SelectionNotFound` (passed through) |
| U4 | `InterviewEngine`, `InterpretedTurn`, `Ask`, `Stop`, `record_question`, `Recommender`, `TurnBudget`, `FOLLOW_UP_LIMIT`; the errors `ModelUnavailable` (passed through) and `UnsupportedRequirement` (translated, section 4) |

## 3. Internal value types

These are frozen dataclasses inside `coursefit_planning`. They never cross the U5 boundary.

| Type | Fields | Purpose |
|---|---|---|
| ~~`TurnOutcome`~~ | — | Not needed: S2 decides with U4's own `Ask \| Stop` (`Stop` means results are due). Removed in CG Step 7. |
| `SelectionWarning` | `course_id: CourseId`, `reason: Literal["clash", "roster_changed", "roster_removed"]`, `detail: str` | A problem with a course the student already picked (Q7). Turned into one note by BR-WARN-3. |
| `TermWindow` | `first_day: date`, `last_day: date` (from `SP27_CALENDAR.window`) | The window the busy-block check uses (Q8). |

## 4. Exceptions U5 raises

All are subclasses of `PlanningInputError(Exception)`, which carries a `public_message: str` of at most 300 characters (U0 `LineText`) that never echoes student text. U6 registers `PlanningInputError` once with U1's `register_error(PlanningInputError, ErrorCode.INVALID_INPUT, lambda e: e.public_message)`.

| Exception | When | Example `public_message` |
|---|---|---|
| `RequirementNotSupported(supported_ids)` | A requested requirement, or a stored plan's requirement, isn't a verified rule (US-1.3, Q6) | `"CourseFit can't check that requirement. Supported: business-minor.finance, business-minor.statistics, .... Choose one or clear it with update_goal."` |
| `GoalBelowSelections` | `update_goal` would make the goal smaller than the existing picks (Q9) | `"6 credits are already selected; remove a course first."` or `"Course 900001-1 is selected at 4 credits, above the new per-course limit of 3; remove it first."` (S1 has no roster dependency, so the course is named by its ID; decided in CG Step 5) |
| `BusyBlocksOutsideTerm(count)` | A block lies entirely outside Spring 2027 (Q8) | `"2 busy blocks fall entirely outside Spring 2027 (Jan 25 - May 22, 2027). Check the year; nothing was changed."` |

Passed through unchanged, with the mapping U1, U3 and U6 already define: `NotFound` (`not_found`), `PlanLimitReached` and `VersionConflict` (`invalid_input`, U1 FD Q10 and Q12; no retry, Q10), `InvalidSelection` (`invalid_input`), `InfeasibleSelection` (`infeasible_selection`), `SelectionNotFound` (`not_found`), `ModelUnavailable` (`model_unavailable`).

`UnsupportedRequirement` from U4 never leaves U5: it is translated to `RequirementNotSupported` (BR-REQ-3).

## 5. Interface changes this design needs from other units

| # | Unit (owner) | Change | Why |
|---|---|---|---|
| I-U0-1 | U0 (Aryan) | Add `interpretation_notes: tuple[Note, ...] = Field(default=(), max_length=10)` to `QuestionTurn`. Default empty, so existing JSON and tests still validate. | Q3: show how a constraint was read when the turn asks a follow-up (FR-3.5). |
| I-U4-1 | U4 (Sai Vamsi) | Add a public `async Recommender.assumption_keys(plan) -> tuple[str, ...]`: the distinct keys of the overridable assumptions from U4's eligibility over the plan's roster, first-seen order, at most 50, `()` with no requirement. `eligible_courses` and `EligibleCourse` stay private (decided in CG Q1, 2026-12-15). | Q1: U5 recomputes the assumption keys deterministically, with no model call. |

Neither change alters existing behavior.

**How they land (decided 2026-12-15, FD review):** both changes are made inside the U5 pull request on branch `u5-planning`, during U5 Code Generation, the same way PR #16 carried its U1 and C4 changes. They are not separate pull requests, so U5 doesn't wait on two other merges.

- Each change is its own commit, touching only the owning package and its tests: I-U0-1 in `coursefit-contracts`, I-U4-1 in `coursefit-recommend`. A commit can then be reviewed, or reverted, on its own.
- These commits come before any U5 code that depends on them.
- Aryan (U0) and Sai Vamsi (U4) are added as reviewers on the U5 PR, each for their own commit. The PR description names the commit for each.
- If an owner asks for a different shape, the commit is changed in the PR. The U5 design docs and component-methods.md are updated first (Team Standing Rule 2).
