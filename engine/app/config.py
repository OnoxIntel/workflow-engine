from __future__ import annotations

import os
from dataclasses import dataclass


def _getenv(name: str, default: str) -> str:
    value = os.getenv(name)
    return value if value is not None and value != "" else default


@dataclass(frozen=True)
class Settings:
    database_url: str = _getenv(
        "DATABASE_URL",
        "postgresql+psycopg2://workflow:workflow@localhost:5432/workflow",
    )
    redis_url: str = _getenv("REDIS_URL", "redis://localhost:6379/0")
    app_host: str = _getenv("APP_HOST", "0.0.0.0")
    app_port: int = int(_getenv("APP_PORT", "8000"))
    log_level: str = _getenv("LOG_LEVEL", "INFO")
    worker_poll_interval_seconds: float = float(_getenv("WORKER_POLL_INTERVAL_SECONDS", "1.0"))
    queue_name: str = _getenv("QUEUE_NAME", "workflow:ready")
    lease_seconds: int = int(_getenv("LEASE_SECONDS", "300"))


def get_settings() -> Settings:
    return Settings()
