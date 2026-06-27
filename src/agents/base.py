"""
Base agent contract — every specialized agent implements this interface.

No LangChain/CrewAI wrappers: each agent is a plain Python class whose
`run` coroutine accepts step inputs plus upstream context and yields progress
chunks before returning a structured result dict.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, AsyncIterator

from src.models import AgentRole, TaskStep


class BaseAgent(ABC):
    role: AgentRole

    def __init__(self, simulate_failure: bool = False, failure_message: str = ""):
        self.simulate_failure = simulate_failure
        self.failure_message = failure_message or f"{self.role.value} simulated failure"

    @abstractmethod
    async def run(
        self,
        step: TaskStep,
        context: dict[str, Any],
    ) -> AsyncIterator[str | dict[str, Any]]:
        """
        Execute the step. Yields human-readable progress strings, then a final
        dict payload as the last yielded value (detected by caller via type check).
        """
        ...  # pragma: no cover

    async def _maybe_fail(self, attempt: int) -> None:
        """Raise on simulated failure (used in demos/tests)."""
        if self.simulate_failure and attempt == 1:
            raise RuntimeError(self.failure_message)
