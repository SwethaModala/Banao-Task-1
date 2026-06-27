"""Tests for batching, decomposition, and pipeline failure handling."""

import pytest

from src.batching import compute_execution_batches
from src.decomposer import decompose_task
from src.failures import FailureAction, classify_failure
from src.models import AgentRole, StepResult, StepStatus, TaskStep
from src.orchestrator import TaskOrchestrator


class TestBatching:
    def test_linear_pipeline_produces_three_batches(self):
        steps = [
            TaskStep(id="a", description="", agent=AgentRole.RETRIEVER),
            TaskStep(id="b", description="", agent=AgentRole.ANALYZER, depends_on=["a"]),
            TaskStep(id="c", description="", agent=AgentRole.WRITER, depends_on=["b"]),
        ]
        batches = compute_execution_batches(steps)
        assert len(batches) == 3
        assert [s.id for s in batches[0]] == ["a"]
        assert [s.id for s in batches[1]] == ["b"]
        assert [s.id for s in batches[2]] == ["c"]

    def test_parallel_steps_share_one_batch(self):
        steps = [
            TaskStep(id="a", description="", agent=AgentRole.RETRIEVER),
            TaskStep(id="b", description="", agent=AgentRole.RETRIEVER),
            TaskStep(id="c", description="", agent=AgentRole.WRITER, depends_on=["a", "b"]),
        ]
        batches = compute_execution_batches(steps)
        assert len(batches) == 2
        assert {s.id for s in batches[0]} == {"a", "b"}

    def test_cycle_raises(self):
        steps = [
            TaskStep(id="a", description="", agent=AgentRole.RETRIEVER, depends_on=["b"]),
            TaskStep(id="b", description="", agent=AgentRole.ANALYZER, depends_on=["a"]),
        ]
        with pytest.raises(ValueError, match="cycle"):
            compute_execution_batches(steps)


class TestDecomposer:
    def test_full_pipeline_detected(self):
        task = "Find sources on AI, analyze trade-offs, and write a report"
        plan = decompose_task(task)
        assert len(plan.steps) == 3
        assert plan.steps[0].agent == AgentRole.RETRIEVER
        assert plan.steps[1].depends_on == ["step_retrieve"]

    def test_write_only_task(self):
        task = "Write a brief summary about cats"
        plan = decompose_task(task)
        assert len(plan.steps) == 1
        assert plan.steps[0].agent == AgentRole.WRITER


class TestFailurePolicies:
    def test_transient_error_retries(self):
        step = TaskStep(id="step_analyze", description="", agent=AgentRole.ANALYZER, max_retries=2)
        result = StepResult(
            step_id="step_analyze",
            agent=AgentRole.ANALYZER,
            status=StepStatus.FAILED,
            error="Connection timeout",
            attempts=1,
        )
        decision = classify_failure(step, result)
        assert decision.action == FailureAction.RETRY

    def test_retriever_failure_aborts(self):
        step = TaskStep(id="step_retrieve", description="", agent=AgentRole.RETRIEVER)
        result = StepResult(
            step_id="step_retrieve",
            agent=AgentRole.RETRIEVER,
            status=StepStatus.FAILED,
            error="KB not found",
            attempts=3,
        )
        decision = classify_failure(step, result)
        assert decision.action == FailureAction.ABORT


@pytest.mark.asyncio
async def test_pipeline_success():
    orchestrator = TaskOrchestrator()
    events = [event async for event in orchestrator.execute("Write a report on agentic AI")]
    types = [e.type.value for e in events]
    assert "pipeline_completed" in types


@pytest.mark.asyncio
async def test_pipeline_retriever_failure_aborts():
    orchestrator = TaskOrchestrator(failure_overrides={"step_retrieve": True})
    task = "Find sources on AI, analyze them, and write a report"
    events = [event async for event in orchestrator.execute(task)]
    assert any(e.type.value == "pipeline_failed" for e in events)


@pytest.mark.asyncio
async def test_pipeline_analyzer_failure_retries_and_completes():
    orchestrator = TaskOrchestrator(failure_overrides={"step_analyze": True})
    task = "Find sources on AI, analyze them, and write a report"
    events = [event async for event in orchestrator.execute(task)]
    retried = [e for e in events if e.type.value == "step_retried"]
    assert retried
    assert any(e.type.value == "pipeline_completed" for e in events)
