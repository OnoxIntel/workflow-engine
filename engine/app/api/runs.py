from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from engine.app.config import get_settings
from engine.app.core.dag import DAGValidationError
from engine.app.core.orchestrator import (
    OrchestrationError,
    cancel_run,
    create_run,
    get_run,
    list_runs,
    pause_run,
    resume_run,
)
from engine.app.db import get_db
from engine.app.models.db import Run
from engine.app.redis_client import get_redis
from engine.app.schemas.workflows import RunActionOut, RunCreate, RunDetail, RunOut, TaskRunOut

router = APIRouter(prefix="/runs", tags=["runs"])


def _run_to_detail(run: Run) -> RunDetail:
    return RunDetail(
        id=run.id,
        workflow_id=run.workflow_id,
        status=run.status,
        params=run.params,
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
        error=run.error,
        workflow_name=run.workflow.name if run.workflow else "",
        task_runs=[TaskRunOut.model_validate(t) for t in run.task_runs],
    )


@router.post("", response_model=RunOut, status_code=201)
def start_run(payload: RunCreate, db: Session = Depends(get_db)) -> RunOut:
    settings = get_settings()
    redis = get_redis()
    try:
        run = create_run(db, redis, settings.queue_name, payload.workflow_id, payload.params)
    except (OrchestrationError, DAGValidationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        redis.close()
    return RunOut.model_validate(run)


@router.get("", response_model=list[RunOut])
def list_all_runs(db: Session = Depends(get_db)) -> list[RunOut]:
    return [RunOut.model_validate(r) for r in list_runs(db)]


@router.get("/{run_id}", response_model=RunDetail)
def get_run_detail(run_id: str, db: Session = Depends(get_db)) -> RunDetail:
    try:
        run = get_run(db, run_id)
    except OrchestrationError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _run_to_detail(run)


@router.post("/{run_id}/pause", response_model=RunActionOut)
def pause(run_id: str, db: Session = Depends(get_db)) -> RunActionOut:
    try:
        run = pause_run(db, run_id)
    except OrchestrationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return RunActionOut(run_id=run.id, status=run.status, action="pause")


@router.post("/{run_id}/resume", response_model=RunActionOut)
def resume(run_id: str, db: Session = Depends(get_db)) -> RunActionOut:
    settings = get_settings()
    redis = get_redis()
    try:
        run = resume_run(db, redis, settings.queue_name, run_id)
    except OrchestrationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        redis.close()
    return RunActionOut(run_id=run.id, status=run.status, action="resume")


@router.post("/{run_id}/cancel", response_model=RunActionOut)
def cancel(run_id: str, db: Session = Depends(get_db)) -> RunActionOut:
    try:
        run = cancel_run(db, run_id)
    except OrchestrationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return RunActionOut(run_id=run.id, status=run.status, action="cancel")
