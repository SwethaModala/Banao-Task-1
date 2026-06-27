"""
Manual batching logic — no framework magic.

Given a list of steps with dependency edges, we compute execution batches:
  - Steps in the same batch have all dependencies satisfied by prior batches.
  - Steps within a batch may run concurrently (async gather).
  - Batches themselves run sequentially.

This is a topological layering (Kahn-style level assignment), implemented
explicitly so callers can inspect and log each batch boundary.
"""

from __future__ import annotations

from src.models import TaskStep


def compute_execution_batches(steps: list[TaskStep]) -> list[list[TaskStep]]:
    """
    Partition steps into ordered batches for parallel-within / serial-across execution.

    Raises ValueError if the dependency graph contains a cycle or unknown step id.
    """
    if not steps:
        return []

    step_map = {step.id: step for step in steps}
    for step in steps:
        for dep in step.depends_on:
            if dep not in step_map:
                raise ValueError(f"Step '{step.id}' depends on unknown step '{dep}'")

    # in_degree[step_id] = count of unresolved dependencies
    in_degree: dict[str, int] = {step.id: len(step.depends_on) for step in steps}
    dependents: dict[str, list[str]] = {step.id: [] for step in steps}
    for step in steps:
        for dep in step.depends_on:
            dependents[dep].append(step.id)

    remaining = set(step_map.keys())
    batches: list[list[TaskStep]] = []

    while remaining:
        ready_ids = sorted(
            step_id for step_id in remaining if in_degree[step_id] == 0
        )
        if not ready_ids:
            raise ValueError("Dependency cycle detected among task steps")

        batch = [step_map[step_id] for step_id in ready_ids]
        batches.append(batch)

        for step_id in ready_ids:
            remaining.remove(step_id)
            for child_id in dependents[step_id]:
                in_degree[child_id] -= 1

    return batches
