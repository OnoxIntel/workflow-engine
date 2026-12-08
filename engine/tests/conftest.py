from __future__ import annotations

import os
import sys
from pathlib import Path
from collections.abc import Generator

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

# Ensure repo root is importable when running pytest from different working dirs.
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Use SQLite for tests before importing app modules that read settings.
os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///./test_workflow.db")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")

from engine.app.models.db import Base  # noqa: E402


@pytest.fixture()
def db_session(tmp_path) -> Generator[Session, None, None]:
    db_path = tmp_path / "test.db"
    engine = create_engine(f"sqlite+pysqlite:///{db_path}", future=True)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


class FakeRedis:
    """Minimal Redis fake for unit/integration tests (no real Redis needed)."""

    def __init__(self) -> None:
        self.lists: dict[str, list[str]] = {}
        self.zsets: dict[str, dict[str, float]] = {}
        self.sets: dict[str, set[str]] = {}

    def rpush(self, key: str, value: str) -> None:
        self.lists.setdefault(key, []).append(value)

    def blpop(self, key: str, timeout: int = 0):
        items = self.lists.get(key, [])
        if not items:
            return None
        value = items.pop(0)
        return (key, value)

    def zadd(self, key: str, mapping: dict[str, float]) -> None:
        z = self.zsets.setdefault(key, {})
        z.update(mapping)

    def zrangebyscore(self, key: str, min: str, max: float):  # noqa: A002
        z = self.zsets.get(key, {})
        items = [(member, score) for member, score in z.items() if score <= float(max)]
        items.sort(key=lambda x: x[1])
        return [m for m, _ in items]

    def zrem(self, key: str, member: str) -> None:
        z = self.zsets.get(key, {})
        z.pop(member, None)

    def pipeline(self):
        return FakePipeline(self)

    def sadd(self, key: str, value: str) -> int:
        s = self.sets.setdefault(key, set())
        before = len(s)
        s.add(value)
        return 1 if len(s) > before else 0

    def sismember(self, key: str, value: str) -> bool:
        return value in self.sets.get(key, set())

    def srem(self, key: str, value: str) -> None:
        self.sets.get(key, set()).discard(value)

    def delete(self, key: str) -> None:
        self.lists.pop(key, None)
        self.zsets.pop(key, None)
        self.sets.pop(key, None)

    def close(self) -> None:
        return None


class FakePipeline:
    def __init__(self, redis: FakeRedis) -> None:
        self.redis = redis
        self.ops: list[tuple] = []

    def rpush(self, key: str, value: str):
        self.ops.append(("rpush", key, value))
        return self

    def zrem(self, key: str, member: str):
        self.ops.append(("zrem", key, member))
        return self

    def execute(self):
        for op in self.ops:
            if op[0] == "rpush":
                self.redis.rpush(op[1], op[2])
            elif op[0] == "zrem":
                self.redis.zrem(op[1], op[2])
        self.ops.clear()


@pytest.fixture()
def fake_redis() -> FakeRedis:
    return FakeRedis()
