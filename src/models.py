"""Shared data models for the orchestration pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class AgentRole(str, Enum):
    RETRIEVER = "retriever"
    ANALYZER = "analyzer"
    WRITER = "writer"


class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class EventType(str, Enum):
    PLAN_CREATED = "plan_created"
    BATCH_STARTED = "batch_started"
    STEP_STARTED = "step_started"
    STEP_PROGRESS = "step_progress"
    STEP_COMPLETED = "step_completed"
    STEP_FAILED = "step_failed"
    STEP_RETRIED = "step_retried"
    PIPELINE_COMPLETED = "pipeline_completed"
    PIPELINE_FAILED = "pipeline_failed"
    FINAL_REPORT = "final_report"


@dataclass
class TaskStep:
    """A single unit of work assigned to one specialized agent."""

    id: str
    description: str
    agent: AgentRole
    depends_on: list[str] = field(default_factory=list)
    inputs: dict[str, Any] = field(default_factory=dict)
    max_retries: int = 2


@dataclass
class StepResult:
    step_id: str
    agent: AgentRole
    status: StepStatus
    output: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    attempts: int = 1


@dataclass
class StreamEvent:
    """Partial output emitted while the pipeline runs."""

    type: EventType
    message: str
    step_id: str | None = None
    data: dict[str, Any] = field(default_factory=dict)
