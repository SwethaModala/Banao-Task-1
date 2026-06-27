# System Design Document

## 1. Overview

This system orchestrates multi-step AI workflows without opaque agent frameworks. A user submits a complex natural-language task; the system decomposes it, schedules steps with explicit dependency-aware batching, dispatches work to specialized agents, streams progress events, and recovers from failures using transparent policies.

### Design Goals

| Goal | Approach |
|------|----------|
| Understandability | Plain Python classes, no hidden chains |
| Throughput | Parallel execution within independent batches |
| Responsiveness | Async generators yield progress chunks |
| Reliability | Per-role retry / skip / abort policies |
| Extensibility | Swap agent internals (e.g. add LLM) without touching pipeline |

---

## 2. Component Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        TaskOrchestrator                          │
│  plan(task) → DecompositionPlan                                │
│  execute(task) → AsyncIterator[StreamEvent]                      │
└────────────────────────────┬────────────────────────────────────┘
                             │
         ┌───────────────────┼───────────────────┐
         ▼                   ▼                   ▼
┌─────────────────┐ ┌─────────────────┐ ┌─────────────────────────┐
│   Decomposer    │ │    Batching     │ │       Pipeline          │
│  NLP patterns   │ │  Kahn layering  │ │  asyncio.gather/batch │
│  → TaskStep[]   │ │  → batch[][]    │ │  failure handler        │
└─────────────────┘ └─────────────────┘ └───────────┬─────────────┘
                                                    │
                    ┌───────────────────────────────┼───────────────┐
                    ▼                               ▼               ▼
            ┌──────────────┐              ┌──────────────┐  ┌──────────────┐
            │  Retriever   │──context──▶  │   Analyzer   │─▶│    Writer    │
            │  KB search   │              │  extractive  │  │   report     │
            └──────────────┘              └──────────────┘  └──────────────┘
```

---

## 3. Data Flow

### 3.1 Input → Plan

1. User task string enters `decompose_task()`.
2. Regex patterns detect retrieval, analysis, and writing intents.
3. Output: ordered `TaskStep` list with `depends_on` edges mirroring data flow.

**Example**

```
Input:  "Find sources on agentic AI, analyze themes, write a report"

Steps:
  step_retrieve  [retriever]  deps: []
  step_analyze   [analyzer]   deps: [step_retrieve]
  step_write     [writer]     deps: [step_analyze]
```

### 3.2 Plan → Batches

`compute_execution_batches()` performs topological layering:

- Batch 1: all steps with zero unresolved dependencies (may run in parallel).
- After batch completes, decrement in-degrees; repeat.

For the example above: three batches of one step each (strict pipeline). If two independent retrievals existed, they would share batch 1.

### 3.3 Batch → Agent Execution

For each step in a batch:

1. Pipeline emits `STEP_STARTED`.
2. Agent `run()` async generator yields progress strings → `STEP_PROGRESS` events.
3. Final dict payload stored in shared `context[step_id]`.
4. Downstream steps read upstream outputs by step id.

### 3.4 Context Passing

The pipeline maintains:

```python
context: dict[str, Any]  # step_id → agent output dict
```

Agents receive the full context plus `_attempt` for retry tracking. This is intentional: no magic "memory" object — just a dict passed through the call stack.

### 3.5 Streaming Events

All runtime activity surfaces as `StreamEvent` objects:

| Event | When |
|-------|------|
| `plan_created` | Batches computed |
| `batch_started` | Before `asyncio.gather` |
| `step_started` | Agent invocation begins |
| `step_progress` | Agent yields interim string |
| `step_completed` | Agent returned payload |
| `step_retried` | Failure policy chose retry |
| `step_failed` | Skip or abort |
| `pipeline_completed` | All batches done |
| `final_report` | Writer output available |

CLI or API consumers iterate `async for event in orchestrator.execute(task)` — true streaming, not post-hoc aggregation.

---

## 4. Agent Responsibilities

### Retriever

- Loads `data/knowledge_base.json`.
- Scores documents via token overlap (cosine-like, pure Python).
- Output: `{ query, documents[], count }`.

### Analyzer

- Reads `context[source_step].documents`.
- Selects top sentences per document by keyword overlap with topic.
- Output: `{ topic, insights[], themes[] }`.

### Writer

- Consumes analyzer output (or falls back to raw retrieval).
- Builds markdown report; streams `[chunk]` progress for UX demo.
- Output: `{ report, word_count, format }`.

Each agent is a subclass of `BaseAgent` implementing `async def run(...) -> AsyncIterator[str | dict]`.

---

## 5. Failure Handling

Failures are classified in `classify_failure()`:

```
                    ┌──────────────┐
                    │ Step failed  │
                    └──────┬───────┘
                           ▼
              ┌────────────────────────┐
              │ Transient error?       │
              │ (timeout, rate limit,    │
              │  simulated failure)      │
              └─────┬──────────┬─────────┘
                 yes│          │no
                    ▼          ▼
              ┌─────────┐  ┌──────────────────┐
              │ RETRY   │  │ Role-based policy │
              └─────────┘  └────────┬─────────┘
                                    │
              ┌─────────────────────┼─────────────────────┐
              ▼                     ▼                     ▼
        Retriever fail        Analyzer fail         Writer fail
           ABORT                 SKIP                  ABORT
