"""Step 9: the 12 tools through the real MCP client and HttpGate, with in-memory fakes.

Covers each tool's happy path, ownership on every plan tool, the error codes reaching
the client as ``ToolError``, ``tools/list`` matching C1, and validation messages that
name fields but never values (U6 NFR Design §3).
"""

from typing import Any

import pytest
from u6_support import (
    DATA_QUOTE,
    INFO_2955,
    KEY_B,
    data,
    error_code,
    in_memory_harness,
    ok,
    ranked,
)

from coursefit_contracts import TOOL_INPUTS
from coursefit_platform.tools import TOOL_NAMES
from coursefit_recommend import FakeModelGateway, ModelUnavailable
from coursefit_recommend.model_types import (
    FollowUp,
    Interpretation,
    SearchTerms,
)

FINANCE = "business-minor.financial-accounting"


async def _start(session: Any, **goal: Any) -> str:
    result = await session.call_tool("start_plan", {"term": "SP27", "target_credits": 15, **goal})
    return str(ok(result)["plan_id"])


async def test_tools_list_matches_c1() -> None:
    h = in_memory_harness()
    await h.runtime.start()
    async with h.session() as session:
        tools = (await session.list_tools()).tools
    assert {t.name for t in tools} == set(TOOL_INPUTS) == TOOL_NAMES
    for tool in tools:
        assert tool.input_schema == TOOL_INPUTS[tool.name].model_json_schema()
        assert tool.description
    busy = next(t for t in tools if t.name == "set_busy_blocks")
    assert "never calendar event titles" in (busy.description or "")
    await h.runtime.stop()


async def test_plan_tools_happy_path() -> None:
    h = in_memory_harness()
    await h.runtime.start()
    async with h.session() as s:
        reqs = ok(await s.call_tool("list_requirements", {}))
        assert FINANCE in {r["id"] for r in reqs["items"]}
        plan_id = await _start(s, requirement_id=FINANCE)
        goal = ok(await s.call_tool("update_goal", {"plan_id": plan_id, "target_credits": 12}))
        assert goal["plan_id"] == plan_id
        busy = ok(
            await s.call_tool(
                "set_busy_blocks",
                {
                    "plan_id": plan_id,
                    "weekly": [{"day": "FR", "start": "12:00", "end": "17:00"}],
                    "dated": [],
                },
            )
        )
        assert busy["weekly_count"] == 1
        listed = ok(await s.call_tool("list_plans", {}))
        assert [p["plan_id"] for p in listed["items"]] == [plan_id]
        detail = ok(await s.call_tool("get_plan", {"plan_id": plan_id}))
        assert detail["summary"]["plan_id"] == plan_id
        assert ok(await s.call_tool("end_plan", {"plan_id": plan_id})) == {"deleted": True}
        assert error_code(await s.call_tool("get_plan", {"plan_id": plan_id})) == "not_found"
    await h.runtime.stop()


async def test_say_select_remove_through_mcp() -> None:
    gateway = FakeModelGateway(
        [
            ("interpret", Interpretation(interests=("data",))),
            ("follow_up", FollowUp(question="Morning or afternoon?", why_it_matters="Labs")),
            ("interpret", Interpretation(answered_question=True, wants_results=True)),
            ("expand_terms", SearchTerms(terms=("data analysis",))),
            ("rank", ranked(INFO_2955, DATA_QUOTE)),
            ("expand_terms", SearchTerms(terms=("data analysis",))),
            ("rank", ranked(INFO_2955, DATA_QUOTE)),
            ("expand_terms", SearchTerms(terms=("data analysis",))),
            ("rank", ranked(INFO_2955, DATA_QUOTE)),
        ]
    )
    h = in_memory_harness(gateway)
    await h.runtime.start()
    async with h.session() as s:
        plan_id = await _start(s)
        first = ok(await s.call_tool("say", {"plan_id": plan_id, "message": "I like data"}))
        assert first["kind"] == "question"
        second = ok(await s.call_tool("say", {"plan_id": plan_id, "message": "Afternoons"}))
        assert second["kind"] == "results"
        [rec] = second["recommendations"]
        assert rec["course_id"] == INFO_2955
        options = ok(
            await s.call_tool("list_section_options", {"plan_id": plan_id, "course_id": INFO_2955})
        )
        assert options["total"] >= 1
        combo = rec["recommended_combination"]["id"]
        selected = ok(
            await s.call_tool(
                "select_course",
                {"plan_id": plan_id, "course_id": INFO_2955, "combination_id": combo},
            )
        )
        assert selected["turn"]["kind"] in {"results", "conflict", "ack"}
        removed = ok(
            await s.call_tool("remove_course", {"plan_id": plan_id, "course_id": INFO_2955})
        )
        assert removed["turn"]["kind"] in {"results", "conflict", "ack"}
    assert [t for t, _ in gateway.calls][:5] == [
        "interpret",
        "follow_up",
        "interpret",
        "expand_terms",
        "rank",
    ]
    await h.runtime.stop()


PLAN_TOOL_ARGS: dict[str, dict[str, Any]] = {
    "update_goal": {"target_credits": 12},
    "set_busy_blocks": {"weekly": [], "dated": []},
    "say": {"message": "hello"},
    "get_recommendations": {},
    "list_section_options": {"course_id": INFO_2955},
    "select_course": {"course_id": INFO_2955, "combination_id": "10001+10002"},
    "remove_course": {"course_id": INFO_2955},
    "get_plan": {},
    "end_plan": {},
}


@pytest.mark.parametrize("tool", sorted(PLAN_TOOL_ARGS))
async def test_other_clients_plan_is_not_found(tool: str) -> None:
    h = in_memory_harness()
    await h.runtime.start()
    async with h.session() as owner:
        plan_id = await _start(owner)
    async with h.session(KEY_B) as other:
        result = await other.call_tool(tool, {"plan_id": plan_id, **PLAN_TOOL_ARGS[tool]})
    assert error_code(result) == "not_found"
    async with h.session() as owner:
        assert not (await owner.call_tool("get_plan", {"plan_id": plan_id})).is_error
    await h.runtime.stop()


async def test_validation_names_fields_never_values() -> None:
    h = in_memory_harness()
    await h.runtime.start()
    secret_text = "my-private-note-XYZ"  # noqa: S105 - test text, not a secret
    async with h.session() as s:
        result = await s.call_tool(
            "start_plan", {"term": secret_text, "target_credits": secret_text, "extra": secret_text}
        )
    assert error_code(result) == "invalid_input"
    message = str(data(result)["message"])
    assert message.startswith("Invalid arguments: ")
    assert "term" in message and "target_credits" in message
    assert secret_text not in message
    await h.runtime.stop()


async def test_unknown_tool_and_model_unavailable() -> None:
    gateway = FakeModelGateway([("interpret", ModelUnavailable())])
    h = in_memory_harness(gateway)
    await h.runtime.start()
    async with h.session() as s:
        assert error_code(await s.call_tool("no_such_tool", {})) == "invalid_input"
        plan_id = await _start(s)
        failed = await s.call_tool("say", {"plan_id": plan_id, "message": "data"})
        assert error_code(failed) == "model_unavailable"
    await h.runtime.stop()


async def test_rate_limited_reaches_the_client() -> None:
    h = in_memory_harness(max_calls=1)
    await h.runtime.start()
    async with h.session() as s:
        assert not (await s.call_tool("list_plans", {})).is_error
        assert error_code(await s.call_tool("list_plans", {})) == "rate_limited"
    await h.runtime.stop()
