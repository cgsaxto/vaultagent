"""get_current_time — zero-risk tool, used to verify the loop end-to-end.

This is the simplest possible tool: no input, deterministic output,
no I/O beyond reading the system clock.
"""
from __future__ import annotations

from datetime import datetime, timezone

from vaultagent.security.permissions import Scope
from vaultagent.tools.registry import Tool


def _get_current_time() -> str:
    """Return current UTC time in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat()


get_current_time_tool = Tool(
    name="get_current_time",
    description=(
        "Get the current UTC time in ISO 8601 format. "
        "Use this when the user asks about the current time, date, or "
        "needs a timestamp for something."
    ),
    input_schema={
        "type": "object",
        "properties": {},
        "required": [],
    },
    handler=_get_current_time,
    scopes=frozenset(),  # 純本地計算，無 IO，不需任何特殊資格
)
