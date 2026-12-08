from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from engine.app.core.dag import DAGValidationError
from engine.app.core.orchestrator import OrchestrationError, create_workflow, get_workflow, list_workflows
from engine.app.db import get_db
from engine.app.schemas.workflows import WorkflowCreate, WorkflowOut

router = APIRouter(prefix="/workflows", tags=["workflows"])


@router.post("", response_model=WorkflowOut, status_code=201)
def register_workflow(payload: WorkflowCreate, db: Session = Depends(get_db)) -> WorkflowOut:
    definition = payload.model_dump(by_alias=True)
    try:
        row = create_workflow(db, definition)
    except DAGValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return WorkflowOut.model_validate(row)


@router.get("", response_model=list[WorkflowOut])
def list_all_workflows(db: Session = Depends(get_db)) -> list[WorkflowOut]:
    return [WorkflowOut.model_validate(w) for w in list_workflows(db)]


@router.get("/{workflow_id}", response_model=WorkflowOut)
def get_one_workflow(workflow_id: str, db: Session = Depends(get_db)) -> WorkflowOut:
    try:
        row = get_workflow(db, workflow_id)
    except OrchestrationError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return WorkflowOut.model_validate(row)
