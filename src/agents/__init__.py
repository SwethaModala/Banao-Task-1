"""Specialized agents for the multi-step pipeline."""

from src.agents.analyzer import AnalyzerAgent
from src.agents.base import BaseAgent
from src.agents.retriever import RetrieverAgent
from src.agents.writer import WriterAgent
from src.models import AgentRole

AGENT_REGISTRY: dict[AgentRole, type[BaseAgent]] = {
    AgentRole.RETRIEVER: RetrieverAgent,
    AgentRole.ANALYZER: AnalyzerAgent,
    AgentRole.WRITER: WriterAgent,
}


def create_agent(role: AgentRole, **kwargs) -> BaseAgent:
    return AGENT_REGISTRY[role](**kwargs)
