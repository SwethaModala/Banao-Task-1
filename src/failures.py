"""
Failure handling policies — explicit retry / skip / abort logic.

The pipeline consults these handlers after each step failure instead of
delegating to a framework's built-in retry decorator.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from src.models import AgentRole, StepResult, TaskStep


class FailureAction(str, Enum):
    RETRY = "retry"
    SKIP = "skip"
    ABORT = "abort"


@dataclass
class FailureDecision:
    action: FailureAction
    reason: str


# Steps we can safely skip without invalidating the entire pipeline.
_OPTIONAL_STEPS = frozenset({"step_analyze"})

# Transient errors worth retrying (string match on lowered message).
_TRANSIENT_MARKERS = (
    "timeout",
    "connection",
    "temporarily unavailable",
    "rate limit",
    "simulated failure",  # demo retries
)


def classify_failure(step: TaskStep, result: StepResult) -> FailureDecision:
    """
    Decide how to handle a failed step based on role, attempt count, and error text.

    Policy summary:
      - Retriever failure → abort (downstream steps need sources)
      - Analyzer failure  → skip if retries exhausted (writer can use raw docs)
      - Writer failure    → abort (no deliverable)
      - Transient errors  → retry until max_retries
    """
    error_text = (result.error or "").lower()
    attempts_left = step.max_retries - result.attempts

    # Critical-path agents: no retry — downstream steps need trustworthy inputs
    if step.agent == AgentRole.RETRIEVER:
        return FailureDecision(
            action=FailureAction.ABORT,
            reason="Retriever failure leaves pipeline without source data",
        )

    if step.agent == AgentRole.WRITER:
        return FailureDecision(
            action=FailureAction.ABORT,
            reason="Writer failure means no final deliverable can be produced",
        )

    if any(marker in error_text for marker in _TRANSIENT_MARKERS) and attempts_left > 0:
        return FailureDecision(
            action=FailureAction.RETRY,
            reason=f"Transient error detected; {attempts_left} retry(s) remaining",
        )

    if step.id in _OPTIONAL_STEPS or step.agent == AgentRole.ANALYZER:
        return FailureDecision(
            action=FailureAction.SKIP,
            reason="Analyzer is optional; writer will fall back to raw retrieval output",
        )

    if attempts_left > 0:
        return FailureDecision(
            action=FailureAction.RETRY,
            reason=f"Generic retry; {attempts_left} attempt(s) left",
        )

    return FailureDecision(
        action=FailureAction.ABORT,
        reason="Retries exhausted with no applicable fallback policy",
    )
