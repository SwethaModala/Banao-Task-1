"""
Async pipeline executor with manual batching and streaming events.

Architecture:
  1. compute_execution_batches() groups independent steps
  2. Each batch runs via asyncio.gather (parallel within batch)
  3. Events stream through an asyncio.Queue consumed by the caller
  4. Failures route through classify_failure() for retry/skip/abort
"""

from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator

from src.agents import create_agent
from src.batching import compute_execution_batches
from src.failures import FailureAction, classify_failure
from src.models import (
    EventType,
    StepResult,
    StepStatus,
    StreamEvent,
    TaskStep,
)


class TaskPipeline:
    def __init__(
        self,
        steps: list[TaskStep],
        failure_overrides: dict[str, bool] | None = None,
    ):
        self.steps = steps
        self.failure_overrides = failure_overrides or {}
        self.batches = compute_execution_batches(steps)
        self.context: dict[str, Any] = {}
        self.results: dict[str, StepResult] = {}

    async def run(self) -> AsyncIterator[StreamEvent]:
        """Execute all batches and yield streaming events."""
        yield StreamEvent(
            type=EventType.PLAN_CREATED,
            message=f"Execution plan: {len(self.batches)} batch(es), {len(self.steps)} step(s)",
            data={
                "batches": [
                    [{"id": s.id, "agent": s.agent.value} for s in batch]
                    for batch in self.batches
                ]
            },
        )

        for batch_index, batch in enumerate(self.batches):
            yield StreamEvent(
                type=EventType.BATCH_STARTED,
                message=f"Starting batch {batch_index + 1}/{len(self.batches)} "
                f"({len(batch)} step(s) in parallel)",
                data={"batch_index": batch_index, "step_ids": [s.id for s in batch]},
            )

            tasks = [self._execute_step_with_handling(step) for step in batch]
            batch_outcomes = await asyncio.gather(*tasks)

            for events, should_abort in batch_outcomes:
                for event in events:
                    yield event
                if should_abort:
                    yield StreamEvent(
                        type=EventType.PIPELINE_FAILED,
                        message="Pipeline aborted due to unrecoverable step failure",
                        data={"completed_steps": list(self.results.keys())},
                    )
                    return

        yield StreamEvent(
            type=EventType.PIPELINE_COMPLETED,
            message="All steps finished successfully",
            data={
                "results": {
                    step_id: {
                        "status": result.status.value,
                        "attempts": result.attempts,
                    }
                    for step_id, result in self.results.items()
                }
            },
        )

    async def _execute_step_with_handling(
        self,
        step: TaskStep,
    ) -> tuple[list[StreamEvent], bool]:
        """Run one step with retry/skip logic. Returns (events, abort_flag)."""
        events: list[StreamEvent] = []
        attempt = 0

        while True:
            attempt += 1
            events.append(
                StreamEvent(
                    type=EventType.STEP_STARTED,
                    step_id=step.id,
                    message=f"[{step.agent.value}] {step.description} (attempt {attempt})",
                    data={"agent": step.agent.value, "attempt": attempt},
                )
            )

            result, step_events, agent_output = await self._run_single_attempt(step, attempt)
            events.extend(step_events)

            if result.status == StepStatus.COMPLETED:
                self.results[step.id] = result
                self.context[step.id] = agent_output
                events.append(
                    StreamEvent(
                        type=EventType.STEP_COMPLETED,
                        step_id=step.id,
                        message=f"Step '{step.id}' completed",
                        data={"output_keys": list(agent_output.keys())},
                    )
                )
                return events, False

            decision = classify_failure(step, result)

            if decision.action == FailureAction.RETRY:
                events.append(
                    StreamEvent(
                        type=EventType.STEP_RETRIED,
                        step_id=step.id,
                        message=f"Retrying '{step.id}': {decision.reason}",
                        data={"attempt": attempt, "error": result.error},
                    )
                )
                continue

            if decision.action == FailureAction.SKIP:
                skipped = StepResult(
                    step_id=step.id,
                    agent=step.agent,
                    status=StepStatus.SKIPPED,
                    error=result.error,
                    attempts=attempt,
                )
                self.results[step.id] = skipped
                events.append(
                    StreamEvent(
                        type=EventType.STEP_FAILED,
                        step_id=step.id,
                        message=f"Step '{step.id}' skipped: {decision.reason}",
                        data={"error": result.error, "action": "skip"},
                    )
                )
                return events, False

            # ABORT
            self.results[step.id] = result
            events.append(
                StreamEvent(
                    type=EventType.STEP_FAILED,
                    step_id=step.id,
                    message=f"Step '{step.id}' failed: {decision.reason}",
                    data={"error": result.error, "action": "abort"},
                )
            )
            return events, True

    async def _run_single_attempt(
        self,
        step: TaskStep,
        attempt: int,
    ) -> tuple[StepResult, list[StreamEvent], dict[str, Any]]:
        events: list[StreamEvent] = []
        simulate = self.failure_overrides.get(step.id, False)

        agent = create_agent(step.agent, simulate_failure=simulate)
        run_context = {**self.context, "_attempt": attempt}

        agent_output: dict[str, Any] = {}
        try:
            async for chunk in agent.run(step, run_context):
                if isinstance(chunk, dict):
                    agent_output = chunk
                else:
                    events.append(
                        StreamEvent(
                            type=EventType.STEP_PROGRESS,
                            step_id=step.id,
                            message=str(chunk),
                            data={"agent": step.agent.value},
                        )
                    )
        except Exception as exc:
            return (
                StepResult(
                    step_id=step.id,
                    agent=step.agent,
                    status=StepStatus.FAILED,
                    error=str(exc),
                    attempts=attempt,
                ),
                events,
                {},
            )

        if not agent_output:
            return (
                StepResult(
                    step_id=step.id,
                    agent=step.agent,
                    status=StepStatus.FAILED,
                    error="Agent produced no output payload",
                    attempts=attempt,
                ),
                events,
                {},
            )

        return (
            StepResult(
                step_id=step.id,
                agent=step.agent,
                status=StepStatus.COMPLETED,
                output=agent_output,
                attempts=attempt,
            ),
            events,
            agent_output,
        )

    def get_final_report(self) -> str | None:
        write_result = self.results.get("step_write")
        if write_result and write_result.status == StepStatus.COMPLETED:
            return write_result.output.get("report")
        return None
