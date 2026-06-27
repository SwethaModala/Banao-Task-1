# Video Script (3–5 Minutes)

Use this script to record your explanation video. Each section includes commands to run on screen.

---

## Intro (30 sec)

**Say:**

> "This is my agentic multi-step task system. It takes a complex user request, decomposes it into steps, assigns each step to a specialized agent — Retriever, Analyzer, or Writer — and runs them through an async pipeline with manual batching and streaming output. Everything is built in plain Python without LangChain or similar black-box frameworks."

**Show:** README architecture diagram or `docs/SYSTEM_DESIGN.md` component diagram.

---

## Happy Path Demo (90 sec)

**Run:**

```bash
python -m src.main "Find sources about agentic AI, analyze key themes, and write a structured report"
```

**Point out while output streams:**

1. **Task plan** — three steps with dependency chain.
2. **`batch_started`** — three sequential batches (retrieve → analyze → write).
3. **`step_progress`** — retriever searching KB, analyzer extracting insights, writer streaming chunks.
4. **`pipeline_completed`** and **Final Report** markdown.

**Say:**

> "The decomposer uses explicit pattern rules — not a hidden planner. Batching uses topological sorting in `batching.py`. The pipeline calls `asyncio.gather` only within each batch."

**Optional:** Open `src/batching.py` and `src/pipeline.py` briefly.

---

## Failure + Recovery Demo (90 sec)

**Run:**

```bash
python -m src.main --demo-failure
```

**Point out:**

1. `[step_analyze]` fails on attempt 1 with "simulated failure".
2. `[step_retried]` — failure handler classified it as transient.
3. Attempt 2 succeeds; pipeline completes.

**Say:**

> "Failure handling is in `failures.py` — retriever failures abort, analyzer failures can retry or skip, writer failures abort. No magic retry decorator."

---

## Abort Demo (45 sec)

**Run:**

```bash
python -m src.main "Find AI sources and write a report" --fail-step step_retrieve
```

**Point out:**

1. Retriever fails → `pipeline_failed`.
2. Analyzer and Writer never start.

**Say:**

> "This shows graceful degradation boundaries — without retrieval data, continuing would produce garbage output."

---

## Architecture Wrap-Up (30 sec)

**Say:**

> "Trade-offs: I used keyword retrieval for transparency over embedding search, and explicit failure policies over generic retries. At scale, I'd externalize step context to a persistent store. Full details are in the post-mortem and system design docs."

**Show:** `docs/POST_MORTEM.md` headings.

---

## Recording Tips

- Terminal font size 16+ for readability.
- Split screen: terminal + relevant source file.
- Total target: 3–5 minutes.
- Tools: OBS, Loom, or Windows Xbox Game Bar (Win+G).

---

## Checklist Before Submitting

- [ ] Happy path runs cleanly
- [ ] Failure retry demo shows `step_retried`
- [ ] Abort demo shows `pipeline_failed`
- [ ] Mention no black-box frameworks
- [ ] Link to GitHub repo in video description
