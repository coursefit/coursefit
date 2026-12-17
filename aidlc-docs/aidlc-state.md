# AI-DLC State Tracking

## Project Information
- **Project Name**: CourseFit
- **Project Type**: Greenfield
- **Start Date**: 2026-11-25T00:29:19Z
- **Current Stage**: CONSTRUCTION - per-unit construction (U2 complete, U4 approved and in PR review)
- **Input Documents**: `docs/vision.md`, `docs/technical-environment.md`
- **Rule Details Directory**: `.aidlc-rule-details/`

## Workspace State
- **Existing Code**: No
- **Programming Languages**: None yet (planned: Python 3.12+; React/TypeScript client removed per requirements D1)
- **Build System**: None yet (planned: uv)
- **Project Structure**: Empty (documentation and AI-DLC rules only)
- **Reverse Engineering Needed**: No
- **Workspace Root**: /Users/uday/Documents/cs5470/info_proj/coursefit

## Code Location Rules
- **Application Code**: Workspace root (NEVER in aidlc-docs/)
- **Documentation**: aidlc-docs/ only
- **Structure patterns**: See code-generation.md Critical Rules

## Extension Configuration
| Extension | Enabled | Decided At |
|---|---|---|
| Security Baseline | Yes | Requirements Analysis |
| Resiliency Baseline | No | Requirements Analysis |
| Property-Based Testing | Partial (PBT-02, 03, 07, 08, 09 blocking; others advisory) | Requirements Analysis |

## Execution Plan Summary
- **Stages to Execute**: Application Design, Units Generation, Functional Design, NFR Requirements, NFR Design, Infrastructure Design (per unit as applicable), Code Generation, Build and Test
- **Stages Skipped**: Reverse Engineering (greenfield)

## Stage Progress
### 🔵 INCEPTION PHASE
- [x] Workspace Detection
- [x] Reverse Engineering (SKIPPED - greenfield)
- [x] Requirements Analysis (approved 2026-11-25)
- [x] User Stories (approved 2026-11-25)
- [x] Workflow Planning (approved 2026-11-25)
- [x] Application Design (approved 2026-11-25)
- [x] Units Generation (approved 2026-11-25)

### 🟢 CONSTRUCTION PHASE
Units run in parallel per owner. Each owner edits ONLY their unit's section below (FD = Functional Design, NFR-R = NFR Requirements, NFR-D = NFR Design, ID = Infrastructure Design, CG = Code Generation). Owners assigned 2026-12-12 and revised the same day (see unit-of-work.md, Owner Assignments).

