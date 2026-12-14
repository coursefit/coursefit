# U4 Recommend Functional Design Plan

**Owner** Sai Vamsi Allada

**Components** C7 Retrieval, C8 Model Gateway, C9 Interview Engine, C10 Recommender

**Package** `packages/coursefit-recommend`

## Inputs and boundaries

- The [unit definition](../../inception/application-design/unit-of-work.md), [component interfaces](../../inception/application-design/component-methods.md), and [S3 service design](../../inception/application-design/services.md) define the U4 and U5 handoff.
- [Requirements](../../inception/requirements/requirements.md) FR-4.1–4.4, FR-5.1–5.10, FR-6.1–6.3, NFR-2.6, and NFR-3.2 govern the interview, shortlist, model inputs, and failure behavior. The [story map](../../inception/application-design/unit-of-work-story-map.md) assigns U4 primary ownership of US-2.4, US-2.5, US-3.1, US-3.2, US-4.2, and US-7.5.
- U0 supplies shared types and Spring 2027 fixtures, U1 supplies logging, and U3 supplies section feasibility and credit checks. U2 supplies the roster and verified catalog matches for real-data integration. Use fixture courses during development and ship a `FakeModelGateway` for U5 and U8.
- Keep schedules and client identity out of model requests. Apply hard constraints before reranking. Honor explicit requests for results and enforce the default stop after about four follow-ups in code. Preserve the existing plan if a model call fails.

## Plan

- [x] 1. Review the unit scope, requirements, stories, and upstream interfaces.
- [x] 2. Draft the Functional Design plan and record unresolved decisions.
- [x] 3. Collect answers and reasons. Resolve any ambiguity.
- [x] 4. Write `domain-entities.md` for search results, task-specific model inputs and outputs, interpretations, interview decisions, and ranking evidence.
- [x] 5. Write `business-rules.md` for constraint interpretation, interview stopping, candidate retrieval and feasibility, evidence validation, and empty results.
- [x] 6. Write `business-logic-model.md` for C7–C10 and the U5 handoff. Identify deterministic behavior for property tests and examples.
- [x] 7. Check requirements and story impact and propose any needed updates for approval.
- [x] 8. Present the design for team approval.
- [x] 9. Record approval and mark Functional Design complete in the U4 stage tracker.

**Approval** A — A target of up to five keeps every recommendation relevant, feasible, and evidence-backed, and an explanation tells students why fewer courses qualified.

## Questions

Record each answer as a letter and a short reason, such as `A — it keeps the ownership boundary clear`.

### Question 1

C10 describes a public `recommend` operation. The S3 service design also lists the full recommendation sequence. Which component owns that sequence?

A) C10 owns the sequence and accepts roster and catalog interfaces. S3 calls C10 and handles planning workflow and persistence. This gives U5 one recommendation entry point. (Recommended)

B) S3 owns the sequence and calls individual U4 operations. The team updates the C10 interface to make that narrower role explicit before coding.

C) Other (describe after the answer tag).

[Answer]: A — C10 gives U5 one entry point for recommendations while S3 handles planning workflow and persistence.

### Question 2

How should the interview handle an ambiguous instruction that could change a hard constraint, such as “move work later” when the plan contains two work blocks?

A) Leave the affected constraint untouched, show what could be read from the message, and ask which block or time the student meant. If they explicitly ask for results, use the current confirmed constraints and include an interpretation note. (Recommended)

B) Leave the affected constraint untouched and include an interpretation note. Keep the usual interview policy for whether to ask a follow-up.

C) Other (describe after the answer tag).

[Answer]: A — Ask which constraint the student meant so the wrong one isn’t changed. If the student asks for results now, use the confirmed constraints and explain the ambiguity.

### Question 3

What should happen when search terms yield too few relevant, feasible courses and the broader eligible pool contains additional feasible courses?

A) Widen the BM25 search through matching courses. Return a shorter list with an explanation if additional courses have no search match. When the student has provided no interests, consider the full eligible pool. (Recommended)

B) Widen the BM25 search through matching courses, then include feasible zero-score candidates as explicitly labeled broader options when needed to fill the shortlist.

C) Other (describe after the answer tag).

[Answer]: A — Widen the search to find more relevant, feasible courses. If there are still too few matches, explain the shorter list. If the student hasn’t stated any interests, consider the full eligible pool.

This decision may clarify FR-5.9 and US-4.1 when fewer than five courses can be returned. Any wording change needs team approval.

### Question 4

If a model returns a valid course ID but cites text absent from that course's description, how should U4 handle the ranking item?

A) Discard the unsupported item and return the remaining verified items. If all items fail evidence validation, surface a ranking error through the existing error path. (Recommended)

B) Keep the feasible course and replace the explanation with a deterministic statement about verified fit. Tell the student that CourseFit couldn't verify its relevance to their interests.

C) Other (describe after the answer tag).

[Answer]: A — Discard items with unsupported citations so every returned recommendation is backed by the course description. Use the existing ranking error path if every item fails validation.
