import asyncio
import json

import httpx
import pytest

from coursefit_contracts.fixtures import BUSY_PLAN
from coursefit_recommend import (
    AttemptUsage,
    InterviewEngine,
    ModelUnavailable,
    OpenRouterGateway,
    TurnBudget,
)
from coursefit_recommend.gateway import OPENROUTER_URL
from coursefit_recommend.model_types import PreferenceContext, SearchTerms, TaskName, TermPrompt

PROMPT = TermPrompt(preferences=PreferenceContext(interests=("design",)))


async def test_retry_then_fallback_and_usage() -> None:
    requests: list[str] = []
    attempts: list[AttemptUsage] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == OPENROUTER_URL
        body = json.loads(request.content)
        requests.append(body["model"])
        assert body["response_format"]["type"] == "json_schema"
        assert body["provider"]["require_parameters"] is True
        if len(requests) == 1:
            return httpx.Response(429)
        content = "invalid" if len(requests) == 2 else '{"terms":["design"]}'
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": content}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 4, "cost": 0.01},
            },
        )

    def record(task: TaskName, usage: AttemptUsage) -> None:
        assert task == "expand_terms"
        attempts.append(usage)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gateway = OpenRouterGateway(
            client,
            api_key="fake-key",
            primary_model="primary",
            fallback_model="fallback",
            on_attempt=record,
        )
        result = await gateway.complete_structured(
            "expand_terms", PROMPT, SearchTerms, budget=TurnBudget()
        )
    assert requests == ["primary", "primary", "fallback"]
    assert [item.outcome for item in attempts] == ["throttled", "invalid_response", "success"]
    assert attempts[0].cost_usd is None
    assert attempts[1].cost_usd == 0.01
    assert result.attempts == tuple(attempts)
    assert result.value.terms == ("design",) and result.used_fallback


@pytest.mark.parametrize(("status", "expected_attempts"), [(401, 1), (503, 2)])
async def test_configuration_failure_and_benchmark_mode(
    status: int, expected_attempts: int
) -> None:
    models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        models.append(json.loads(request.content)["model"])
        return httpx.Response(status)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gateway = OpenRouterGateway(
            client, api_key="fake-key", primary_model="primary", fallback_model="fallback"
        )
        with pytest.raises(ModelUnavailable):
            await gateway.complete_structured(
                "expand_terms", PROMPT, SearchTerms, budget=TurnBudget(), allow_fallback=False
            )
    assert models == ["primary"] * expected_attempts


async def test_deadline_expiry_and_caller_cancellation() -> None:
    began = asyncio.Event()
    attempts: list[AttemptUsage] = []

    async def handler(_: httpx.Request) -> httpx.Response:
        began.set()
        await asyncio.Future()
        raise AssertionError("expected cancellation")

    loop = asyncio.get_running_loop()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gateway = OpenRouterGateway(
            client,
            api_key="fake-key",
            primary_model="primary",
            on_attempt=lambda _, attempt: attempts.append(attempt),
        )
        with pytest.raises(ModelUnavailable):
            await gateway.complete_structured(
                "expand_terms", PROMPT, SearchTerms, budget=TurnBudget(deadline=loop.time())
            )
        assert not began.is_set()
        task = asyncio.create_task(
            gateway.complete_structured("expand_terms", PROMPT, SearchTerms, budget=TurnBudget())
        )
        await began.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert [attempt.outcome for attempt in attempts] == ["cancelled"]


async def test_live_payload_projection_omits_saved_calendar_and_identity() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        student_payload = json.loads(body["messages"][1]["content"])
        assert set(student_payload) == {
            "message",
            "preferences",
            "pending_question",
            "constraints",
            "assumption_keys",
        }
        assert str(BUSY_PLAN.client_id).encode() not in request.content
        assert str(BUSY_PLAN.id).encode() not in request.content
        assert b'"busy"' not in request.content
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        gateway = OpenRouterGateway(client, api_key="fake-key", primary_model="primary")
        await InterviewEngine(gateway).interpret(BUSY_PLAN, "Show results", budget=TurnBudget())
