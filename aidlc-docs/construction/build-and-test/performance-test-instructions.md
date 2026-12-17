# Performance Test Instructions

CourseFit is a small class demo, so there are no load or stress tests. Its performance requirements are per-operation latency targets from each unit's NFR Requirements. They are checked by speed tests run serially, to avoid CPU contention, and on the live deploy.

```bash
COURSEFIT_PERF_FACTOR=1 HYPOTHESIS_PROFILE=ci uv run pytest -m "not db" -k performance -v
```
(`COURSEFIT_PERF_FACTOR=3` on shared CI runners. The U5 planning speed test is a `db` test and runs with the integration tests.)

## Local results on master `4bd921e` (2026-12-16, laptop targets, factor 1)
**11 passed, 0 failed** (37.2 s):
- U0: max-size plan validates and serializes quickly.
- U2 C4: real rule file loads < 100 ms; file at the cap < 1 s; matching 500 candidates < 5 ms; lookups precomputed.
- U3: feasibility for 500 candidates < 1 s; explanation < 5 s; one selection < 50 ms; large course < 50 ms.
- U8: loading and validation < 5 s; one fake-model run < 1 s.

## Live AWS results (U6 Step 17, recorded in the U6 code summary)
| Measure | Target | Live result |
|---|---|---|
| Tool discovery (12 tools) | — | 734.7 ms |
| `start_plan` | < 60 s | 1.33 s |
| `say` (LLM turn) | < 60 s | 2.57 s server / 2.82 s end to end, no fallback |
| Auth block (HTTP 429) | — | ~5.5 ms warm |
| SP27 roster swap | 600 s Lambda timeout | 4,608 courses, 175.5 s, 0 failures |
| RDS session headroom | ≥ 14 reserved Lambda slots | 59 free sessions (max 79) |

**Gap**: U7 AWS-mode P3 (≤ 15 s including cold start) and P5 (≤ 5 s) were checked for function in Step 17 but not timed.
