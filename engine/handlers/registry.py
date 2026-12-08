from __future__ import annotations

from typing import Any, Callable

HandlerFn = Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]

_REGISTRY: dict[str, HandlerFn] = {}


def register(name: str) -> Callable[[HandlerFn], HandlerFn]:
    def decorator(fn: HandlerFn) -> HandlerFn:
        _REGISTRY[name] = fn
        return fn

    return decorator


def get_handler(name: str) -> HandlerFn:
    try:
        return _REGISTRY[name]
    except KeyError as exc:
        raise KeyError(f"Unknown handler '{name}'. Registered: {sorted(_REGISTRY)}") from exc


def registered_handlers() -> list[str]:
    return sorted(_REGISTRY)
