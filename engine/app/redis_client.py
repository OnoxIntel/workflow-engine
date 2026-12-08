from __future__ import annotations

import json
from typing import Any

from redis import Redis

from engine.app.config import get_settings


def get_redis() -> Redis[str]:
    settings = get_settings()
    return Redis.from_url(settings.redis_url, decode_responses=True)


def enqueue_task(redis: Redis[str], queue_name: str, payload: dict[str, Any]) -> None:
    redis.rpush(queue_name, json.dumps(payload, separators=(",", ":")))


def enqueue_task_delayed(redis: Redis[str], queue_name: str, payload: dict[str, Any], run_at_epoch: float) -> None:
    redis.zadd(f"{queue_name}:delayed", {json.dumps(payload, separators=(",", ":")): run_at_epoch})


def pop_task(redis: Redis[str], queue_name: str, timeout_seconds: int = 5) -> dict[str, Any] | None:
    # Move due delayed tasks opportunistically
    move_due_delayed(redis, queue_name)
    item = redis.blpop([queue_name], timeout=timeout_seconds)
    if item is None:
        return None
    _, raw = item
    data = json.loads(raw)
    if not isinstance(data, dict):
        return None
    return data


def move_due_delayed(redis: Redis[str], queue_name: str, now_epoch: float | None = None) -> int:
    import time

    ts = now_epoch if now_epoch is not None else time.time()
    delayed_key = f"{queue_name}:delayed"
    due = redis.zrangebyscore(delayed_key, min="-inf", max=ts)
    if not due:
        return 0
    pipe = redis.pipeline()
    for raw in due:
        pipe.rpush(queue_name, raw)
        pipe.zrem(delayed_key, raw)
    pipe.execute()
    return len(due)
