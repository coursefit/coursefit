# U4 Recommend Functional Design: Business Logic

## C7 Retrieval

Build BM25 over the Spring 2027 snapshot's course titles and descriptions. Normalize terms and restrict retrieval to the eligible IDs when a requirement applies. When preference-based search is active, emit only positive scores in descending score order with a stable ID tie-break. Widen the retrieval window as needed without repeating feasibility checks for courses already visited. Keep the unfiltered eligible pool available for the no-interest path and for deterministic explanations where applicable.

## C8 Model Gateway

Use a common structured completion interface for the four model tasks. Use the project's OpenRouter retry and configured fallback behavior. U8 can disable fallback for comparable benchmark runs. Return validated structured values and usage metadata. The later NFR stages determine time budgets and transport details. Provide a fake gateway that can supply predictable task responses and failures to U4, U5, and U8 tests.

## C9 Interview Engine

1. Interpret the current message into structured proposals against task-specific context. Validate binding operations and their target references. Record ambiguity as a clarification or interpretation note.
2. Merge confirmed proposals into a new validated plan. Store direct preferences separately from model inferences. Preserve the previous values of affected constraints when a change is ambiguous.
3. If results were requested, hand the confirmed plan and any notes to U5 for the recommendation call. Otherwise, surface any necessary constraint clarification. For an ordinary preference follow-up, check the question count in code and ask only if the answer could affect the shortlist.
4. U5 controls saving the accepted turn. A failed model call leaves the persisted plan in its previous consistent state.

## C10 Recommender

1. Read a roster snapshot for the term and derive the requirement-eligible pool through U2 when applicable. Build U3 blocked time once for the request where reusable.
2. Expand search terms when topical interests are present and retrieve eligible positive-score candidates. Otherwise, consider the full eligible pool.
3. Use U3's `feasible_options` for combined section and credit fit. Widen retrieval while there are more matching courses and the reranking pool needs candidates.
4. Handle genuine no-fit outcomes with deterministic blocking explanations from the appropriate candidate pool. Keep an empty search result distinct from a schedule conflict. If no course matches the interests, return an empty results turn with a note inviting refinement.
5. Submit feasible course evidence and pertinent preferences to the reranker. Check IDs, uniqueness, and citations against the submitted evidence. Map a ranking with zero valid items for a nonempty pool through the existing model error path, using the shared `model_unavailable` tool code.
6. Assemble up to five validated recommendations with deterministic section choice, counts, credit assumptions, requirement metadata, and prerequisite and restriction text. Add a student-facing note when the list is short.
7. Expose section options through C10 for U5 using the U3 feasibility path. Preserve U3's behavior for a student switching a previously selected course and use its reported total separately from returned options.

## Verification targets

- Ambiguous edits preserve the referenced constraints. Results on demand proceed using confirmed state and an interpretation note.
- Ranked course IDs are unique and drawn from the feasible pool. Each returned citation matches its course description, even if the model supplies an eligible ID with a quote from a different course.
- Retrieval widening finds later feasible matches without filling places with unrelated courses. No-interest, no-match, and no-fit cases produce distinct outcomes.
- A required lab conflict removes the course before reranking. Credit and meeting facts in assembled results come from the verified combination.
- Use U0 fixtures with the fake gateway for deterministic examples. Exercise partial property-based testing requirements on ranking validation and plan merge invariants. Cover fallback, provider outage, and task-specific prompt privacy in the gateway tests.
