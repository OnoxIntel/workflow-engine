"""Built-in demo handlers.

Importing this package registers all handlers in the registry.
"""

from engine.handlers import etl_demo, llm_eval, notify  # noqa: F401
from engine.handlers.registry import get_handler, register, registered_handlers

__all__ = ["get_handler", "register", "registered_handlers"]
