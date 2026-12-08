from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from engine.app.core.scheduler import RunStatus, TaskStatus


class TaskDefIn(BaseModel):
    name: str = Field(..., min_length=1)
    handler: str = Field(..., min_length=1)
    depends_on: list[str] = Field(default_factory=list)
    params: dict[str, Any] = Field(default_factory=dict)
    retries: int = Field(default=0, ge=0)
    timeout_seconds: int = Field(default=300, gt=0)
    backoff_seconds: float = Field(default=1.0, ge=0)
    backoff_factor: float = Field(default=2.0, ge=1)


class EdgeIn(BaseModel):
    from_: str = Field(..., alias="from", min_length=1)
    to: str = Field(..., min_length=1)

    model_config = {"populate_by_name": True}


class WorkflowCreate(BaseModel):
    name: str = Field(..., min_length=1)
    description: str = ""
    tasks: list[TaskDefIn]
    edges: list[EdgeIn] = Field(default_factory=list)


class WorkflowOut(BaseModel):
    id: str
    name: str
    description: str
    definition: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class RunCreate(BaseModel):
    workflow_id: str
    params: dict[str, Any] = Field(default_factory=dict)


class TaskAttemptOut(BaseModel):
    id: str
    attempt_number: int
    status: TaskStatus
    worker_id: str | None = None
    started_at: datetime
    finished_at: datetime | None = None
    duration_ms: int | None = None
    error: str | None = None

    model_config = {"from_attributes": True}


class TaskRunOut(BaseModel):
    id: str
    task_name: str
    handler: str
    status: TaskStatus
    attempt_count: int
    max_retries: int
    timeout_seconds: int
    depends_on: list[str]
    params: dict[str, Any]
    worker_id: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration_ms: int | None = None
    error: str | None = None
    output: dict[str, Any] | None = None
    attempts: list[TaskAttemptOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class RunOut(BaseModel):
    id: str
    workflow_id: str
    status: RunStatus
    params: dict[str, Any]
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None

    model_config = {"from_attributes": True}


class RunDetail(RunOut):
    workflow_name: str
    task_runs: list[TaskRunOut] = Field(default_factory=list)


class RunActionOut(BaseModel):
    run_id: str
    status: RunStatus
    action: Literal["pause", "resume", "cancel"]


class MetricsOut(BaseModel):
    runs_total: int
    runs_by_status: dict[str, int]
    tasks_total: int
    tasks_by_status: dict[str, int]
    task_latency_ms: dict[str, float]
    task_retries_total: int
    task_failures_total: int
