# U2 Cornell (C5 Roster Data): NFR Design Plan

**Unit**: U2 Cornell (`packages/coursefit-cornell`), component C5 Roster Data (`coursefit_cornell.roster`)
**Owner**: Aryan Patel. C4 Catalog Rules (Saksham Diwan) has its own NFR Design.
**Confirmations needed from**: Aditya Mahesh Chandak (U6 infrastructure: refresh schedule, Lambda timeout and memory, NAT egress to Cornell, alarms), Saksham Diwan (U1: migration `0005_roster.sql`, use of `Database` for a session advisory lock), Uday Tyagi (U6 startup wiring of the repository and refresher), Sai Vamsi Allada (U4 reads through `all_courses`)
**Depth**: Standard

## Inputs
- `aidlc-docs/construction/u2-cornell/c5-roster/functional-design/` (approved 2026-12-13)
- `aidlc-docs/construction/u2-cornell/c5-roster/nfr-requirements/` (approved 2026-12-13): NFR-C5-J, H, P, R, M, T
- U1 NFR Design: one `Platform` and one database connection per instance, built by U6 at startup; `db.transaction(timeouts, deadline)`; `emit_metric`, `get_logger`
- Extensions: Security Baseline (enabled), Property-Based Testing in Partial mode

## Category check (all five evaluated)
| Category | Applies? | Covered by |
|---|---|---|
| Resilience | Yes. Cornell can be slow or down, and a refresh can fail partway. Per-request retries are decided (NFR-C5-H2). Open: stopping early when Cornell is clearly down, and when a failed refresh runs again. | Q1, Q2 |
| Scalability | **No new design needed.** One refresh at a time (advisory lock). Reads scale with Lambda instances, and each instance has its own cache. Memory for about 4,000 parsed courses is estimated at well under 100 MB; it's checked in Code Generation and given to Aditya for the Lambda memory setting. | Rationale here |
| Performance | Yes: cache loading (cold ≤ 3 s, warm ≤ 50 ms, NFR-C5-P2) and writing about 4,000 rows inside the 60 s swap limit (NFR-C5-J3) | Q3, Q4 |
| Security | Yes: response size limits against an oversized or corrupted response, untrusted text, egress | Q5 |
| Logical components | Yes: the lock mechanism, and how the client, repository, cache, and refresher are built and wired. **No queue, separate cache service, or external circuit breaker**: the refresh is one scheduled job, and the cache lives in process. | Q6, and `logical-components.md` |

## Plan Steps
- [x] 1. Analyze the approved functional design and NFR requirements
- [ ] 2. Collect answers (letter plus reason, Team Standing Rule 3)
- [ ] 3. Resolve any ambiguous answers
- [ ] 4. Write `u2-cornell/c5-roster/nfr-design/nfr-design-patterns.md`
- [ ] 5. Write `u2-cornell/c5-roster/nfr-design/logical-components.md`
- [ ] 6. Record the items for teammates to confirm
- [ ] 7. Check for changes to requirements, stories, `component-methods.md`, or the approved C5 design (Team Standing Rules 1 and 2)

---

# Questions

## Question 1
If Cornell is clearly down, should a refresh stop early instead of retrying every subject for up to 7 minutes?

A) **Yes.** After **5 subjects in a row** fail (each already retried twice), stop fetching and end as `failed_kept_previous`. More than 10% of subjects would fail anyway, so finishing only wastes requests against a struggling server. (Recommended)

B) No. Always try every subject until the 7-minute cutoff.

C) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question 2
When should the refresh run, and what happens after a failure?

A) **Twice a day**, at 05:13 and 17:13 America/New_York (off the hour; Aditya's EventBridge schedule), with **Lambda's automatic retries turned off**. A failed run is simply retried by the next scheduled run, 12 hours later, which stays inside the 36-hour alarm. Instant retries during a Cornell outage would only add load. (Recommended)

B) Once a day, with Lambda's automatic retries left on

C) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question 3
When does a Lambda instance load the roster cache?

A) **Lazily, on the first read.** The first request on a new instance pays the cold load (≤ 3 s), and every later request costs only the pointer check. This keeps U6's startup fast and avoids loading the roster for tools that never use it, such as `list_plans`. (Recommended)

B) Eagerly at instance startup (U6 init), so no student request pays the load, at the cost of a slower cold start for every tool

C) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question 4
How should the swap write about 4,000 course rows within the 60 s statement limit?

A) **`COPY ... FROM STDIN`** (psycopg's `cursor.copy`) for the new rows. It's one fast statement, typically well under 5 s for a few MB of JSON. Carried-forward subjects use one `INSERT ... SELECT` from the previous snapshot. (Recommended)

B) `executemany` in batches of 500 `INSERT`s, which is simpler but slower and needs many statements

C) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question 5
What limits should guard against an oversized or corrupted roster response?

A) Cap each response at **20 MB**, read in a stream and aborted past the cap, and at **2,000 classes per subject**; the largest real subject seen had about 100. A response over either cap marks that subject as failed. Parse only the fields the raw models need. (Recommended)

B) No caps: trust the source

C) Other (please describe after [Answer]: tag below)

[Answer]: 

## Question 6
How is the "one refresh at a time" lock held?

A) A **Postgres session-level advisory lock** (`pg_try_advisory_lock`) on the job's single connection, taken before fetching and released at the end. If the Lambda dies, the connection closes and the lock frees itself, so there's no stale lock to clean up. The connection sits idle, not in a transaction, while fetching, so U1's idle-in-transaction limit doesn't apply. (Recommended)

B) A lease row in a table, with an expiry time. It survives connection drops but can leave a stale lock that has to expire.

C) Other (please describe after [Answer]: tag below)

[Answer]: 
