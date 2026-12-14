# U4 Recommend Code Generation Plan

This plan defines the U4 generation sequence. Check off each step as it is completed. If implementation changes a design decision, update the affected design and interfaces, check the impact on requirements and stories, and record the decision.

## Scope

U4 owns components C7–C10 on branch `u4-recommend`. The Python package lives under `packages/coursefit-recommend`. Use the approved [Functional Design](../u4-recommend/functional-design/), [NFR Requirements](../u4-recommend/nfr-requirements/), and [NFR Design](../u4-recommend/nfr-design/). Reuse U0 contracts, U1 logging, and U3 feasibility. Use the merged U2 roster and catalog interfaces and inject their implementations. Use `InMemoryRosterRepository`, `FileRuleCatalog.from_rules`, and U0 fixture courses for isolated tests. Exercise the verified rules in `rules/2026-27.yaml` in the integration path. U5 consumes interview and recommendation operations with a shared turn budget. U8 consumes the gateway and its fake. U6 owns deployment, credentials, and tool error mapping. U4 owns no server, frontend, or database schema.

## Generation steps

Paths starting with `src/` or `tests/` are relative to `packages/coursefit-recommend/`. Other paths are relative to the repository root.

- [x] **Step 1. Workspace.** Create `packages/coursefit-recommend/pyproject.toml`, `packages/coursefit-recommend/README.md`, `src/coursefit_recommend/__init__.py`, and `src/coursefit_recommend/py.typed`. Update the root `pyproject.toml`, `uv.lock`, and `.github/workflows/ci.yml` for the workspace, dependencies, and strict typing.
- [x] **Step 2. Retrieval.** Create `src/coursefit_recommend/retrieval.py` and `tests/test_u4_retrieval.py`. Build BM25 over titles and descriptions, with an eligible-ID restriction, stable order, positive matches, and one index reused while widening.
- [x] **Step 3. Model types, budget, and fake.** Create `src/coursefit_recommend/model_types.py`, `src/coursefit_recommend/errors.py`, `src/coursefit_recommend/budget.py`, `src/coursefit_recommend/testing.py`, and `tests/test_u4_budget.py`. Define bounded task payloads, validated results, typed safe errors, shared deadline and retry accounting, and a scripted `FakeModelGateway`.
- [x] **Step 4. OpenRouter and usage logs.** Create `src/coursefit_recommend/gateway.py` and `tests/test_u4_gateway.py` for async HTTP, validation, attempt limits, retry classification, fallback, and safe metadata. Extend the typed logging allow-list in `packages/coursefit-platform/src/coursefit_platform/observability/logs.py` with tests in `packages/coursefit-platform/tests/test_platform_observability.py`. Document the fields in `aidlc-docs/construction/u1-platform/functional-design/domain-entities.md`.
- [x] **Step 5. Interview.** Create `src/coursefit_recommend/interview.py` and `tests/test_u4_interview.py`. Project allowed context, parse proposals, preserve ambiguous constraints, merge confirmed changes into a validated plan, and enforce results on demand and the default four-question stop. Covers US-2.4, US-2.5, and US-3.1–3.3.
- [x] **Step 6. Eligibility and recommendations.** Create `src/coursefit_recommend/catalog.py`, `src/coursefit_recommend/recommender.py`, and `tests/test_u4_recommender.py`. Define read-only roster and catalog protocols aligned with U2. Apply verified matches, U3 feasibility, and the 20-course cap before reranking. Validate citations and IDs, choose sections and credits, and assemble results or conflicts. Provide section options and U3's full feasible count for U5. Covers US-4.1–4.5 and US-5.3.
- [x] **Step 7. Handoff and coverage.** Finish the public exports and package README. Create `tests/test_u4_flow.py` and `tests/test_u4_properties.py` for fixture-based flows, model contract round-trips, ranking soundness, and plan invariants. Check `aidlc-docs/inception/application-design/component-methods.md` and `aidlc-docs/inception/application-design/services.md` against the interfaces. The live gateway and its fake support US-7.5–7.6.
- [x] **Step 8. Verify.** Check locked dependency installation, Ruff, strict mypy, U4 tests with both Hypothesis profiles, applicable U0–U3 regression tests, and dependency scanning. Run PostgreSQL tests if Docker is available. Keep the existing U0 annotated-union adapters compatible with strict mypy in `packages/coursefit-contracts/src/coursefit_contracts/planning.py` and `packages/coursefit-contracts/src/coursefit_contracts/tools/outputs.py`. Exercise provider behavior through mocked HTTP, and run a live smoke test if credentials are configured. Record actual outcomes and gaps.
- [x] **Step 9. Document and review.** Write `aidlc-docs/construction/u4-recommend/code/code-summary.md`, update this plan, the U4 tracker, and `aidlc-docs/audit.md`. Record any needed Inception carry-back in `aidlc-docs/construction/plans/inception-carry-back-plan.md` and present the code and verification at the completion gate.

## Approval

Approved — all U4 dependencies have been completed, and U4 should proceed against the updated code.

**Completion approval (2026-12-14)** A — All 692 workspace tests and the lint, type, and dependency checks passed. Mocked HTTP tests cover the OpenRouter gateway, and live verification remains pending until a key and model are configured. See the [code summary](../u4-recommend/code/code-summary.md) for verification.
