from __future__ import annotations

import os
import socket
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from typing import Any

from redis import Redis

import engine.handlers  # noqa: F401  # register built-in handlers
from engine.app.config import get_settings
from engine.app.db import SessionLocal
from engine.app.logging_utils import configure_logging, get_logger
from engine.app.redis_client import get_redis, move_due_delayed
from engine.handlers.registry import get_handler
from engine.app.core.orchestrator import (
    claim_task,
    complete_task_failure,
    complete_task_success,
    reap_stale_tasks,
)


log = get_logger("workflow.worker")


def _worker_id() -> str:
    return os.getenv("WORKER_ID") or f"{socket.gethostname()}:{os.getpid()}"


def _execute_handler(handler_name: str, params: dict[str, Any], context: dict[str, Any], timeout_seconds: int) -> dict[str, Any]:
    handler = get_handler(handler_name)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(handler, params, context)
        try:
            result = future.result(timeout=timeout_seconds)
        except FuturesTimeoutError as exc:
            raise TimeoutError(f"Task timed out after {timeout_seconds}s") from exc
    if result is None:
        return {}
    if not isinstance(result, dict):
        return {"result": result}
    return result


def process_message(redis: Redis[str], queue_name: str, worker_id: str, lease_seconds: int, message: dict[str, Any]) -> bool:
    task_run_id = str(message.get("task_run_id", ""))
    run_id = str(message.get("run_id", ""))
    if not task_run_id or not run_id:
        log.warning("invalid queue message", extra={"event": "invalid_message"})
        return False

    db = SessionLocal()
    try:
        task = claim_task(db, task_run_id=task_run_id, worker_id=worker_id, lease_seconds=lease_seconds)
        if task is None:
            # Already claimed/completed/canceled; idempotent skip.
            log.info(
                "task claim skipped",
                extra={"event": "task_claim_skipped", "run_id": run_id, "task_id": task_run_id, "worker_id": worker_id},
            )
            return False

        log.info(
            "task started",
            extra={
                "event": "task_started",
                "run_id": task.run_id,
                "task_id": task.id,
                "task_name": task.task_name,
                "worker_id": worker_id,
            },
        )
        start = time.monotonic()
        context = {
            "run_id": task.run_id,
            "task_run_id": task.id,
            "task_name": task.task_name,
            "attempt_number": task.attempt_count,
            "worker_id": worker_id,
        }
        try:
            output = _execute_handler(task.handler, task.params, context, task.timeout_seconds)
            duration_ms = int((time.monotonic() - start) * 1000)
            complete_task_success(db, redis, queue_name, task.id, worker_id, output, duration_ms)
            log.info(
                "task succeeded",
                extra={
                    "event": "task_succeeded",
                    "run_id": task.run_id,
                    "task_id": task.id,
                    "task_name": task.task_name,
                    "worker_id": worker_id,
                },
            )
            return True
        except Exception as exc:  # noqa: BLE001 - worker must report task failure
            duration_ms = int((time.monotonic() - start) * 1000)
            complete_task_failure(db, redis, queue_name, task.id, worker_id, str(exc), duration_ms)
            log.error(
                "task failed",
                extra={
                    "event": "task_failed",
                    "run_id": task.run_id,
                    "task_id": task.id,
                    "task_name": task.task_name,
                    "worker_id": worker_id,
                },
            )
            return False
    finally:
        db.close()


def run_worker_once(redis: Redis[str], queue_name: str, worker_id: str, lease_seconds: int, timeout: int = 5) -> bool:
    # Opportunistic maintenance
    try:
        move_due_delayed(redis, queue_name)
    except Exception:
        log.exception("failed moving delayed tasks")
    try:
        db = SessionLocal()
        try:
            reap_stale_tasks(db, redis, queue_name)
        finally:
            db.close()
    except Exception:
        log.exception("failed reaping stale tasks")

    item = redis.blpop([queue_name], timeout=timeout)
    if item is None:
        return False
    _, raw = item
    import json

    try:
        message = json.loads(raw)
    except Exception:
        log.warning("invalid json message", extra={"event": "invalid_json"})
        return False
    if not isinstance(message, dict):
        return False
    process_message(redis, queue_name, worker_id, lease_seconds, message)
    return True


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    worker_id = _worker_id()
    redis = get_redis()
    log.info("worker starting", extra={"event": "worker_start", "worker_id": worker_id})
    while True:
        try:
            run_worker_once(redis, settings.queue_name, worker_id, settings.lease_seconds, timeout=5)
        except KeyboardInterrupt:
            log.info("worker stopping", extra={"event": "worker_stop", "worker_id": worker_id})
            break
        except Exception:
            log.exception("worker loop error")
            time.sleep(settings.worker_poll_interval_seconds)


if __name__ == "__main__":
    main()
