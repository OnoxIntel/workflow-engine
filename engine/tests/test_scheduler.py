from __future__ import annotations

from engine.app.core.dag import parse_workflow
from engine.app.core.orchestrator import (
    claim_task,
    complete_task_failure,
    complete_task_success,
    create_run,
    create_workflow,
    resume_run,
)
from engine.app.core.scheduler import RunStatus, TaskStatus, plan_next_tasks


def _definition():
    return {
        "name": "demo",
        "tasks": [
            {"name": "a", "handler": "etl.extract"},
            {"name": "b", "handler": "etl.transform", "depends_on": ["a"]},
            {"name": "c", "handler": "etl.load", "depends_on": ["b"]},
        ],
    }


def test_plan_next_tasks_skips_downstream_on_failure() -> None:
    wf = parse_workflow(_definition())
    status_map = {"a": TaskStatus.FAILED, "b": TaskStatus.PENDING, "c": TaskStatus.PENDING}
    to_enqueue, to_skip = plan_next_tasks(wf, status_map)
    assert to_enqueue == []
    assert sorted(to_skip) == ["b", "c"]


def test_create_run_enqueues_only_root_tasks(db_session, fake_redis) -> None:
    wf = create_workflow(db_session, _definition())
    run = create_run(db_session, fake_redis, "q", wf.id, {})
    # only task a has no deps
    assert len(fake_redis.lists.get("q", [])) == 1
    db_session.refresh(run)
    assert run.status == RunStatus.PENDING
    task_statuses = {t.task_name: t.status for t in run.task_runs}
    assert task_statuses == {"a": TaskStatus.PENDING, "b": TaskStatus.PENDING, "c": TaskStatus.PENDING}


def test_resume_failed_run_does_not_reexecute_succeeded_tasks(db_session, fake_redis) -> None:
    wf = create_workflow(db_session, _definition())
    run = create_run(db_session, fake_redis, "q", wf.id, {})

    # Simulate: a succeeded, b failed (no retries), c skipped
    tasks = {t.task_name: t for t in run.task_runs}
    # Claim and succeed a
    claimed_a = claim_task(db_session, tasks["a"].id, "worker-1", 300)
    assert claimed_a is not None
    complete_task_success(db_session, fake_redis, "q", tasks["a"].id, "worker-1", {"ok": True}, 10)

    # Now b should be enqueued; claim and fail it (no retries)
    tasks_b = db_session.get(type(tasks["b"]), tasks["b"].id)
    assert tasks_b is not None
    assert tasks_b.status == TaskStatus.PENDING
    claimed_b = claim_task(db_session, tasks["b"].id, "worker-1", 300)
    assert claimed_b is not None
    complete_task_failure(db_session, fake_redis, "q", tasks["b"].id, "worker-1", "boom", 5)

    db_session.refresh(run)
    statuses = {t.task_name: t.status for t in run.task_runs}
    assert statuses["a"] == TaskStatus.SUCCEEDED
    assert statuses["b"] == TaskStatus.FAILED
    assert statuses["c"] == TaskStatus.SKIPPED
    assert run.status == RunStatus.FAILED

    # Clear leftover queue messages from earlier steps to isolate resume behavior.
    fake_redis.lists["q"] = []
    fake_redis.delete(f"run:{run.id}:queued")

    # Resume: only b and c should reset; a must remain succeeded
    resumed = resume_run(db_session, fake_redis, "q", run.id)
    statuses_after = {t.task_name: t.status for t in resumed.task_runs}
    assert statuses_after["a"] == TaskStatus.SUCCEEDED
    assert statuses_after["b"] == TaskStatus.PENDING
    assert statuses_after["c"] == TaskStatus.PENDING

    # Only b should be enqueued now (a already succeeded, c depends on b)
    import json

    queued_task_ids = [json.loads(m)["task_run_id"] for m in fake_redis.lists.get("q", [])]
    assert queued_task_ids == [tasks["b"].id]


def test_retry_requeues_task_then_succeeds(db_session, fake_redis) -> None:
    definition = {
        "name": "retry-demo",
        "tasks": [
            {"name": "flaky", "handler": "demo.flaky", "retries": 2, "backoff_seconds": 0, "backoff_factor": 1},
        ],
    }
    wf = create_workflow(db_session, definition)
    run = create_run(db_session, fake_redis, "q", wf.id, {})
    task = run.task_runs[0]

    # first attempt fails -> should be requeued (retry 1 of 2)
    claimed = claim_task(db_session, task.id, "w1", 300)
    assert claimed is not None
    complete_task_failure(db_session, fake_redis, "q", task.id, "w1", "fail-1", 1)
    db_session.refresh(task)
    assert task.status == TaskStatus.PENDING
    assert task.attempt_count == 1

    # second attempt fails -> retry 2 of 2
    # clear dedupe was set by requeue; need to claim
    # but dedupe blocks schedule_run; claim works directly on PENDING
    # simulate worker picking it up again
    fake_redis.srem(f"run:{run.id}:queued", task.id)
    claimed2 = claim_task(db_session, task.id, "w1", 300)
    assert claimed2 is not None
    complete_task_failure(db_session, fake_redis, "q", task.id, "w1", "fail-2", 1)
    db_session.refresh(task)
    assert task.status == TaskStatus.PENDING
    assert task.attempt_count == 2

    # third attempt succeeds
    fake_redis.srem(f"run:{run.id}:queued", task.id)
    claimed3 = claim_task(db_session, task.id, "w1", 300)
    assert claimed3 is not None
    complete_task_success(db_session, fake_redis, "q", task.id, "w1", {"ok": True}, 1)
    db_session.refresh(task)
    assert task.status == TaskStatus.SUCCEEDED
    assert task.attempt_count == 3


def test_claim_is_atomic_only_one_worker_wins(db_session, fake_redis) -> None:
    wf = create_workflow(db_session, _definition())
    run = create_run(db_session, fake_redis, "q", wf.id, {})
    task = run.task_runs[0]

    first = claim_task(db_session, task.id, "worker-a", 300)
    # second claim should fail because status is no longer pending
    second = claim_task(db_session, task.id, "worker-b", 300)

    assert first is not None
    assert second is None
    db_session.refresh(task)
    assert task.worker_id == "worker-a"
    assert task.attempt_count == 1
