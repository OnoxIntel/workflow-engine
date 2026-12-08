from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from redis import Redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from engine.app.core.dag import WorkflowDef, parse_workflow
from engine.app.core.scheduler import RunStatus, TaskSnapshot, TaskStatus, compute_run_status, plan_next_tasks
from engine.app.models.db import Run, TaskAttempt, TaskRun, Workflow
from engine.app.redis_client import enqueue_task, enqueue_task_delayed, move_due_delayed


class OrchestrationError(ValueError):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def workflow_def_from_row(workflow: Workflow) -> WorkflowDef:
    return parse_workflow(workflow.definition)


def create_workflow(db: Session, definition: dict[str, Any]) -> Workflow:
    wf_def = parse_workflow(definition)  # validates
    row = Workflow(name=wf_def.name, description=wf_def.description, definition=definition)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_workflow(db: Session, workflow_id: str) -> Workflow:
    row = db.get(Workflow, workflow_id)
    if row is None:
        raise OrchestrationError(f"Workflow '{workflow_id}' not found.")
    return row


def list_workflows(db: Session) -> list[Workflow]:
    return list(db.scalars(select(Workflow).order_by(Workflow.created_at.desc())).all())


def create_run(db: Session, redis: Redis[str], queue_name: str, workflow_id: str, params: dict[str, Any]) -> Run:
    workflow = get_workflow(db, workflow_id)
    wf_def = workflow_def_from_row(workflow)
    run = Run(workflow_id=workflow.id, status=RunStatus.PENDING, params=params)
    db.add(run)
    db.flush()

    for task in wf_def.tasks:
        merged_params = {**task.params, **params.get(task.name, {})}
        # Also allow global params under "_global" to be merged
        global_params = params.get("_global", {})
        if isinstance(global_params, dict):
            merged_params = {**global_params, **task.params, **params.get(task.name, {})}
        db.add(
            TaskRun(
                run_id=run.id,
                task_name=task.name,
                handler=task.handler,
                status=TaskStatus.PENDING,
                attempt_count=0,
                max_retries=task.retries,
                timeout_seconds=task.timeout_seconds,
                backoff_seconds=task.backoff_seconds,
                backoff_factor=task.backoff_factor,
                depends_on=list(task.depends_on),
                params=merged_params,
            )
        )
    db.commit()
    db.refresh(run)
    schedule_run(db, redis, queue_name, run.id)
    db.refresh(run)
    return run


def get_run(db: Session, run_id: str) -> Run:
    run = db.get(Run, run_id)
    if run is None:
        raise OrchestrationError(f"Run '{run_id}' not found.")
    return run


def list_runs(db: Session) -> list[Run]:
    return list(db.scalars(select(Run).order_by(Run.created_at.desc())).all())


def _task_status_map(run: Run) -> dict[str, TaskStatus]:
    return {t.task_name: t.status for t in run.task_runs}


def schedule_run(db: Session, redis: Redis[str], queue_name: str, run_id: str) -> list[str]:
    """Enqueue ready tasks for a run. Returns enqueued task_run IDs."""
    run = get_run(db, run_id)
    if run.status in (RunStatus.PAUSED, RunStatus.CANCELED, RunStatus.SUCCEEDED, RunStatus.FAILED):
        return []
    # Move due delayed retries
    move_due_delayed(redis, queue_name)

    wf_def = workflow_def_from_row(run.workflow)
    status_map = _task_status_map(run)
    to_enqueue, to_skip = plan_next_tasks(wf_def, status_map)

    for task_name in to_skip:
        task = _get_task_run(run, task_name)
        if task.status == TaskStatus.PENDING:
            task.status = TaskStatus.SKIPPED
            task.finished_at = _now()
            task.error = "Skipped because an upstream dependency failed."

    enqueued: list[str] = []
    for task_name in to_enqueue:
        task = _get_task_run(run, task_name)
        if task.status != TaskStatus.PENDING:
            continue
        dedupe_key = f"run:{run.id}:queued"
        # Best-effort dedupe. DB atomic claim is the real idempotency guard.
        if redis.sismember(dedupe_key, task.id):
            continue
        redis.sadd(dedupe_key, task.id)
        enqueue_task(redis, queue_name, {"task_run_id": task.id, "run_id": run.id})
        enqueued.append(task.id)

    # Update run status
    db.flush()
    db.refresh(run)
    new_status = compute_run_status([_snap(t) for t in run.task_runs])
    _apply_run_status(run, new_status)
    db.commit()
    return enqueued


