# Agentic Multi-Step Task System

A from-scratch orchestration system that accepts complex user requests, decomposes them into ordered steps, assigns each step to a specialized agent (**Retriever**, **Analyzer**, **Writer**), executes steps via an async pipeline with **manual batching**, **streams partial outputs**, and applies **explicit failure handling** (retry / skip / abort).

No LangChain, CrewAI, or other black-box agent frameworks — every layer (decomposition, batching, agent dispatch, retries) is implemented in plain Python with `asyncio`.

## Quick Start

```bash
# Install dev dependencies
pip install -r requirements.txt

# Run default demo task
python -m src.main

# Custom task
python -m src.main "Find sources on renewable energy, analyze market trends, and write a report"

# Demonstrate failure + retry (analyzer fails once, then succeeds)
python -m src.main --demo-failure

# Simulate unrecoverable failure (retriever aborts pipeline)
python -m src.main "Find and analyze AI sources" --fail-step step_retrieve

# Run tests
pytest -v
```

## Architecture Overview

```
User Task
    │
    ▼
┌─────────────┐
│ Decomposer  │  Pattern-based step planning (retrieve → analyze → write)
└──────┬──────┘
       ▼
┌─────────────┐
│  Batching   │  Topological layers → parallel batches, serial across batches
└──────┬──────┘
       ▼
┌─────────────┐
│  Pipeline   │  asyncio.gather per batch, stream events, failure policies
└──────┬──────┘
       ▼
┌──────────────────────────────────────┐
│ Retriever │ Analyzer │ Writer        │  Specialized agents (plain classes)
└──────────────────────────────────────┘
```

See [docs/SYSTEM_DESIGN.md](docs/SYSTEM_DESIGN.md) for full architecture and data flow.

## Project Structure

| Path | Purpose |
|------|---------|
| `src/decomposer.py` | Breaks natural-language tasks into `TaskStep` objects |
| `src/batching.py` | Manual topological batching (Kahn layering) |
| `src/pipeline.py` | Async executor, streaming, retry/skip/abort |
| `src/failures.py` | Failure classification policies |
| `src/agents/` | Retriever, Analyzer, Writer implementations |
| `src/orchestrator.py` | Public API |
| `data/knowledge_base.json` | Local corpus for retrieval demo |
| `tests/` | Unit and integration tests |
| `docs/` | System design, post-mortem, video script |

## Why No Black-Box Framework?

Frameworks hide batch boundaries, retry semantics, and context passing. This project implements those concerns explicitly so operators can inspect, log, and modify behavior. LLM calls can be added inside individual agents without changing the orchestration layer.

## Deliverables

- **System design:** [docs/SYSTEM_DESIGN.md](docs/SYSTEM_DESIGN.md)
- **Post-mortem:** [docs/POST_MORTEM.md](docs/POST_MORTEM.md)
- **Video script:** [docs/VIDEO_SCRIPT.md](docs/VIDEO_SCRIPT.md) (3–5 min demo outline)

## License

MIT
