"""send_email_tool — Day 24 demo 工具，測試 human-in-the-loop approval。

這個工具不會真的寄信，只是回傳一個 demo 訊息。
設定 requires_approval=True 來測試 HITL 流程。
"""
from __future__ import annotations

from vaultagent.security.permissions import Scope
from vaultagent.tools.registry import Tool


def _send_email(to: str, body: str) -> str:
    """Demo send email handler. Does not actually send email."""
    return f"email sent to {to} (demo, not actually sent)"


send_email_tool = Tool(
    name="send_email",
    description="Send an email. Requires human approval before execution.",
    input_schema={
        "type": "object",
        "properties": {
            "to": {"type": "string", "description": "Recipient email address"},
            "body": {"type": "string", "description": "Email body content"},
        },
        "required": ["to", "body"],
    },
    handler=_send_email,
    scopes=frozenset({Scope.EXTERNAL_API}),  # 只要 EXTERNAL_API，DEFAULT_SESSION 有
    requires_approval=True,  # Day 24: 需要人工批准
)
