# U2 C5 Roster Data: Tech Stack Decisions

| Area | Choice | Why | Decision |
|---|---|---|---|
| Language and tooling | Python 3.12, uv workspace member `packages/coursefit-cornell` (shared with C4), ruff, strict mypy | Inherited | U0 and U3 NFR |
| HTTP client | `httpx` (async), TLS verification on, timeouts and retries per NFR-C5-H2 | Named in NFR-4.1; async fits the U1 and U6 stack | Q2 |
| Rate limit | An in-process async limiter on a monotonic clock, plus a Postgres advisory lock so there's one refresh at a time | Keeps 1 request per second global without extra infrastructure | FD Q9, Q2 |
| Raw roster parsing | Pydantic models with `extra="ignore"` | The roster sends and adds fields C5 doesn't use | FD domain entities |
| Storage | Postgres through U1 `Database`; `JSONB` rows plus a snapshot pointer; migration `0005_roster.sql` in U1's folder | One short swap, readers never see a mix | FD Q4, Q5 |
| Read cache | Per-instance, keyed by the active snapshot ID | Fast reads with no staleness | Q3 |
| Metrics and logs | U1 `emit_metric` and `get_logger` | Counts only, one observability path | Q4 |
| Tests | pytest, Hypothesis, **respx** (test-only), U1's disposable Postgres, committed real SP27 fixtures | Offline, realistic, reproducible | Q5 |

## Rejected alternatives
- **U1's 15-minute and 120 s placeholders** (Q1 B): more time than a 2–5 minute job needs, and longer locks if something stalls.
- **No retries** (Q2 B): one brief Cornell error would cost a subject a day of freshness.
- **No read cache** (Q3 B): seconds of parsing on every recommendation.
- **Logs only** (Q4 B): a missed refresh could go unnoticed until the demo.
- **Synthetic-only tests** (Q5 B): would miss real roster quirks such as `R` for Thursday, `SSu`, `AD` sections with meetings, and 0.25-credit courses.
