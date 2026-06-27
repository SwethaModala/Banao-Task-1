"""
Retriever agent — fetches relevant documents from a local knowledge base.

Implements simple TF-IDF-like keyword scoring in pure Python (no vector DB
framework). Real deployments could swap `_search` for embeddings + ANN lookup
while keeping the same agent interface.
"""

from __future__ import annotations

import asyncio
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, AsyncIterator

from src.agents.base import BaseAgent
from src.models import AgentRole, TaskStep

DEFAULT_KB_PATH = Path(__file__).resolve().parents[2] / "data" / "knowledge_base.json"


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class RetrieverAgent(BaseAgent):
    role = AgentRole.RETRIEVER

    def __init__(
        self,
        knowledge_base_path: Path | None = None,
        simulate_failure: bool = False,
        failure_message: str = "",
    ):
        super().__init__(simulate_failure, failure_message)
        self.kb_path = knowledge_base_path or DEFAULT_KB_PATH
        self._documents: list[dict[str, Any]] | None = None

    def _load_documents(self) -> list[dict[str, Any]]:
        if self._documents is not None:
            return self._documents
        with open(self.kb_path, encoding="utf-8") as handle:
            payload = json.load(handle)
        self._documents = payload["documents"]
        return self._documents

    def _search(self, query: str, top_k: int = 5) -> list[dict[str, Any]]:
        documents = self._load_documents()
        query_terms = Counter(_tokenize(query))
        if not query_terms:
            return documents[:top_k]

        scored: list[tuple[float, dict[str, Any]]] = []
        for doc in documents:
            doc_terms = Counter(_tokenize(doc["title"] + " " + doc["content"]))
            # Cosine-like overlap score without IDF precomputation (explicit & readable)
            dot = sum(query_terms[t] * doc_terms.get(t, 0) for t in query_terms)
            query_norm = math.sqrt(sum(v * v for v in query_terms.values()))
            doc_norm = math.sqrt(sum(v * v for v in doc_terms.values())) or 1.0
            score = dot / (query_norm * doc_norm)
            scored.append((score, doc))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [
            {**doc, "relevance_score": round(score, 4)}
            for score, doc in scored[:top_k]
            if score > 0
        ] or [doc for _, doc in scored[:top_k]]

    async def run(
        self,
        step: TaskStep,
        context: dict[str, Any],
    ) -> AsyncIterator[str | dict[str, Any]]:
        query = step.inputs.get("query", step.description)
        top_k = int(step.inputs.get("top_k", 5))

        yield f"Loading knowledge base from {self.kb_path.name}"
        await asyncio.sleep(0.05)

        yield f"Searching for: {query!r} (top_k={top_k})"
        await self._maybe_fail(attempt=context.get("_attempt", 1))

        results = self._search(query, top_k=top_k)
        yield f"Found {len(results)} document(s)"

        yield {
            "query": query,
            "documents": results,
            "count": len(results),
        }
