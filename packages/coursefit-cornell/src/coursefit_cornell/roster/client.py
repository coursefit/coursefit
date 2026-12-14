"""Client for the public Cornell Class Roster API v2.0 (FR-7.4; BR-C5-RL-1, RL-3;
NFR-C5-H1 to H4; C5 NFR Design 1.1 and 3.1).

At most one request starts per second (every attempt counts, retries included). TLS is
always verified. Responses are read as a stream and capped at 20 MB.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

import httpx

BASE_URL = "https://classes.cornell.edu/api/2.0/"
USER_AGENT = "CourseFit-roster-sync (Cornell INFO 5940 course project)"
MIN_INTERVAL_S = 1.0
TIMEOUT_S = 10.0
BACKOFF_S = (2.0, 4.0)  # two retries after the first attempt
MAX_RESPONSE_BYTES = 20 * 1024 * 1024
MAX_CLASSES_PER_SUBJECT = 2000

Clock = Callable[[], float]
Sleeper = Callable[[float], Awaitable[None]]


class RosterRequestError(Exception):
    """A roster request failed after its retries. ``reason`` is a short code, safe to log."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class RateLimiter:
    """At most one request start per ``interval`` seconds (BR-C5-RL-1).

    The clock and sleeper are injectable so tests can check the spacing without waiting.
    """

    def __init__(
        self,
        interval: float = MIN_INTERVAL_S,
        clock: Clock = time.monotonic,
        sleep: Sleeper = asyncio.sleep,
    ) -> None:
        self._interval = interval
        self._clock = clock
        self._sleep = sleep
        self._lock = asyncio.Lock()
        self._last: float | None = None
        self.starts: list[float] = []

    async def wait(self, not_before: float | None = None) -> None:
        """Wait until a request may start, then record the start time."""
        async with self._lock:
            now = self._clock()
            earliest = now if self._last is None else self._last + self._interval
            if not_before is not None:
                earliest = max(earliest, not_before)
            if earliest > now:
                await self._sleep(earliest - now)
            self._last = max(self._clock(), earliest)
            self.starts.append(self._last)


def _retryable(status: int) -> bool:
    return status == 429 or status >= 500


class RosterClient:
    """Fetch subjects and classes from the Class Roster API.

    ``search_classes`` returns raw class objects; each is parsed separately
    (``parse_raw_class``) so one malformed class can't fail its subject.
    """

    def __init__(
        self,
        *,
        http: httpx.AsyncClient | None = None,
        limiter: RateLimiter | None = None,
        sleep: Sleeper = asyncio.sleep,
        clock: Clock = time.monotonic,
    ) -> None:
        self._http = http or httpx.AsyncClient(
            base_url=BASE_URL,
            timeout=TIMEOUT_S,
            verify=True,  # NFR-C5-H1: never disabled
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            follow_redirects=False,
        )
        self._limiter = limiter or RateLimiter(clock=clock, sleep=sleep)
        self._clock = clock
        self.requests_made = 0

    @property
    def limiter(self) -> RateLimiter:
        return self._limiter

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _get_json(self, path: str, params: Mapping[str, str]) -> Mapping[str, Any]:
        last_reason = "unknown"
        not_before: float | None = None
        for attempt in range(len(BACKOFF_S) + 1):
            await self._limiter.wait(not_before)
            self.requests_made += 1
            try:
                body = await self._fetch(path, params)
            except _Retryable as exc:
                last_reason = exc.reason
            except RosterRequestError:
                raise
            else:
                if body.get("status") == "success" and isinstance(body.get("data"), dict):
                    return body
                last_reason = "bad_envelope"
            if attempt < len(BACKOFF_S):
                not_before = self._clock() + BACKOFF_S[attempt]
        raise RosterRequestError(last_reason)

    async def _fetch(self, path: str, params: Mapping[str, str]) -> Mapping[str, Any]:
        try:
            async with self._http.stream("GET", path, params=params) as response:
                if _retryable(response.status_code):
                    raise _Retryable(f"http_{response.status_code}")
                if response.status_code != 200:
                    raise RosterRequestError(f"http_{response.status_code}")
                chunks: list[bytes] = []
                size = 0
                async for chunk in response.aiter_bytes():
                    size += len(chunk)
                    if size > MAX_RESPONSE_BYTES:
                        raise RosterRequestError("too_large")
                    chunks.append(chunk)
        except httpx.TimeoutException as exc:
            raise _Retryable("timeout") from exc
        except httpx.TransportError as exc:
            raise _Retryable("transport") from exc
        try:
            parsed = httpx.Response(200, content=b"".join(chunks)).json()
        except ValueError as exc:
            raise _Retryable("bad_json") from exc
        if not isinstance(parsed, dict):
            raise _Retryable("bad_json")
        return parsed

    async def subjects(self, roster: str) -> list[str]:
        """Subject codes offered in ``roster`` (``config/subjects.json``)."""
        body = await self._get_json("config/subjects.json", {"roster": roster})
        subjects = body["data"].get("subjects")
        if not isinstance(subjects, list):
            raise RosterRequestError("bad_envelope")
        codes = [s.get("value") for s in subjects if isinstance(s, dict)]
        return sorted({c for c in codes if isinstance(c, str) and c})

    async def search_classes(self, roster: str, subject: str) -> list[Mapping[str, Any]]:
        """Raw class objects for one subject (``search/classes.json``)."""
        body = await self._get_json("search/classes.json", {"roster": roster, "subject": subject})
        classes = body["data"].get("classes")
        if not isinstance(classes, list):
            raise RosterRequestError("bad_envelope")
        if len(classes) > MAX_CLASSES_PER_SUBJECT:
            raise RosterRequestError("too_many_classes")
        return [c for c in classes if isinstance(c, dict)]


class _Retryable(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason
