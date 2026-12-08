from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any


class DAGValidationError(ValueError):
    """Raised when a workflow definition is not a valid DAG."""


@dataclass(frozen=True)
class TaskDef:
    name: str
    handler: str
    depends_on: tuple[str, ...] = ()
    params: dict[str, Any] = field(default_factory=dict)
    retries: int = 0
    timeout_seconds: int = 300
    backoff_seconds: float = 1.0
    backoff_factor: float = 2.0


@dataclass(frozen=True)
class WorkflowDef:
    name: str
    tasks: tuple[TaskDef, ...]
    description: str = ""


def _normalize_task(raw: dict[str, Any]) -> TaskDef:
    if "name" not in raw or not isinstance(raw["name"], str) or not raw["name"].strip():
        raise DAGValidationError("Each task must have a non-empty string 'name'.")
    if "handler" not in raw or not isinstance(raw["handler"], str) or not raw["handler"].strip():
        raise DAGValidationError(f"Task '{raw.get('name')}' must have a non-empty string 'handler'.")
    depends = raw.get("depends_on", [])
    if not isinstance(depends, list) or not all(isinstance(d, str) for d in depends):
        raise DAGValidationError(f"Task '{raw['name']}' has invalid 'depends_on' (must be a list of strings).")
    retries = raw.get("retries", 0)
    if not isinstance(retries, int) or retries < 0:
        raise DAGValidationError(f"Task '{raw['name']}' retries must be a non-negative integer.")
    timeout = raw.get("timeout_seconds", 300)
    if not isinstance(timeout, int) or timeout <= 0:
        raise DAGValidationError(f"Task '{raw['name']}' timeout_seconds must be a positive integer.")
    backoff = raw.get("backoff_seconds", 1.0)
    factor = raw.get("backoff_factor", 2.0)
    if not isinstance(backoff, (int, float)) or backoff < 0:
        raise DAGValidationError(f"Task '{raw['name']}' backoff_seconds must be >= 0.")
    if not isinstance(factor, (int, float)) or factor < 1:
        raise DAGValidationError(f"Task '{raw['name']}' backoff_factor must be >= 1.")
    return TaskDef(
        name=raw["name"].strip(),
        handler=raw["handler"].strip(),
        depends_on=tuple(depends),
        params=dict(raw.get("params", {})),
        retries=retries,
        timeout_seconds=timeout,
        backoff_seconds=float(backoff),
        backoff_factor=float(factor),
    )


def parse_workflow(data: dict[str, Any]) -> WorkflowDef:
    """Parse and validate a workflow definition from a dict (JSON/YAML)."""
    if "name" not in data or not isinstance(data["name"], str) or not data["name"].strip():
        raise DAGValidationError("Workflow must have a non-empty string 'name'.")
    raw_tasks = data.get("tasks")
    if not isinstance(raw_tasks, list) or len(raw_tasks) == 0:
        raise DAGValidationError("Workflow must have a non-empty 'tasks' list.")

    tasks = tuple(_normalize_task(t) for t in raw_tasks)

    # Merge explicit edges: [{"from": "a", "to": "b"}] means b depends on a
    edges = data.get("edges", [])
    if not isinstance(edges, list):
        raise DAGValidationError("'edges' must be a list.")
    extra_deps: dict[str, set[str]] = {t.name: set() for t in tasks}
    for edge in edges:
        if not isinstance(edge, dict) or "from" not in edge or "to" not in edge:
            raise DAGValidationError("Each edge must be an object with 'from' and 'to' keys.")
        src, dst = edge["from"], edge["to"]
        if not isinstance(src, str) or not isinstance(dst, str):
            raise DAGValidationError("Edge 'from' and 'to' must be strings.")
        extra_deps.setdefault(dst, set()).add(src)

    merged: list[TaskDef] = []
    for t in tasks:
        deps = tuple(dict.fromkeys([*t.depends_on, *sorted(extra_deps.get(t.name, set()))]))
        merged.append(
            TaskDef(
                name=t.name,
                handler=t.handler,
                depends_on=deps,
                params=t.params,
                retries=t.retries,
                timeout_seconds=t.timeout_seconds,
                backoff_seconds=t.backoff_seconds,
                backoff_factor=t.backoff_factor,
            )
        )

    wf = WorkflowDef(name=data["name"].strip(), tasks=tuple(merged), description=str(data.get("description", "")))
    validate_dag(wf)
    return wf


def validate_dag(wf: WorkflowDef) -> list[str]:
    """Validate DAG structure and return a topological order.

    Raises DAGValidationError on duplicate names, unknown dependencies, or cycles.
    """
    names = [t.name for t in wf.tasks]
    if len(names) != len(set(names)):
        seen: set[str] = set()
        dupes: list[str] = []
        for n in names:
            if n in seen:
                dupes.append(n)
            seen.add(n)
        raise DAGValidationError(f"Duplicate task names: {sorted(set(dupes))}")

    name_set = set(names)
    deps: dict[str, tuple[str, ...]] = {}
    for t in wf.tasks:
        for dep in t.depends_on:
            if dep not in name_set:
                raise DAGValidationError(f"Task '{t.name}' depends on unknown task '{dep}'.")
            if dep == t.name:
                raise DAGValidationError(f"Task '{t.name}' cannot depend on itself.")
        deps[t.name] = t.depends_on

    # Kahn's algorithm for topo sort + cycle detection
    indegree: dict[str, int] = {n: 0 for n in names}
    children: dict[str, list[str]] = {n: [] for n in names}
    for t in wf.tasks:
        for dep in t.depends_on:
            children[dep].append(t.name)
            indegree[t.name] += 1

    queue: deque[str] = deque([n for n in names if indegree[n] == 0])
    order: list[str] = []
    while queue:
        # Sort for deterministic order among ready nodes
        node = queue.popleft()
        order.append(node)
        for child in sorted(children[node]):
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
        # keep queue deterministic
        queue = deque(sorted(queue))

    if len(order) != len(names):
        remaining = [n for n in names if n not in set(order)]
        raise DAGValidationError(f"Workflow contains a cycle involving tasks: {sorted(remaining)}")

    return order


def topo_order(wf: WorkflowDef) -> list[str]:
    """Return task names in a valid topological execution order."""
    return validate_dag(wf)


def ready_tasks(wf: WorkflowDef, succeeded: set[str], running: set[str], failed_or_skipped: set[str]) -> list[str]:
    """Return tasks that are ready to run now.

    A task is ready when it is pending (not succeeded/running/failed/skipped) and all
    its dependencies have succeeded.
    """
    blocked = succeeded | running | failed_or_skipped
    ready: list[str] = []
    for t in wf.tasks:
        if t.name in blocked:
            continue
        if all(dep in succeeded for dep in t.depends_on):
            ready.append(t.name)
    return sorted(ready)


def downstream_tasks(wf: WorkflowDef, failed: set[str]) -> set[str]:
    """Return tasks that must be skipped because an upstream dependency failed/skipped."""
    # Build reverse adjacency: dep -> children
    children: dict[str, list[str]] = {t.name: [] for t in wf.tasks}
    for t in wf.tasks:
        for dep in t.depends_on:
            children[dep].append(t.name)

    skip: set[str] = set()
    stack = list(failed)
    while stack:
        node = stack.pop()
        for child in children.get(node, []):
            if child not in skip and child not in failed:
                skip.add(child)
                stack.append(child)
    return skip