def _snap(task: TaskRun) -> "TaskSnapshot":
    return TaskSnapshot(name=task.task_name, status=task.status)


def _get_task_run(run: Run, task_name: str) -> TaskRun:
    for t in run.task_runs:
        if t.task_name == task_name:
            return t
    raise OrchestrationError(f"Task '{task_name}' not found in run '{run.id}'.")


def _apply_run_status(run: Run, status: RunStatus) -> None:
    # Don't override terminal canceled/paused states here except through explicit actions.
    if run.status == RunStatus.CANCELED:
        return
    if run.status == RunStatus.PAUSED and status not in (RunStatus.SUCCEEDED, RunStatus.FAILED):
        return
    run.status = status
    if status == RunStatus.RUNNING and run.started_at is None:
        run.started_at = _now()
    if status in (RunStatus.SUCCEEDED, RunStatus.FAILED, RunStatus.CANCELED):
        run.finished_at = _now()


def claim_task(db: Session, task_run_id: str, worker_id: str, lease_seconds: int) -> TaskRun | None:
    """Atomically claim a pending task for execution. Returns the task or None."""
    now = _now()
    task = db.get(TaskRun, task_run_id)
    if task is None:
        return None
    # Atomic claim: only if still pending
    rows = (
        db.query(TaskRun)
        .filter(TaskRun.id == task_run_id, TaskRun.status == TaskStatus.PENDING)
        .update(
            {
                TaskRun.status: TaskStatus.RUNNING,
                TaskRun.worker_id: worker_id,
                TaskRun.started_at: now,
                TaskRun.lease_expires_at: datetime.fromtimestamp(time.time() + lease_seconds, tz=timezone.utc),
                TaskRun.updated_at: now,
            }
        )
    )
    if rows != 1:
        db.rollback()
        return None

    # Record attempt
    db.refresh(task)
    attempt_number = task.attempt_count + 1
    task.attempt_count = attempt_number
    attempt = TaskAttempt(
        task_run_id=task.id,
        attempt_number=attempt_number,
        status=TaskStatus.RUNNING,
        worker_id=worker_id,
        started_at=now,
    )
    db.add(attempt)

    # Mark run running
    run = db.get(Run, task.run_id)
    if run and run.status == RunStatus.PENDING:
        run.status = RunStatus.RUNNING
        if run.started_at is None:
            run.started_at = now
    db.commit()
    db.refresh(task)
    return task


def complete_task_success(
    db: Session,
    redis: Redis[str],
    queue_name: str,
    task_run_id: str,
    worker_id: str,
    output: dict[str, Any] | None,
    duration_ms: int,
) -> None:
    task = db.get(TaskRun, task_run_id)
    if task is None:
        return
    # Idempotency: only transition from running by same worker (or allow if running)
    if task.status != TaskStatus.RUNNING:
        return
    now = _now()
    task.status = TaskStatus.SUCCEEDED
    task.finished_at = now
    task.duration_ms = duration_ms
    task.output = output
    task.error = None
    task.worker_id = worker_id
    task.lease_expires_at = None
    task.updated_at = now

    attempt = _latest_attempt(db, task.id)
    if attempt and attempt.status == TaskStatus.RUNNING:
        attempt.status = TaskStatus.SUCCEEDED
        attempt.finished_at = now
        attempt.duration_ms = duration_ms
        attempt.output = output

    db.commit()
    schedule_run(db, redis, queue_name, task.run_id)


def complete_task_failure(
    db: Session,
    redis: Redis[str],
    queue_name: str,
    task_run_id: str,
    worker_id: str,
    error: str,
    duration_ms: int,
) -> None:
    task = db.get(TaskRun, task_run_id)
    if task is None:
        return
    if task.status != TaskStatus.RUNNING:
        return
    now = _now()

    attempt = _latest_attempt(db, task.id)
    if attempt and attempt.status == TaskStatus.RUNNING:
        attempt.status = TaskStatus.FAILED
        attempt.finished_at = now
        attempt.duration_ms = duration_ms
        attempt.error = error

    # Retry?
    if task.attempt_count <= task.max_retries:
        delay = task.backoff_seconds * (task.backoff_factor ** max(task.attempt_count - 1, 0))
        delay = min(delay, 300.0)
        task.status = TaskStatus.PENDING
        task.error = error
        task.worker_id = None
        task.lease_expires_at = None
        task.updated_at = now
        # Remove dedupe so the task can be re-enqueued.
        redis.srem(f"run:{task.run_id}:queued", task.id)
        db.commit()
        payload = {"task_run_id": task.id, "run_id": task.run_id}
        # Mark as queued to prevent schedule_run from bypassing the delay.
        redis.sadd(f"run:{task.run_id}:queued", task.id)
        if delay <= 0:
            enqueue_task(redis, queue_name, payload)
        else:
            enqueue_task_delayed(redis, queue_name, payload, time.time() + delay)
        return

    # No retries left -> fail task
    task.status = TaskStatus.FAILED
    task.finished_at = now
    task.duration_ms = duration_ms
    task.error = error
    task.worker_id = None
    task.lease_expires_at = None
    task.updated_at = now
    db.commit()
    schedule_run(db, redis, queue_name, task.run_id)


