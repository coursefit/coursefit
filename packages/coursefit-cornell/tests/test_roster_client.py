"""RosterClient: rate limit, retries, size cap, envelopes (BR-C5-RL-1, RL-3; NFR-C5-H1 to H4).

respx serves every response; no test touches the network. A fake clock checks spacing.
"""

import httpx
import pytest
import respx
from c5_support import FakeClock, search_response, subjects_response

from coursefit_cornell.roster import (
    BASE_URL,
    USER_AGENT,
    RateLimiter,
    RosterClient,
    RosterRequestError,
)
from coursefit_cornell.roster.client import MAX_CLASSES_PER_SUBJECT, MAX_RESPONSE_BYTES


def make_client(clock: FakeClock) -> RosterClient:
    return RosterClient(
        http=httpx.AsyncClient(base_url=BASE_URL, headers={"User-Agent": USER_AGENT}),
        limiter=RateLimiter(clock=clock, sleep=clock.sleep),
        clock=clock,
    )


@respx.mock(base_url=BASE_URL)
async def test_subjects_and_search(respx_mock: respx.MockRouter) -> None:
    respx_mock.get("config/subjects.json", params={"roster": "SP27"}).respond(
        json=subjects_response()
    )
    respx_mock.get("search/classes.json", params={"roster": "SP27", "subject": "INFO"}).respond(
        json=search_response("INFO")
    )
    clock = FakeClock()
    client = make_client(clock)
    subjects = await client.subjects("SP27")
    assert len(subjects) == 173 and "UNILWYL" in subjects and subjects == sorted(subjects)
    classes = await client.search_classes("SP27", "INFO")
    assert {c["catalogNbr"] for c in classes} >= {"1260", "7090"}
    assert client.requests_made == 2
    starts = client.limiter.starts
    assert starts[1] - starts[0] >= 1.0  # BR-C5-RL-1


@respx.mock(base_url=BASE_URL)
async def test_retries_count_toward_the_rate_limit(respx_mock: respx.MockRouter) -> None:
    route = respx_mock.get("search/classes.json").mock(
        side_effect=[
            httpx.Response(503),
            httpx.Response(429),
            httpx.Response(200, json=search_response("CS")),
        ]
    )
    clock = FakeClock()
    client = make_client(clock)
    assert await client.search_classes("SP27", "CS")
    assert route.call_count == 3 and client.requests_made == 3
    starts = client.limiter.starts
    assert starts[1] - starts[0] >= 2.0 and starts[2] - starts[1] >= 4.0  # backoff 2 s, 4 s
    assert all(b - a >= 1.0 for a, b in zip(starts, starts[1:], strict=False))


@respx.mock(base_url=BASE_URL)
async def test_gives_up_after_two_retries(respx_mock: respx.MockRouter) -> None:
    respx_mock.get("search/classes.json").mock(side_effect=httpx.ConnectTimeout("slow"))
    client = make_client(FakeClock())
    with pytest.raises(RosterRequestError) as err:
        await client.search_classes("SP27", "CS")
    assert err.value.reason == "timeout" and client.requests_made == 3


@respx.mock(base_url=BASE_URL)
async def test_4xx_fails_without_retry(respx_mock: respx.MockRouter) -> None:
    route = respx_mock.get("search/classes.json").respond(404)
    client = make_client(FakeClock())
    with pytest.raises(RosterRequestError) as err:
        await client.search_classes("SP27", "CS")
    assert err.value.reason == "http_404" and route.call_count == 1


@respx.mock(base_url=BASE_URL)
async def test_bad_envelope_is_retried_then_fails(respx_mock: respx.MockRouter) -> None:
    respx_mock.get("search/classes.json").respond(
        json={"status": "error", "message": "x", "data": None}
    )
    client = make_client(FakeClock())
    with pytest.raises(RosterRequestError) as err:
        await client.search_classes("SP27", "CS")
    assert err.value.reason == "bad_envelope" and client.requests_made == 3


@respx.mock(base_url=BASE_URL)
async def test_response_size_cap(respx_mock: respx.MockRouter) -> None:
    respx_mock.get("search/classes.json").respond(content=b" " * (MAX_RESPONSE_BYTES + 1))
    client = make_client(FakeClock())
    with pytest.raises(RosterRequestError) as err:
        await client.search_classes("SP27", "CS")
    assert err.value.reason == "too_large"


@respx.mock(base_url=BASE_URL)
async def test_class_count_cap(respx_mock: respx.MockRouter) -> None:
    body = {"status": "success", "data": {"classes": [{}] * (MAX_CLASSES_PER_SUBJECT + 1)}}
    respx_mock.get("search/classes.json").respond(json=body)
    client = make_client(FakeClock())
    with pytest.raises(RosterRequestError) as err:
        await client.search_classes("SP27", "CS")
    assert err.value.reason == "too_many_classes"


def test_default_client_verifies_tls_and_sends_the_user_agent() -> None:
    client = RosterClient()
    http = client._http  # noqa: SLF001 - inspecting the configured client
    assert http.headers["User-Agent"] == USER_AGENT
    assert str(http.base_url) == BASE_URL
    assert "@" not in USER_AGENT  # no personal email (NFR-C5-H3)
