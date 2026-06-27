"""
Task decomposer — breaks a complex user request into ordered steps.

We use explicit keyword/pattern rules rather than a black-box agent framework.
Each detected sub-goal maps to a specialized agent with dependency edges that
mirror the natural data flow: retrieve → analyze → write.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.models import AgentRole, TaskStep


@dataclass
class DecompositionPlan:
    original_task: str
    steps: list[TaskStep]
    rationale: str


# Patterns that signal each phase of a research-style multi-step task.
_RETRIEVE_PATTERNS = (
    r"\b(find|search|retrieve|gather|collect|look up|fetch)\b",
    r"\b(sources|references|data|information|facts|documents)\b",
)
_ANALYZE_PATTERNS = (
    r"\b(analy[sz]e|compare|evaluate|assess|summari[sz]e|synthesize)\b",
    r"\b(pros and cons|trade-?offs|patterns|insights|implications)\b",
)
_WRITE_PATTERNS = (
    r"\b(write|draft|compose|create|produce|report|document|explain)\b",
    r"\b(summary|report|article|brief|recommendation|conclusion)\b",
)


def _matches_any(text: str, patterns: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(re.search(pattern, lowered) for pattern in patterns)


def _extract_topic(task: str) -> str:
    """Pull a short topic phrase from the user request for agent inputs."""
    cleaned = re.sub(r"\s+", " ", task.strip())
    # Drop common imperative prefixes
    cleaned = re.sub(
        r"^(please\s+)?(can you\s+)?(help me\s+)?",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    return cleaned[:200] if cleaned else "the requested topic"


def decompose_task(task: str) -> DecompositionPlan:
    """
    Decompose a multi-part natural language task into discrete ordered steps.

    Always produces at least a writer step; adds retriever/analyzer steps when
    the request language implies those phases.
    """
    topic = _extract_topic(task)
    needs_retrieve = _matches_any(task, _RETRIEVE_PATTERNS)
    needs_analyze = _matches_any(task, _ANALYZE_PATTERNS)
    needs_write = _matches_any(task, _WRITE_PATTERNS)

    # Default pipeline for vague requests: full retrieve → analyze → write
    if not (needs_retrieve or needs_analyze or needs_write):
        needs_retrieve = needs_analyze = needs_write = True

    steps: list[TaskStep] = []
    rationale_parts: list[str] = []

    if needs_retrieve:
        steps.append(
            TaskStep(
                id="step_retrieve",
                description=f"Retrieve relevant information about: {topic}",
                agent=AgentRole.RETRIEVER,
                inputs={"query": topic, "top_k": 5},
            )
        )
        rationale_parts.append("retrieval phase detected")

    if needs_analyze:
        analyze_deps = ["step_retrieve"] if needs_retrieve else []
        analyze_inputs: dict = {"topic": topic}
        if needs_retrieve:
            analyze_inputs["source_step"] = "step_retrieve"

        steps.append(
            TaskStep(
                id="step_analyze",
                description=f"Analyze findings and extract insights for: {topic}",
                agent=AgentRole.ANALYZER,
                depends_on=analyze_deps,
                inputs=analyze_inputs,
            )
        )
        rationale_parts.append("analysis phase detected")

    if needs_write or not steps:
        write_deps: list[str] = []
        write_inputs: dict = {"topic": topic, "format": "structured_report"}

        if needs_analyze:
            write_deps.append("step_analyze")
            write_inputs["analysis_step"] = "step_analyze"
        elif needs_retrieve:
            write_deps.append("step_retrieve")
            write_inputs["source_step"] = "step_retrieve"

        steps.append(
            TaskStep(
                id="step_write",
                description=f"Write final deliverable covering: {topic}",
                agent=AgentRole.WRITER,
                depends_on=write_deps,
                inputs=write_inputs,
            )
        )
        rationale_parts.append("writing phase detected")

    rationale = (
        f"Decomposed into {len(steps)} step(s): "
        + ", ".join(rationale_parts)
        + ". Dependencies follow data flow (upstream outputs feed downstream steps)."
    )

    return DecompositionPlan(original_task=task, steps=steps, rationale=rationale)
