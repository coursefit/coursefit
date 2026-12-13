# U2 Cornell (C4 Catalog Rules): Functional Design Clarification Questions

The answers in `u2-cornell-c4-catalog-functional-design-plan.md` all carry reasons and agree with each other. One decision is still open: Q1 and Q6 depend on whether any demo category needs a pattern rule, and the answer says to decide that by checking the catalog pages. The pages refused an automated fetch (HTTP 403 on 2026-12-13), so I can't check them. The design needs one schema, not two.

## Ambiguity 1: Lists only, or lists plus patterns? (Q1, Q6)
The Q1 answer says: "B if the pages show only lists, otherwise A." Q6 follows Q1.

Whichever way this goes, it determines the rule file schema, the matching rules, the `eligible_course_ids` signature that U4 (Sai) codes against, and part of Q3. Deciding it later means reopening the approved design and the C4 interface after U4 has started.

### Clarification Question 1
How should the lists-or-patterns decision be made?

A) Decide **lists only** now (Q1 = B, Q6 = keep the current signature). Choose the demo categories from list-style categories only (Q10 already favors them). If no list-style category can be found for a program during verification, reopen the design through a change request, adding patterns as described in Q1 A. (Recommended: settles the U4 interface now, and Q10 lets you avoid pattern categories.)

B) You check the two catalog pages in a browser now and report whether any category you'd pick needs a pattern. I then apply your Q1 and Q6 answer.

C) Decide **lists plus patterns** now (Q1 = A, Q6 = A), so the design covers either outcome, at the cost of the extra matching code, tests, and U4 signature change named in your Q1 reason.

D) Other (please describe after [Answer]: tag below)

[Answer]: B: I'll open the two catalog pages in a browser and report what the categories look like. Neither of us can fetch them from a script, because catalog.cornell.edu answers automated requests with an AWS bot challenge (HTTP 202, empty body, x-amzn-waf-action: challenge). The roster API is public and fine. I'll report back before you write the design documents.

**Final answer (2026-12-13, after the browser check)**: A: lists only (Q1 = B, Q6 = keep the current signature). Every category the demo would use is an explicit list: Business minor Financial Accounting (AEM 2210, HADM 2230, NCC 5500) and its other core and foundation categories; IS BA Introductory Programming (CS 1110, CS 1112), Statistics (ENGRD 2700, STSCI 2200, STSCI 3110), the core courses, and the concentration lists. The only range rule is IS BA Electives ("INFO 3000-level or higher, except INFO 4910, 4997, 4998"), which the demo won't use. Also found: catalog.cornell.edu answers automated requests with an AWS bot challenge (HTTP 202, empty body, x-amzn-waf-action: challenge), so the scraper must read saved copies of the pages.

## Note on Q12 (no answer needed unless you disagree)
B puts the design in `aidlc-docs/construction/u2-cornell/c4-catalog/functional-design/`, and Aryan's C5 design in `u2-cornell/c5-roster/functional-design/`. That changes where Aryan writes, so check with him that he'll use the `c5-roster/` subfolder. The design artifacts will reference that path, and the plan's step wording ("C4 section") will be updated to name the subfolder.
