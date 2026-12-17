"""Step 14: P-U6-1 (HttpGate with generated bodies) and the warm-call speed target.

P-U6-1: valid, truncated and wrong-typed JSON-RPC and random bytes up to 300 KB always get
a well-formed response with no traceback, file path or exception text (NFR Design §3).
Speed (NFR-U6-P2): p95 of warm in-process calls is at most 50 ms × COURSEFIT_PERF_FACTOR.
"""

import json
import os
import time

from hypothesis import given, settings
from hypothesis import strategies as st
from test_server_handler import INITIALIZE, event, rpc
from u6_support import in_memory_harness, ok

from coursefit_server.lambda_handler import handle_with

LEAKS = ("Traceback", 'File "', ".py", "Error(", "Exception")

bodies = st.one_of(
    st.just(INITIALIZE),
    st.builds(lambda n: INITIALIZE[:n], st.integers(0, len(INITIALIZE))),
    st.builds(
        lambda name, args: rpc("tools/call", {"name": name, "arguments": args}),
        st.text(max_size=30),
        st.dictionaries(st.text(max_size=10), st.one_of(st.integers(), st.text(max_size=20))),
    ),
    st.builds(
        lambda m, p: json.dumps({"jsonrpc": "2.0", "id": 1, "method": m, "params": p}),
        st.one_of(st.text(max_size=20), st.integers()),
        st.one_of(st.none(), st.integers(), st.text(max_size=20)),
    ),
    st.binary(max_size=2048).map(lambda b: b.decode("latin-1")),
    st.integers(200_000, 300_000).map(lambda n: "x" * n),
)

HARNESS = in_memory_harness(host="lambda")


@settings(max_examples=60, deadline=None)
@given(body=bodies, with_key=st.booleans())
def test_p_u6_1_every_response_is_well_formed(body: str, with_key: bool) -> None:
    response = handle_with(HARNESS.runtime, event(body, key="cf_test_key_a" if with_key else None))
    assert 200 <= response["statusCode"] < 600
    assert isinstance(response["body"], str)
    for leak in LEAKS:
        assert leak not in response["body"]


async def test_warm_calls_meet_the_speed_target() -> None:
    factor = float(os.environ.get("COURSEFIT_PERF_FACTOR", "1"))
    h = in_memory_harness(max_calls=None)
    await h.runtime.start()
    timings: list[float] = []
    async with h.session() as s:
        ok(await s.call_tool("list_plans", {}))  # warm
        for _ in range(200):
            started = time.perf_counter()
            ok(await s.call_tool("list_requirements", {}))
            timings.append(time.perf_counter() - started)
    await h.runtime.stop()
    timings.sort()
    p95 = timings[int(len(timings) * 0.95) - 1]
    assert p95 <= 0.050 * factor, f"p95 {p95 * 1000:.1f} ms"
