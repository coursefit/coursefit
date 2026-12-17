"""Steps 12–14 on PostgreSQL 17: the roster job with C5's lock, plan cleanup, a demo flow
through MCP with real keys (Step 13), and P-U6-2, cross-client isolation (Step 14)."""

from datetime import timedelta
from typing import Any

from c5_support import FakeSource, search_response
from hypothesis import given, settings
from hypothesis import strategies as st
from u6_db import open_app_db
from u6_support import DATA_QUOTE, INFO_2955, RULES, Harness, data, error_code, ok, ranked

from coursefit_contracts.fixtures import COURSES
from coursefit_cornell.roster import PostgresRosterRepository
from coursefit_cornell.roster.refresher import LOCK_NAME
from coursefit_planning import PlanningServices
from coursefit_platform import Platform
from coursefit_platform.db.database import Database
from coursefit_recommend import FakeModelGateway
from coursefit_recommend.model_types import FollowUp, Interpretation, SearchTerms
from coursefit_server.jobs.handlers import cleanup_plans, refresh_roster
from coursefit_server.runtime import LazyServices, ServerRuntime
from coursefit_server.tools.registry import ToolServices

SUBJECTS = ["BIOG", "CS", "INFO", "PE", "STSCI"]


def fixture_source() -> FakeSource:
    classes = {s: list(search_response(s)["data"]["classes"]) for s in SUBJECTS}
    return FakeSource(SUBJECTS, classes)


async def test_roster_job_swaps_and_returns_counts(server_db: Database) -> None:
    counts = await refresh_roster(server_db, "SP27", timedelta(minutes=9), source=fixture_source())
    assert counts["swapped"] == 1 and counts["course_count"] > 0
    assert all(isinstance(v, int) for v in counts.values())


async def test_roster_job_respects_the_advisory_lock(
    server_db: Database, server_db_env: dict[str, Any]
) -> None:
    holder = await open_app_db(server_db_env)
    try:
        row = await holder.fetch_one(
            "SELECT pg_try_advisory_lock(hashtext(%s)) AS locked", [LOCK_NAME]
        )
        assert row is not None and row["locked"]
        counts = await refresh_roster(
            server_db, "SP27", timedelta(minutes=9), source=fixture_source()
        )
        assert counts["already_running"] == 1 and counts["requests"] == 0
    finally:
        await holder.fetch_one("SELECT pg_advisory_unlock(hashtext(%s))", [LOCK_NAME])
        await holder.close()


async def test_plan_cleanup_returns_deleted_count(server_db: Database) -> None:
    assert await cleanup_plans(Platform.for_database(server_db)) == {"deleted": 0}


async def pg_harness(db: Database, gateway: FakeModelGateway) -> tuple[Harness, str, str]:
    platform = Platform.for_database(db)
    roster = PostgresRosterRepository(db)
    await roster.replace_snapshot("SP27", COURSES)
    key_a = (await platform.access.issue_key("u6-a")).api_key.get_secret_value()
    key_b = (await platform.access.issue_key("u6-b")).api_key.get_secret_value()

    async def factory() -> ToolServices:
        return ToolServices(PlanningServices.build(platform.plans, roster, RULES, gateway), RULES)

    runtime = ServerRuntime(platform, LazyServices(factory))
    return Harness(runtime, gateway, platform.plans, platform.access), key_a, key_b


async def test_demo_flow_through_mcp_on_postgres(server_db: Database) -> None:
    gateway = FakeModelGateway(
        [
            ("interpret", Interpretation(interests=("data",))),
            ("follow_up", FollowUp(question="Morning or afternoon?", why_it_matters="Labs")),
            ("interpret", Interpretation(answered_question=True, wants_results=True)),
            ("expand_terms", SearchTerms(terms=("data analysis",))),
            ("rank", ranked(INFO_2955, DATA_QUOTE)),
        ]
    )
    h, key_a, _ = await pg_harness(server_db, gateway)
    await h.runtime.start()
    async with h.session(key_a) as s:
        plan_id = ok(await s.call_tool("start_plan", {"term": "SP27", "target_credits": 15}))[
            "plan_id"
        ]
        busy = {"day": "FR", "start": "12:00", "end": "23:59"}
        ok(await s.call_tool("set_busy_blocks", {"plan_id": plan_id, "weekly": [busy]}))
        question = ok(await s.call_tool("say", {"plan_id": plan_id, "message": "I like data"}))
        assert question["kind"] == "question"
        results = ok(await s.call_tool("say", {"plan_id": plan_id, "message": "Afternoons"}))
        assert [r["course_id"] for r in results["recommendations"]] == [INFO_2955]
        detail = ok(await s.call_tool("get_plan", {"plan_id": plan_id}))
        assert detail["summary"]["weekly_block_count"] == 1
    refused: BaseException | None = None
    try:  # a key that was never issued is refused at initialize
        async with h.session("cf_not_a_real_key"):
            pass
    except BaseException as error:  # the SDK raises MCPError inside an ExceptionGroup
        refused = error
    assert refused is not None and "Missing or invalid API key" in repr(refused) + str(
        getattr(refused, "exceptions", "")
    )
    await h.runtime.stop()


async def _version(h: Harness, key: str, plan_id: str) -> int:
    async with h.session(key) as s:
        return int(data(await s.call_tool("get_plan", {"plan_id": plan_id}))["summary"]["version"])


@settings(max_examples=10, deadline=None)
@given(
    tool=st.sampled_from(["update_goal", "get_plan", "end_plan", "set_busy_blocks"]),
)
async def test_p_u6_2_other_client_gets_not_found(server_db_env: dict[str, Any], tool: str) -> None:
    db = await open_app_db(server_db_env)
    try:
        h, key_a, key_b = await pg_harness(db, FakeModelGateway())
        await h.runtime.start()
        async with h.session(key_a) as s:
            plan_id = ok(await s.call_tool("start_plan", {"term": "SP27", "target_credits": 15}))[
                "plan_id"
            ]
        before = await _version(h, key_a, plan_id)
        args: dict[str, Any] = {"plan_id": plan_id}
        if tool == "update_goal":
            args["target_credits"] = 12
        async with h.session(key_b) as other:
            assert error_code(await other.call_tool(tool, args)) == "not_found"
        assert await _version(h, key_a, plan_id) == before
        await h.runtime.stop()
    finally:
        await db.close()