#### U0 Contracts (owner: Aryan Patel; reviewed by all) — runs first
- [x] FD (approved 2026-12-12)  - [x] NFR-R (approved 2026-12-12)  - [ ] NFR-D (SKIP)  - [ ] ID (SKIP)  - [x] CG (approved 2026-12-12; PR #4 in team review)
#### U1 Platform (owner: Saksham Diwan; hands database requirements to Aditya for RDS)
- [x] FD (approved 2026-12-12)  - [x] NFR-R (approved 2026-12-12)  - [x] NFR-D (approved 2026-12-12)  - [ ] ID (SKIP)  - [x] CG (approved 2026-12-12)
#### U2 Cornell (owners: Saksham Diwan for C4 Catalog Rules in `catalog/`; Aryan Patel for C5 Roster Data in `roster/`) — complete
- [x] FD (C4 approved 2026-12-13, design in `u2-cornell/c4-catalog/`; C5 approved 2026-12-13, design in `u2-cornell/c5-roster/`)  - [x] NFR-R (C4 and C5 approved 2026-12-13)  - [x] NFR-D (C4 and C5 approved 2026-12-13)  - [ ] ID (SKIP)  - [x] CG (C4 approved 2026-12-14, merged to master in PR #10; C5 approved 2026-12-14, merged to master in PR #11; C4 rule verification merged in PR #13 on 2026-12-14: six rules verified by Aryan Patel, 3 Business minor and 3 IS BA. C4 Build and Test deferred to the whole-team stage, answer A)
#### U3 Schedule (owner: Aryan Patel)
- [x] FD (approved 2026-12-12; branch `u3-schedule`)  - [x] NFR-R (approved 2026-12-12)  - [ ] NFR-D (SKIP)  - [ ] ID (SKIP)  - [x] CG (approved 2026-12-13; PR #7 in team review)
#### U4 Recommend (owner: Sai Vamsi Allada)
- [x] FD (approved 2026-12-13)  - [x] NFR-R (approved 2026-12-13)  - [x] NFR-D (approved 2026-12-13)  - [ ] ID (SKIP)  - [x] CG (approved 2026-12-14)
- U4 Construction is complete on `u4-recommend`. The [code summary](construction/u4-recommend/code/code-summary.md) records 692 passing tests and the pending live OpenRouter check.
#### U5 Planning (owner: Uday Tyagi; branch `u5-planning`)
- [x] FD (approved 2026-12-15, in `u5-planning/functional-design/`)  - [x] NFR-R (approved 2026-12-15, in `u5-planning/nfr-requirements/`)  - [x] NFR-D (approved 2026-12-15, in `u5-planning/nfr-design/`)  - [ ] ID (SKIP)  - [x] CG (approved 2026-12-15, PR #18)
#### U6 MCP Server (owners: Uday Tyagi for tools and handler; Aditya Mahesh Chandak for infrastructure, ID stage, deploy, and the R2 spike)
- [x] Handler Code Generation approved and merged in [PR #21](https://github.com/coursefit/coursefit/pull/21) after CI and a real-key local smoke. See the [handler design](construction/u6-mcp-server/nfr-design/logical-components.md).
- [ ] FD (SKIP)  - [x] NFR-R ([plan](construction/plans/u6-mcp-server-infra-nfr-requirements-plan.md), [approved 2026-12-16](construction/u6-mcp-server/infra/nfr-requirements/nfr-requirements.md))  - [x] NFR-D ([plan](construction/plans/u6-mcp-server-infra-nfr-design-plan.md), [approved 2026-12-16](construction/u6-mcp-server/infra/nfr-design/nfr-design-patterns.md))  - [x] ID ([plan](construction/plans/u6-mcp-server-infrastructure-design-plan.md), [approved 2026-12-16](construction/u6-mcp-server/infrastructure-design/infrastructure-design.md))  - [ ] CG ([infrastructure plan](construction/plans/u6-mcp-server-code-generation-plan.md), approved, PR #20 on u6-infrastructure, 18/18 steps complete; awaiting Code Generation approval)
#### U7 Admin CLI (owner: Saksham Diwan)
- [x] FD (approved 2026-12-14; changed from SKIP by Q1 A; design in `u7-admin-cli/functional-design/`)  - [x] NFR-R (approved 2026-12-14; resolves handoff open item A on the U7 side, pending Aditya)  - [ ] NFR-D (SKIP)  - [ ] ID (SKIP)  - [ ] CG (plan approved 2026-12-14; Steps 1-16 done 2026-12-14; approval given on condition that PR 2 merges (user, 2026-12-14); US-7.1 ticks wait for an AWS-mode test on the real deploy, or on 2026-12-16 are ticked with a note that local mode was the verified path; Part A local mode in PR #16; Part B, the admin Lambda and AWS mode, on `u7-admin-cli-aws`, rebased into PR 2 after PR #16 merges; [code summary](construction/u7-admin-cli/code/code-summary.md); AWS-mode P3/P5 pending Aditya's deploy)
#### U8 Benchmark (owner: Uday Tyagi; branch `u8-benchmark`)
- [x] FD (approved 2026-12-15, in `u8-benchmark/functional-design/`; MVP: two models, S1, S2, S7)  - [x] NFR-R (approved 2026-12-15, in `u8-benchmark/nfr-requirements/`)  - [ ] NFR-D (SKIP)  - [ ] ID (SKIP)  - [x] CG (approved 2026-12-15; live benchmark: zero violations, two models; demo model `google/gemini-3.1-flash-lite`; I-U4-2 commit for Sai's review; PR #19; [code summary](construction/u8-benchmark/code/code-summary.md))

#### Build and Test (whole team, after all units)
- [ ] Build and Test

### 🟡 OPERATIONS PHASE
- [ ] Operations - PLACEHOLDER

## Current Status
- **U6 infrastructure**: Code Generation Part 2 has completed all 18/18 steps on [PR #20](https://github.com/coursefit/coursefit/pull/20) (ready for team review; synced with `origin/master` `193c969`). Step 17 live AWS deployment and verification passed in reserved mode (`10/1/1/1/1`, measured RDS headroom 59 free sessions, SP27 4,608 courses swapped, `coursefit-demo-Auth` SNS email confirmed, and full E2E PASS on Antigravity Desktop 2.41.1); see [Step 17 live AWS verification](construction/u6-mcp-server/code/code-summary.md#step-17-live-aws-verification). Step 18 non-destructive stack inventory preview verified all 73 resources across the 3 live stacks with zero resources deleted; see [Step 18 live stack inventory and teardown plan](construction/u6-mcp-server/code/code-summary.md#step-18-live-stack-inventory-and-teardown-plan). Live AWS stacks remain intact for evaluation. Awaiting explicit Code Generation approval before whole-team Build and Test.
- **U6 acceptance**: Complete deployed AWS acceptance passed on **Antigravity Desktop 2.41.1** (2026-12-17); see [Desktop acceptance record](construction/u6-mcp-server/infra/nfr-design/logical-components.md#desktop-acceptance-record-q3-and-q4).
- **Lifecycle Phase**: CONSTRUCTION
- **Current Stage**: Per-unit construction. U0, U1, U2, U3 and U4 Code Generation is approved. U4 is in review in PR #15. U2 is complete: C4 and C5 merged in PR #10 and PR #11, and the C4 rule verification merged in PR #13. U8 Code Generation approved 2026-12-15 (PR #19); demo model `google/gemini-3.1-flash-lite`.
- **Next Stage**: Complete U4 PR review and continue U5 Planning, U6 MCP Server, U7 Admin CLI and U8 Benchmark. Build and Test runs once for the whole team after all units are built (decided 2026-12-14, answer A).
- **Status**: Inception approved 2026-11-25. Owners assigned 2026-12-12. Construction started 2026-12-12. Updated 2026-12-15.