def _latest_attempt(db: Session, task_run_id: str) -> TaskAttempt | None:
    return db.scalar(
        select(TaskAttempt)
        .where(TaskAttempt.task_run_id == task_run_id)
        .order_by(TaskAttempt.attempt_number.desc())
        .limit(1)
    )


def pause_run(db: Session, run_id: str) -> Run:
    run = get_run(db, run_id)
    if run.status in (RunStatus.SUCCEEDED, RunStatus.FAILED, RunStatus.CANCELED):
        raise OrchestrationError(f"Cannot pause run in status '{run.status.value}'.")
    run.status = RunStatus.PAUSED
    db.commit()
    db.refresh(run)
    return run


def cancel_run(db: Session, run_id: str) -> Run:
    run = get_run(db, run_id)
    if run.status in (RunStatus.SUCCEEDED, RunStatus.FAILED, RunStatus.CANCELED):
        raise OrchestrationError(f"Cannot cancel run in status '{run.status.value}'.")
    run.status = RunStatus.CANCELED
    run.finished_at = _now()
    # Mark pending tasks as skipped
    for t in run.task_runs:
        if t.status in (TaskStatus.PENDING, TaskStatus.RUNNING):
            t.status = TaskStatus.SKIPPED
            t.finished_at = _now()
            t.error = "Run canceled."
    db.commit()
    db.refresh(run)
    return run


def resume_run(db: Session, redis: Redis[str], queue_name: str, run_id: str) -> Run:
    run = get_run(db, run_id)
    if run.status not in (RunStatus.FAILED, RunStatus.PAUSED):
        raise OrchestrationError(f"Can only resume failed or paused runs (got '{run.status.value}').")

    # Reset non-succeeded tasks. Crucially: do NOT touch succeeded tasks.
    for t in run.task_runs:
        if t.status == TaskStatus.SUCCEEDED:
            continue
        t.status = TaskStatus.PENDING
        t.error = None
        t.worker_id = None
        t.lease_expires_at = None
        t.finished_at = None
        t.duration_ms = None
        t.attempt_count = 0
        t.output = None
    run.status = RunStatus.PENDING
    run.finished_at = None
    run.error = None

    # Clear dedupe set so tasks can be re-enqueued
    redis.delete(f"run:{run.id}:queued")
    db.commit()
    schedule_run(db, redis, queue_name, run.id)
    db.refresh(run)
    return run


def reap_stale_tasks(db: Session, redis: Redis[str], queue_name: str) -> int:
    """Re-queue tasks whose lease expired (worker likely died).

    This makes execution resilient to worker crashes. The task is returned to PENDING
    and will be picked up by another worker; the DB claim ensures no double execution.
    """
    now = _now()
    stale = list(
        db.scalars(
            select(TaskRun).where(
                TaskRun.status == TaskStatus.RUNNING,
                TaskRun.lease_expires_at.is_not(None),
                TaskRun.lease_expires_at < now,
            )
        ).all()
    )
    count = 0
    for task in stale:
        run = db.get(Run, task.run_id)
        if run is None or run.status in (RunStatus.PAUSED, RunStatus.CANCELED, RunStatus.SUCCEEDED, RunStatus.FAILED):
            continue
        task.status = TaskStatus.PENDING
        task.worker_id = None
        task.lease_expires_at = None
        task.error = (task.error or "") + " [requeued: worker lease expired]"
        redis.srem(f"run:{task.run_id}:queued", task.id)
        db.commit()
        redis.sadd(f"run:{task.run_id}:queued", task.id)
        enqueue_task(redis, queue_name, {"task_run_id": task.id, "run_id": task.run_id})
        count += 1
    return count
