# CourseFit Unit Dependencies

## Dependency Matrix

A row **depends on** (imports) a column. Dependencies are declared in each member's `pyproject.toml`, and nothing else may be imported.

| Depends on → | U0 Contracts | U1 Platform | U2 Cornell | U3 Schedule | U4 Recommend | U5 Planning |
|---|:-:|:-:|:-:|:-:|:-:|:-:|
| U0 Contracts | — | | | | | |
| U1 Platform | ✓ | — | | | | |
| U2 Cornell | ✓ | ✓ (db, logging) | — | | | |
| U3 Schedule | ✓ | | | — | | |
| U4 Recommend | ✓ | ✓ (logging) | ✓ (rule match, courses) | ✓ (feasibility) | — | |
| U5 Planning | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| U6 MCP Server | ✓ | ✓ (auth, errors) | ✓ (refresh job) | | | ✓ |
| U7 Admin CLI | ✓ | ✓ (keys, db) | ✓ (scrape, roster) | | | |
| U8 Benchmark | ✓ | ✓ (logging) | | ✓ (constraint check) | ✓ (gateway config) | ✓ |

**No cycles.** The layering is: U0 → U3 (pure) → {U1, U2} → U4 → U5 → apps (U6, U7, U8). U3 depends only on U0, which keeps it free of database and network access, as the design requires.

```mermaid
flowchart BT
    U0["U0 Contracts"]
    U1["U1 Platform"]
    U2["U2 Cornell"]
    U3["U3 Schedule (pure)"]
    U4["U4 Recommend"]
    U5["U5 Planning"]
    U6["U6 MCP Server app"]
    U7["U7 Admin CLI app"]
    U8["U8 Benchmark app"]
    U1 --> U0
    U2 --> U0
    U2 --> U1
    U3 --> U0
    U4 --> U0
    U4 --> U1
    U4 --> U2
    U4 --> U3
    U5 --> U0
    U5 --> U1
    U5 --> U2
    U5 --> U3
    U5 --> U4
    U6 --> U0
    U6 --> U5
    U6 --> U1
    U6 --> U2
    U7 --> U0
    U7 --> U1
    U7 --> U2
    U8 --> U0
    U8 --> U5
    U8 --> U4
    U8 --> U3
    U8 --> U1
```

Text alternative: an arrow means "imports". U1 → U0. U2 → U0, U1. U3 → U0. U4 → U0, U1, U2, U3. U5 → U0–U4. U6 → U0, U1, U2, U5. U7 → U0, U1, U2. U8 → U0, U1, U3, U4, U5.

A simplified, layered view (transitive reduction, with each unit's full direct imports listed in its box and the critical path highlighted) is in [unit-dependency-graph.svg](unit-dependency-graph.svg).

![CourseFit unit dependency graph](unit-dependency-graph.svg)

## Integration Contracts (what each unit must keep stable)

| Contract | Provider | Consumers | Change rule |
|---|---|---|---|
| Pydantic models and tool I/O | U0 | all | Changes need a PR reviewed by all affected owners |
| `PlanRepository`, `authenticate`, `require_plan_owner`, `get_logger`, `error_boundary` | U1 | U2, U4, U5, U6, U7 | Signatures as in component-methods.md |
| `RuleCatalog`, `RosterRepository`, `RosterRefresher` | U2 | U4, U5, U6, U7 | Same |
| Scheduling functions (`blocked_time`, `feasible_combinations`, `credit_fit`, `apply_selection`, ...) | U3 | U4, U5, U8 | Same, pure, no I/O |
| `Retriever`, `ModelGateway`, `InterviewEngine`, `Recommender` | U4 | U5, U8 | Same, plus a **`FakeModelGateway`** shipped for tests |
| Services S1–S4 | U5 | U6, U8 | Return U0 types only |

## Unblocking Parallel Work
- **Fixtures from U0**: a small synthetic SP27 course set (including a lecture with a required lab, a variable-credit course, an asynchronous section, and a partial-term section) plus sample plans. U3, U4, and U5 start against these before U2 has real data.
- **Fakes**: U4 ships a `FakeModelGateway`. U1 provides a disposable-Postgres test fixture. U2 provides an in-memory `RosterRepository` built from the U0 fixtures.
- **Stubs first**: each provider merges its interface plus a stub implementation early, then fills it in.

## Build Order and Parallelization

The original windows (U0 on Nov 28–29, units Nov 30 – Dec 11) slipped: Construction had not started by Dec 12. Revised schedule, set 2026-12-12:

| Window (target) | Work |
|---|---|
| Dec 12 | **U0** drafted by Aryan and merged after a short pull request comment window. Each owner then merges their unit's interfaces plus stubs or fakes (U1 in-memory `PlanRepository`, U2 C5 in-memory `RosterRepository`, U3 signatures, U4 `FakeModelGateway`, U5 stub services). Aditya starts the **R2 spike**. |
| Dec 13 – 14 | **All units in parallel against stubs**: U1, U2 C4 and rule verification, then U7 (Saksham); U6 infrastructure, after the database handoff from Saksham (Aditya); U3, then U2 C5 (Aryan); U4 (Sai Vamsi); U5, then U6 tools, then U8 scenarios and harness (Uday). Real implementations replace stubs as they merge. **Deploy go/no-go at the end of Dec 14**: if AWS is not ready, the demo runs the same server locally over Streamable HTTP with a local Postgres. |
| Dec 15 | **Build and Test**: swap in real implementations, deploy, integration tests, S1–S10, benchmark against at least two models, host verification, demo rehearsal. |
| Dec 16 | Demo |

**Critical path**: U0 → U3/U2 → U4 → U5 → U6 deploy → host verification. The biggest schedule risks are R1/R2 (hosting and auth in the hosts) and late catalog verification, so the R2 spike (Aditya) and U2 C4 rule verification (Saksham) start immediately.

## Shared-File Coordination (parallel AI-DLC runs)
- `aidlc-docs/aidlc-state.md`: each unit has its own section under Construction, and owners edit only their section.
- `aidlc-docs/audit.md`: append only. Each owner prefixes entries with the unit ID, and merge conflicts are resolved by keeping both sides.
- Per-unit artifacts go in `aidlc-docs/construction/{unit-name}/` and `aidlc-docs/construction/plans/{unit-name}-*.md`, so they never collide.
