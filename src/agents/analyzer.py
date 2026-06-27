"""
Analyzer agent — synthesizes insights from retrieved documents.

Consumes upstream retriever output from the shared pipeline context. Performs
explicit extractive summarization (key sentence selection) rather than calling
an opaque chain abstraction.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any, AsyncIterator

from src.agents.base import BaseAgent
from src.models import AgentRole, TaskStep


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [part.strip() for part in parts if part.strip()]


def _score_sentence(sentence: str, keywords: set[str]) -> float:
    tokens = set(re.findall(r"[a-z0-9]+", sentence.lower()))
    overlap = len(tokens & keywords)
    return overlap + 0.1 * len(sentence.split())


class AnalyzerAgent(BaseAgent):
    role = AgentRole.ANALYZER

    async def run(
        self,
        step: TaskStep,
        context: dict[str, Any],
    ) -> AsyncIterator[str | dict[str, Any]]:
        topic = step.inputs.get("topic", "unknown topic")
        source_step = step.inputs.get("source_step", "step_retrieve")

        yield f"Gathering upstream results from '{source_step}'"
        await asyncio.sleep(0.05)

        upstream = context.get(source_step)
        if not upstream:
            raise ValueError(
                f"Analyzer requires output from '{source_step}' but none was found in context"
            )

        documents = upstream.get("documents", [])
        yield f"Analyzing {len(documents)} document(s) for topic: {topic}"
        await self._maybe_fail(attempt=context.get("_attempt", 1))

        keywords = set(re.findall(r"[a-z0-9]+", topic.lower()))
        insights: list[dict[str, Any]] = []
        themes: list[str] = []

        for doc in documents:
            sentences = _split_sentences(doc.get("content", ""))
            ranked = sorted(
                sentences,
                key=lambda s: _score_sentence(s, keywords),
                reverse=True,
            )
            top_sentences = ranked[:2]
            insight = {
                "source_id": doc.get("id"),
                "source_title": doc.get("title"),
                "key_points": top_sentences,
            }
            insights.append(insight)
            if doc.get("tags"):
                themes.extend(doc["tags"])

        unique_themes = sorted(set(themes))
        yield f"Extracted {len(insights)} insight block(s), {len(unique_themes)} theme(s)"

        yield {
            "topic": topic,
            "insights": insights,
            "themes": unique_themes,
            "document_count": len(documents),
        }
