from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from engine.app.api.metrics import router as metrics_router
from engine.app.api.runs import router as runs_router
from engine.app.api.workflows import router as workflows_router
from engine.app.config import get_settings
from engine.app.db import engine
from engine.app.logging_utils import configure_logging
from engine.app.models.db import Base


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    # Create tables if they don't exist (Alembic migrations are the source of truth in prod).
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Fluxckore Workflow Engine", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(workflows_router)
app.include_router(runs_router)
app.include_router(metrics_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
