#!/usr/bin/env python3
"""
CLI entry point — run the agentic task system and stream events to stdout.

Examples:
  python -m src.main "Find sources on agentic AI, analyze trade-offs, and write a report"
  python -m src.main "Write a brief on solar energy" --fail-step step_analyze
  python -m src.main --demo-failure
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

# Allow running as `python -m src.main` from repo root
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.models import EventType
from src.orchestrator import TaskOrchestrator


def _format_event(event) -> str:
    prefix = f"[{event.type.value}]"
    if event.step_id:
        prefix += f" ({event.step_id})"
    return f"{prefix} {event.message}"


async def run_task(
    task: str,
    fail_step: str | None = None,
    json_output: bool = False,
) -> int:
    overrides = {fail_step: True} if fail_step else None
    orchestrator = TaskOrchestrator(failure_overrides=overrides)

    plan = orchestrator.plan(task)
    if not json_output:
        print("=== Task Plan ===")
        print(plan.rationale)
        for step in plan.steps:
            deps = f" (depends on: {', '.join(step.depends_on)})" if step.depends_on else ""
            print(f"  - [{step.agent.value}] {step.id}: {step.description}{deps}")
        print("\n=== Streaming Execution ===\n")

    exit_code = 0
    async for event in orchestrator.execute(task):
        if json_output:
            print(json.dumps({
                "type": event.type.value,
                "step_id": event.step_id,
                "message": event.message,
                "data": event.data,
            }))
        else:
            print(_format_event(event))
            if event.type == EventType.PIPELINE_FAILED:
                exit_code = 1
            if event.type == EventType.FINAL_REPORT:
                print("\n=== Final Report ===\n")
                print(event.data.get("report", ""))

    return exit_code


async def demo_failure() -> int:
    """Demonstrate retry-on-failure then successful completion."""
    task = (
        "Retrieve information about failure handling in AI pipelines, "
        "analyze the findings, and write a summary report"
    )
    print("=== DEMO: Simulated failure on step_analyze (attempt 1) ===\n")
    print("The analyzer fails once with a simulated error, triggers a retry,")
    print("then succeeds on attempt 2. Watch for [step_retried] events.\n")

    return await run_task(task, fail_step="step_analyze")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Agentic multi-step task orchestration system",
    )
    parser.add_argument(
        "task",
        nargs="?",
        default=(
            "Find sources about agentic AI orchestration, analyze the key themes, "
            "and write a structured report with recommendations"
        ),
        help="Complex multi-part task description",
    )
    parser.add_argument(
        "--fail-step",
        metavar="STEP_ID",
        help="Simulate failure on first attempt for a step (e.g. step_retrieve, step_analyze)",
    )
    parser.add_argument(
        "--demo-failure",
        action="store_true",
        help="Run built-in failure/retry demonstration",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit events as JSON lines",
    )
    args = parser.parse_args()

    if args.demo_failure:
        code = asyncio.run(demo_failure())
    else:
        code = asyncio.run(run_task(args.task, args.fail_step, args.json))

    sys.exit(code)


if __name__ == "__main__":
    main()
