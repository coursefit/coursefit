# U4 Recommend Functional Design: Domain Entities

## Shared contracts

U4 uses U0's `Plan`, `Course`, `Preferences`, `Constraint`, `Assumption`, `PendingQuestion`, `Recommendation`, and `TurnResult` types at component boundaries. U3 supplies feasible section combinations and credit fit. U2 supplies roster courses and verified catalog matches. U4 returns recommendations or decisions to U5, which owns plan persistence.

## U4 entities

| Entity | Contents and purpose |
|---|---|
| `ScoredCourse` | Roster listing ID and BM25 score within the requested candidate pool. |
| `Interpretation` | Proposed preference updates with provenance, validated constraint operations, assumption override proposals, pending-answer intent, results intent, and student-facing notes. An unresolved change carries a clarification, with no operation for that change. |
| Constraint operation | Add, edit, or remove. Edits and removals reference an existing constraint in the current plan. Concrete binding values use the corresponding U0 constraint type before application. |
| `NextStep` | Ask with a question and reason, or Stop so U5 can request results. |
| `CandidateEvidence` | The candidate course ID and roster description provided to the reranker. Keep feasible combinations, credit fit, rule matches, and assumptions on the deterministic side for response assembly. |
| `RankedItem` | Candidate course ID, explanation, and evidence quotes from its description. The final ranking uses only items that pass identifier and quote checks. |
| `PromptPayload` and `ModelResult[T]` | A task-specific projection of inputs and the validated response with model ID, latency, cost when available, and whether fallback was used. The gateway accepts typed payloads for interpretation, follow-up, term expansion, and reranking. |

The interpretation payload can include the current student message and only the context needed to interpret it. Project constraint references only as needed to resolve a requested edit or removal. Apply the NFR-2.6 boundary to every payload. Keep calendar busy blocks, selections, client identity, and whole plan serialization out of model requests. Use opaque per-call references where the model needs to identify an editable constraint.
