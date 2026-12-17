"""``McpHarness`` (U6 NFR Design §3): the SDK's MCP client over in-process HTTP.

``httpx2.ASGITransport`` connects the client to the real ``HttpGate`` + SDK app: no network,
no port, and a real ``Authorization: Bearer`` header. Services use fakes (in memory) or
Postgres-backed repositories.
"""

import json
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx2
import mcp_types as types
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from coursefit_contracts import ClientId, Course
from coursefit_contracts.fixtures import COURSES
from coursefit_cornell.catalog import FileRuleCatalog
from coursefit_cornell.roster import InMemoryRosterRepository
from coursefit_planning import PlanningServices
from coursefit_platform import Platform
from coursefit_platform.access.service import Access
from coursefit_platform.plans import PlanRepository
from coursefit_platform.testing import FakeAccess, InMemoryPlanRepository
from coursefit_recommend import FakeModelGateway
from coursefit_recommend.model_types import RankedItem, Ranking
from coursefit_server.runtime import LazyServices, ServerRuntime
from coursefit_server.tools.registry import ToolServices

ROOT = Path(__file__).resolve().parents[3]
RULES = FileRuleCatalog.from_file(ROOT / "rules/2026-27.yaml")
BASE = "http://127.0.0.1:8000"
KEY_A, KEY_B = "cf_test_key_a", "cf_test_key_b"
CLIENT_A = UUID("00000000-0000-4000-8000-0000000000a1")
CLIENT_B = UUID("00000000-0000-4000-8000-0000000000b2")
INFO_2955 = "900001-1"
DATA_QUOTE = "data analysis in Python"


def ranked(course_id: str, quote: str) -> Ranking:
    return Ranking(
        items=(
            RankedItem(
                course_id=course_id, explanation="Matches your interests.", evidence_quotes=(quote,)
            ),
        )
    )


@dataclass
class Harness:
    runtime: ServerRuntime
    gateway: FakeModelGateway
    plans: PlanRepository
    access: Access
    calls: list[str] = field(default_factory=list)

    @asynccontextmanager
    async def session(self, key: str | None = KEY_A) -> AsyncIterator[ClientSession]:
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        async with (
            httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=self.runtime.app),
                base_url=BASE,
                headers=headers,
            ) as http,
            streamable_http_client(f"{BASE}/mcp", http_client=http) as streams,
            ClientSession(streams[0], streams[1]) as session,
        ):
            await session.initialize()
            yield session

    @asynccontextmanager
    async def http(self, key: str | None = KEY_A) -> AsyncIterator[httpx2.AsyncClient]:
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=self.runtime.app), base_url=BASE, headers=headers
        ) as http:
            yield http


def in_memory_harness(
    gateway: FakeModelGateway | None = None,
    *,
    courses: Sequence[Course] = COURSES,
    max_calls: int | None = None,
    host: str = "127.0.0.1",
) -> Harness:
    plans = InMemoryPlanRepository()
    access = FakeAccess({KEY_A: CLIENT_A, KEY_B: CLIENT_B}, plans=plans, max_calls=max_calls)
    platform = Platform.for_tests(plans=plans, access=access)
    fake = gateway or FakeModelGateway()
    roster = InMemoryRosterRepository(courses)

    async def factory() -> ToolServices:
        return ToolServices(PlanningServices.build(plans, roster, RULES, fake), RULES)

    runtime = ServerRuntime(platform, LazyServices(factory), host=host)
    return Harness(runtime, fake, plans, access)


def data(result: types.CallToolResult) -> dict[str, Any]:
    """The tool result's JSON; the text item must say the same thing."""
    assert result.structured_content is not None
    [item] = result.content
    assert isinstance(item, types.TextContent)
    assert json.loads(item.text) == result.structured_content
    return dict(result.structured_content)


def ok(result: types.CallToolResult) -> dict[str, Any]:
    assert not result.is_error, data(result)
    return data(result)


def error_code(result: types.CallToolResult) -> str:
    assert result.is_error
    return str(data(result)["code"])


def client_of(key: str) -> ClientId:
    return CLIENT_A if key == KEY_A else CLIENT_B
