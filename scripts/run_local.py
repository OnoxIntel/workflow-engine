import os
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DATABASE_URL", f"sqlite+pysqlite:///{ROOT / 'local.db'}")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("PYTHONPATH", str(ROOT))

from engine.tests.conftest import FakeRedis

fake_redis = FakeRedis()

# Patch redis client used by app
import engine.app.redis_client as redis_client
import engine.app.api.runs as runs_api

redis_client.get_redis = lambda: fake_redis  # type: ignore[assignment]
runs_api.get_redis = lambda: fake_redis  # type: ignore[assignment]

from engine.app.config import get_settings
from engine.app.worker import run_worker_once


def worker_loop() -> None:
    settings = get_settings()
    while True:
        try:
            run_worker_once(fake_redis, settings.queue_name, "local-worker-1", settings.lease_seconds, timeout=2)
        except Exception:
            time.sleep(1)


if __name__ == "__main__":
    t = threading.Thread(target=worker_loop, daemon=True)
    t.start()
    import uvicorn
    uvicorn.run("engine.app.main:app", host="127.0.0.1", port=8000, reload=False)
