# Post-Mortem

Project: Agentic Multi-Step Task System  
Date: June 2025

---

## Summary

We built a transparent multi-agent orchestrator with explicit decomposition, topological batching, async pipeline execution, streaming events, and role-based failure policies — without relying on black-box agent frameworks.

---

## Scaling Issue (Encountered / Anticipated)

### In-memory context does not scale across workers

**Issue:** The pipeline stores all intermediate agent outputs in an in-process `context` dict. This works for single-process demos but breaks when steps are dispatched to multiple workers or when a long-running pipeline must survive process restarts.

**Impact at scale:**

- Worker A completes retrieval; Worker B running analysis cannot access A's context.
- Process crash loses all in-flight state.
- Memory grows linearly with concurrent pipelines × document payload size.

**Mitigation we would implement:**

1. Persist step outputs to a store (Redis, S3, or PostgreSQL JSONB) keyed by `(job_id, step_id)`.
2. Pass references (URLs / keys) through the context instead of full document bodies.
3. Make batch execution idempotent so retries re-read persisted upstream outputs.

We encountered this conceptually while designing parallel batch execution: `asyncio.gather` assumes shared memory. Horizontal scaling requires lifting context out of the process.

---

## Design Change in Hindsight

### Replace regex decomposer with schema-validated LLM planning

**Current design:** `decomposer.py` uses keyword patterns to infer retrieve/analyze/write steps.

**Problem:** Brittle on paraphrasing. A user saying "put together a research brief" might not match `_RETRIEVE_PATTERNS` and gets a suboptimal plan.

**Hindsight change:** Use a single structured LLM call that returns JSON matching a `TaskStep` Pydantic schema, then validate dependencies through the same `compute_execution_batches()` function. The batching and pipeline layers would stay unchanged — only the planner input mechanism would change.

**Why we kept patterns for v1:** Zero API key requirement, deterministic tests, and clear demonstration that decomposition is a separable concern from execution.

---

## Trade-Off 1: Explicit Policies vs. Generic Retry Decorators

| Choice | Benefit | Cost |
|--------|---------|------|
| **Explicit `classify_failure()` per role** (chosen) | Operators know exactly why analyzer skips but retriever aborts | More code when adding new agent types |
| **Generic retry wrapper on all agents** | Less boilerplate | Dangerous — retrying writer without idempotency can duplicate side effects; skipping wrong steps corrupts output |

**Reasoning:** Multi-step AI pipelines have heterogeneous failure semantics. A retriever outage is fundamentally different from an analyzer timeout. Explicit policies trade brevity for operability — the right call for production orchestration.

---

## Trade-Off 2: Keyword Retrieval vs. Embedding Search

| Choice | Benefit | Cost |
|--------|---------|------|
| **Token overlap scoring** (chosen) | No external deps, fully auditable, fast on small KB | Poor semantic recall ("LLM orchestration" won't match "agentic AI" well) |
| **Embedding + vector DB** | Strong semantic retrieval | Adds infra, latency, embedding cost, harder to debug scores |

**Reasoning:** For the assignment's focus on orchestration mechanics, a transparent scorer keeps the Retriever agent understandable in code review. Embeddings would be the first upgrade when knowledge base size or semantic gap becomes the bottleneck — without changing pipeline or batching code.

---

## Demo Failure Case (for video)

Run:

```bash
python -m src.main --demo-failure
```

**What happens:**

1. Analyzer raises `RuntimeError: analyzer simulated failure` on attempt 1.
2. `classify_failure()` detects transient marker → **RETRY**.
3. Attempt 2 succeeds (simulation only fails once).
4. Writer completes; `final_report` event emitted.

**Abort case:**

```bash
python -m src.main "Find AI sources and write a report" --fail-step step_retrieve
```

Retriever failure → **ABORT** → `pipeline_failed` (no downstream steps run).

---

## Lessons Learned

1. **Separate planning from execution** — tests can validate batching and failures without invoking agents.
2. **Stream early** — `step_progress` events make long-running pipelines feel responsive.
3. **Fail loudly with policy context** — every `step_failed` event includes `action: skip|abort` so users know whether recovery occurred.
