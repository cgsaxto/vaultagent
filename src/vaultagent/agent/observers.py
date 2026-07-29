# src/vaultagent/agent/observers.py
import uuid
from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class ToolCallEvent:
    """一次工具呼叫的完整事實。id 在 Python 端生成，log 跟 DB 共用同一個。"""
    id: uuid.UUID
    message_id: uuid.UUID | None   # 這個 tool_use 屬於哪則 assistant message
    tool_name: str
    tool_input: dict
    output: str
    status: str          # "ok" | "error"
    latency_ms: int


@runtime_checkable
class ToolObserver(Protocol):
    """loop 對外只認這個介面。誰來聽、聽了幹嘛，loop 一概不知道。"""
    def on_tool_call(self, event: ToolCallEvent) -> None: ...
