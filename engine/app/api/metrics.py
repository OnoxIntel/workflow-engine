from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from engine.app.core.scheduler import RunStatus, TaskStatus
from engine.app.db import get_db
from engine.app.models.db import Run, TaskRun
from engine.app.schemas.workflows import MetricsOut

router = APIRouter(tags=["metrics"])


def _compute_metrics(db: Session) -> MetricsOut:
    runs = list(db.scalars(select(Run)).all())
    tasks = list(db.scalars(select(TaskRun)).all())

    runs_by_status: dict[str, int] = {s.value: 0 for s in RunStatus}
    for r in runs:
        runs_by_status[r.status.value] = runs_by_status.get(r.status.value, 0) + 1

    tasks_by_status: dict[str, int] = {s.value: 0 for s in TaskStatus}
    durations: dict[str, list[int]] = defaultdict(list)
    retries_total = 0
    failures_total = 0

    for t in tasks:
        tasks_by_status[t.status.value] = tasks_by_status.get(t.status.value, 0) + 1
        if t.duration_ms is not None:
            durations[t.task_name].append(t.duration_ms)
        if t.attempt_count > 1:
            retries_total += max(t.attempt_count - 1, 0)
        if t.status == TaskStatus.FAILED:
            failures_total += 1

    # failures_total counts terminally failed tasks; retries_total counts extra attempts.

    latency: dict[str, float] = {}
    for name, values in durations.items():
        latency[name] = round(sum(values) / len(values), 2)

    return MetricsOut(
        runs_total=len(runs),
        runs_by_status=runs_by_status,
        tasks_total=len(tasks),
        tasks_by_status=tasks_by_status,
        task_latency_ms=latency,
        task_retries_total=retries_total,
        task_failures_total=failures_total,
    )


@router.get("/metrics", response_model=MetricsOut)
def metrics_json(db: Session = Depends(get_db)) -> MetricsOut:
    return _compute_metrics(db)


@router.get("/metrics/prometheus", response_class=PlainTextResponse)
def metrics_prometheus(db: Session = Depends(get_db)) -> str:
    m = _compute_metrics(db)
    lines: list[str] = []
    lines.append("# HELP workflow_runs_total Total workflow runs.")
    lines.append("# TYPE workflow_runs_total gauge")
    lines.append(f"workflow_runs_total {m.runs_total}")
    for status, count in m.runs_by_status.items():
        lines.append(f'workflow_runs_by_status{{status="{status}"}} {count}')
    lines.append("# HELP workflow_tasks_total Total task runs.")
    lines.append("# TYPE workflow_tasks_total gauge")
    lines.append(f"workflow_tasks_total {m.tasks_total}")
    for status, count in m.tasks_by_status.items():
        lines.append(f'workflow_tasks_by_status{{status="{status}"}} {count}')
    lines.append("# HELP workflow_task_latency_ms Average task duration in milliseconds.")
    lines.append("# TYPE workflow_task_latency_ms gauge")
    for name, value in m.task_latency_ms.items():
        lines.append(f'workflow_task_latency_ms{{task_name="{name}"}} {value}')
    lines.append("# HELP workflow_task_retries_total Total task retries.")
    lines.append("# TYPE workflow_task_retries_total counter")
    lines.append(f"workflow_task_retries_total {m.task_retries_total}")
    lines.append("# HELP workflow_task_failures_total Total terminal task failures.")
    lines.append("# TYPE workflow_task_failures_total counter")
    lines.append(f"workflow_task_failures_total {m.task_failures_total}")
    return "\n".join(lines) + "\n"
