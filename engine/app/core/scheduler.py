from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from engine.app.core.dag import WorkflowDef, downstream_tasks, ready_tasks


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"


class RunStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    PAUSED = "paused"
    CANCELED = "canceled"


TERMINAL_TASK_STATUSES = {TaskStatus.SUCCEEDED, TaskStatus.FAILED, TaskStatus.SKIPPED}
TERMINAL_RUN_STATUSES = {RunStatus.SUCCEEDED, RunStatus.FAILED, RunStatus.CANCELED}


@dataclass(frozen=True)
class TaskSnapshot:
    name: str
    status: TaskStatus


def compute_run_status(tasks: list[TaskSnapshot]) -> RunStatus:
    """Derive the overall run status from task statuses.

    Precedence:
    - any running -> running
    - any pending (and none running) -> pending (or running if some already done)
    - all succeeded -> succeeded
    - any failed/skipped with no pending/running -> failed
    """
    statuses = [t.status for t in tasks]
    if any(s == TaskStatus.RUNNING for s in statuses):
        return RunStatus.RUNNING
    if any(s == TaskStatus.PENDING for s in statuses):
        # If some work already happened, the run is running.
        if any(s in (TaskStatus.SUCCEEDED, TaskStatus.FAILED, TaskStatus.SKIPPED) for s in statuses):
            return RunStatus.RUNNING
        return RunStatus.PENDING
    if statuses and all(s == TaskStatus.SUCCEEDED for s in statuses):
        return RunStatus.SUCCEEDED
    if any(s in (TaskStatus.FAILED, TaskStatus.SKIPPED) for s in statuses):
        return RunStatus.FAILED
    return RunStatus.PENDING


def plan_next_tasks(
    wf: WorkflowDef,
    task_statuses: dict[str, TaskStatus],
) -> tuple[list[str], list[str]]:
    """Return (tasks_to_enqueue, tasks_to_skip) based on current state.

    - tasks_to_enqueue: pending tasks whose deps all succeeded.
    - tasks_to_skip: pending tasks that are downstream of a failed/skipped task.
    """
    succeeded = {name for name, st in task_statuses.items() if st == TaskStatus.SUCCEEDED}
    running = {name for name, st in task_statuses.items() if st == TaskStatus.RUNNING}
    failed_or_skipped = {name for name, st in task_statuses.items() if st in (TaskStatus.FAILED, TaskStatus.SKIPPED)}

    to_skip = sorted(
        name
        for name in downstream_tasks(wf, failed_or_skipped)
        if task_statuses.get(name) == TaskStatus.PENDING
    )
    # Treat to-be-skipped as blocked so we don't enqueue them
    blocked_for_ready = failed_or_skipped | set(to_skip)
    to_enqueue = ready_tasks(wf, succeeded, running, blocked_for_ready)
    # Only enqueue tasks that are actually pending
    to_enqueue = [name for name in to_enqueue if task_statuses.get(name) == TaskStatus.PENDING]
    return to_enqueue, to_skip