```

- **Retry:** re-invoke same step with incremented `_attempt`.
- **Skip:** mark `SKIPPED`, continue pipeline (writer uses retrieval fallback).
- **Abort:** emit `PIPELINE_FAILED`, stop execution.

Simulated failures (`--fail-step`, `--demo-failure`) trigger retry on attempt 1 because `"simulated failure"` matches transient markers.

---

## 6. Async / Pipeline Model

```python
for batch in batches:
    outcomes = await asyncio.gather(*[
        execute_step_with_handling(step) for step in batch
    ])
    if any_abort:
        return
```

- **Serial across batches** preserves dependency order.
- **Parallel within batch** maximizes concurrency for independent steps.
- No thread pools or process pools — single-event-loop asyncio suitable for I/O-bound agents (API calls, file reads).

---

## 7. Manual Batching Rationale

We reject framework "auto-parallel" because:

1. **Observability:** Each `batch_started` event marks a schedulable unit.
2. **Determinism:** Same DAG → same batch boundaries → reproducible logs.
3. **Control:** Operators can cap batch width or inject delays per batch in production.

The algorithm is ~40 lines of Kahn layering in `batching.py` — auditable in code review.

---

## 8. Extension Points

| Extension | Where to change |
|-----------|-----------------|
| LLM-backed decomposition | Replace pattern rules in `decomposer.py` |
| Vector retrieval | Swap `_search()` in `RetrieverAgent` |
| Persistent job queue | Wrap `TaskPipeline.run()` with message broker |
| HTTP SSE streaming | Map `StreamEvent` → Server-Sent Events in API layer |
| Custom agents | Register in `AGENT_REGISTRY` |

---

## 9. Technology Stack

- **Language:** Python 3.11+
- **Concurrency:** `asyncio`, `asyncio.gather`
- **Storage:** Local JSON knowledge base (demo)
- **Testing:** `pytest`, `pytest-asyncio`
- **Dependencies:** stdlib-only runtime; pytest optional for dev

---

## 10. Sequence Diagram (Happy Path)

```mermaid
sequenceDiagram
    participant User
    participant Orchestrator
    participant Decomposer
    participant Pipeline
    participant Retriever
    participant Analyzer
    participant Writer

    User->>Orchestrator: execute(task)
    Orchestrator->>Decomposer: decompose_task(task)
    Decomposer-->>Orchestrator: TaskStep[]
    Orchestrator->>Pipeline: run(steps)
    Pipeline->>Retriever: run(step_retrieve)
    Retriever-->>Pipeline: documents (stream progress)
    Pipeline->>Analyzer: run(step_analyze)
    Analyzer-->>Pipeline: insights (stream progress)
    Pipeline->>Writer: run(step_write)
    Writer-->>Pipeline: report (chunk stream)
    Pipeline-->>Orchestrator: pipeline_completed
    Orchestrator-->>User: final_report event
```

---

## 11. Security & Operational Notes

- Knowledge base is local static JSON — no external network required for demo.
- If LLM APIs are added, API keys should load from environment variables, never committed.
- Rate-limit retries should use exponential backoff in production (constant delay used in demo).
