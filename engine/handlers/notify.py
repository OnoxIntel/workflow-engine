from __future__ import annotations

from typing import Any

from engine.handlers.registry import register


@register("notify.log")
def notify_log(params: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    """Mock notification handler (logs/returns the message)."""
    message = str(params.get("message", "Workflow completed"))
    channel = str(params.get("channel", "console"))
    return {"delivered": True, "channel": channel, "message": message}
