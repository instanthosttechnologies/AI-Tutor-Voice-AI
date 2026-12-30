"""Controlled Tool Dispatcher Bridge for Amazon Nova Sonic (Step 15).

Connects Nova Sonic tool_use_request events directly to the 12 validated backend
retrieval functions in `app.services.tutor.tools`, enforces argument validation,
rejects unknown tools, and never executes unrestricted SQL.
"""
from __future__ import annotations

import logging
from typing import Any, Dict
from sqlalchemy.orm import Session

from app.services.tutor.tools import TOOL_REGISTRY

logger = logging.getLogger("tutor_tool_bridge")


def execute_nova_tool_call(
    db: Session,
    tool_name: str,
    arguments: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    """Safely executes an allow-listed tutor tool and returns structured evidence."""
    args = dict(arguments or {})
    fn = TOOL_REGISTRY.get(tool_name)
    if fn is None:
        logger.warning("Rejected unknown Nova Sonic tool request: %s", tool_name)
        return {"error": f"Tool '{tool_name}' is not permitted.", "is_error": True}

    try:
        result = fn(db, **args)
        if not isinstance(result, dict):
            return {"result": result, "is_error": False}
        return {**result, "is_error": False}
    except TypeError as exc:
        logger.warning("Invalid arguments for tool %s: %s", tool_name, exc)
        return {"error": f"Invalid arguments for tool '{tool_name}': {exc}", "is_error": True}
    except Exception as exc:
        logger.exception("Tool execution failed for %s: %s", tool_name, exc)
        return {"error": f"Tool execution error: {exc}", "is_error": True}
