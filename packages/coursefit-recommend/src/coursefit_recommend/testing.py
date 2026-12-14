"""Scripted gateway for deterministic U4, U5, and U8 tests."""

from collections import deque
from collections.abc import Iterable

from coursefit_contracts._base import ContractModel
from coursefit_recommend.budget import TurnBudget
from coursefit_recommend.model_types import ModelResult, PromptPayload, TaskName


class FakeModelGateway:
    def __init__(
        self, responses: Iterable[tuple[TaskName, ContractModel | Exception]] = ()
    ) -> None:
        self._responses = deque(responses)
        self.calls: list[tuple[TaskName, PromptPayload]] = []

    async def complete_structured[T: ContractModel](
        self,
        task: TaskName,
        prompt: PromptPayload,
        schema: type[T],
        *,
        budget: TurnBudget,
        allow_fallback: bool = True,
    ) -> ModelResult[T]:
        self.calls.append((task, prompt))
        if not self._responses:
            raise AssertionError(f"no scripted response for {task}")
        expected, response = self._responses.popleft()
        if expected != task:
            raise AssertionError(f"expected {expected}, received {task}")
        if isinstance(response, Exception):
            raise response
        return ModelResult(schema.model_validate(response.model_dump()), "fake", 0.0)
