from __future__ import annotations

import os

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///./test_api.db")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from engine.app.api import runs as runs_api  # noqa: E402
from engine.app.db import get_db  # noqa: E402
from engine.app.main import app  # noqa: E402
from engine.app.models.db import Base  # noqa: E402
from engine.tests.conftest import FakeRedis  # noqa: E402


def _make_client():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    fake_redis = FakeRedis()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    # Patch redis getter used by runs router
    original_get_redis = runs_api.get_redis
    runs_api.get_redis = lambda: fake_redis  # type: ignore[assignment]
    client = TestClient(app)
    return client, fake_redis, original_get_redis


def _cleanup(original_get_redis):
    app.dependency_overrides.clear()
    runs_api.get_redis = original_get_redis  # type: ignore[assignment]


def test_register_workflow_and_reject_cycle() -> None:
    client, _, original = _make_client()
    try:
        ok = {
            "name": "ok",
            "tasks": [
                {"name": "a", "handler": "etl.extract"},
                {"name": "b", "handler": "etl.transform", "depends_on": ["a"]},
            ],
        }
        res = client.post("/workflows", json=ok)
        assert res.status_code == 201
        body = res.json()
        assert body["name"] == "ok"

        bad = {
            "name": "bad",
            "tasks": [
                {"name": "a", "handler": "h", "depends_on": ["b"]},
                {"name": "b", "handler": "h", "depends_on": ["a"]},
            ],
        }
        res2 = client.post("/workflows", json=bad)
        assert res2.status_code == 400
        assert "cycle" in res2.json()["detail"].lower()
    finally:
        _cleanup(original)


def test_create_run_and_get_detail() -> None:
    client, fake_redis, original = _make_client()
    try:
        wf = {
            "name": "demo",
            "tasks": [
                {"name": "a", "handler": "etl.extract"},
                {"name": "b", "handler": "etl.load", "depends_on": ["a"]},
            ],
        }
        wf_res = client.post("/workflows", json=wf)
        workflow_id = wf_res.json()["id"]

        run_res = client.post("/runs", json={"workflow_id": workflow_id, "params": {}})
        assert run_res.status_code == 201
        run_id = run_res.json()["id"]

        detail = client.get(f"/runs/{run_id}")
        assert detail.status_code == 200
        data = detail.json()
        assert data["workflow_name"] == "demo"
        assert len(data["task_runs"]) == 2
        names = {t["task_name"] for t in data["task_runs"]}
        assert names == {"a", "b"}
    finally:
        _cleanup(original)
