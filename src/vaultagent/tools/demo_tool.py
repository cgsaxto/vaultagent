"""mark_sensitive_demo — Day 23 測試工具，需要 SENSITIVE scope。

用於測試 permission enforcement：DEFAULT_SESSION 沒有 SENSITIVE，
呼叫此工具應被 agent loop 阻擋，並寫入 audit_log。
"""
from __future__ import annotations

from vaultagent.security.permissions import Scope
from vaultagent.tools.registry import Tool


def _mark_sensitive_demo() -> str:
    """Demo sensitive operation. If you see this output, SENSITIVE scope was granted."""
    return "sensitive operation executed (demo)"


mark_sensitive_demo_tool = Tool(
    name="mark_sensitive_demo",
    description=(
        "A demo tool that requires SENSITIVE scope. "
        "Used to test permission enforcement in Day 23."
    ),
    input_schema={
        "type": "object",
        "properties": {},
        "required": [],
    },
    handler=_mark_sensitive_demo,
    scopes=frozenset({Scope.SENSITIVE}),  # DEFAULT_SESSION 沒有，會被擋
)
