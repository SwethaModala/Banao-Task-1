"""
Top-level orchestrator — ties decomposition, batching, and streaming together.
"""

from __future__ import annotations

from typing import AsyncIterator

from src.decomposer import DecompositionPlan, decompose_task
from src.models import EventType, StreamEvent
from src.pipeline import TaskPipeline


class TaskOrchestrator:
    """
    Public entry point for the agentic system.

    Usage:
        orchestrator = TaskOrchestrator()
        async for event in orchestrator.execute(user_task):
            print(event.message)
    """

    def __init__(self, failure_overrides: dict[str, bool] | None = None):
        self.failure_overrides = failure_overrides

    def plan(self, task: str) -> DecompositionPlan:
        return decompose_task(task)

    async def execute(self, task: str) -> AsyncIterator[StreamEvent]:
        plan = self.plan(task)
        pipeline = TaskPipeline(plan.steps, failure_overrides=self.failure_overrides)

        async for event in pipeline.run():
            yield event

        report = pipeline.get_final_report()
        if report:
            yield StreamEvent(
                type=EventType.FINAL_REPORT,
                message="Final deliverable ready",
                data={"report": report},
            )
