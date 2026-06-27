"""
Writer agent — composes the final user-facing deliverable.

Merges analyzer insights (or raw retrieval results) into a structured report
using explicit string templating — no hidden prompt chain object.
"""

from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator

from src.agents.base import BaseAgent
from src.models import AgentRole, TaskStep


class WriterAgent(BaseAgent):
    role = AgentRole.WRITER

    async def run(
        self,
        step: TaskStep,
        context: dict[str, Any],
    ) -> AsyncIterator[str | dict[str, Any]]:
        topic = step.inputs.get("topic", "unknown topic")
        report_format = step.inputs.get("format", "structured_report")

        analysis_step = step.inputs.get("analysis_step")
        source_step = step.inputs.get("source_step")

        yield f"Planning {report_format} for: {topic}"
        await asyncio.sleep(0.05)
        await self._maybe_fail(attempt=context.get("_attempt", 1))

        sections: list[str] = [f"# Report: {topic}\n"]

        if analysis_step and analysis_step in context:
            analysis = context[analysis_step]
            sections.append("## Key Themes\n")
            for theme in analysis.get("themes", []):
                sections.append(f"- {theme}")

            sections.append("\n## Insights\n")
            for block in analysis.get("insights", []):
                sections.append(f"\n### {block.get('source_title', 'Source')}\n")
                for point in block.get("key_points", []):
                    sections.append(f"- {point}")

        elif source_step and source_step in context:
            retrieval = context[source_step]
            sections.append("## Retrieved Sources\n")
            for doc in retrieval.get("documents", []):
                sections.append(
                    f"- **{doc.get('title')}** (score={doc.get('relevance_score', 'n/a')})"
                )
        else:
            sections.append("\n## Summary\nNo upstream context available; wrote minimal stub.\n")

        report_body = "\n".join(sections)
        yield "Streaming report sections..."
        # Simulate token/chunk streaming to the user
        chunk_size = 80
        for index in range(0, len(report_body), chunk_size):
            chunk = report_body[index : index + chunk_size]
            yield f"[chunk] {chunk}"
            await asyncio.sleep(0.02)

        yield {
            "topic": topic,
            "format": report_format,
            "report": report_body,
            "word_count": len(report_body.split()),
        }
