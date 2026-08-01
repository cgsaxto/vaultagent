# src/vaultagent/agent/observers_impl.py
import asyncio
import structlog

from vaultagent.agent.observers import ToolCallEvent
from vaultagent.agent.stream_events import StreamEvent
from vaultagent.security.audit import SecurityAuditBuffer

logger = structlog.get_logger()


class LoggingObserver:
    """收到工具事件 → 打一筆結構化 log。"""

    def on_tool_call(self, event: ToolCallEvent) -> None:
        logger.info(
            "tool.executed",
            tool_call_id=str(event.id),     # ← 跟 DB row 同一個 id
            tool_name=event.tool_name,
            status=event.status,
            latency_ms=event.latency_ms,
            # input/output 不進 log（可能含敏感資料 + 太長）；要查去 DB 撈
        )


class PersistenceObserver:
    """收到工具事件 → 緩存,稍後由 endpoint 在同一個 transaction flush 進 tool_calls 表。"""

    def __init__(self, security_audit: SecurityAuditBuffer | None = None) -> None:
        self._pending: list[ToolCallEvent] = []
        # SecurityAuditBuffer defines ``__len__``; an empty injected buffer is
        # therefore falsey.  Check None explicitly so Agent and persistence
        # always share the exact same request-local sink.
        self.security_audit = (
            security_audit
            if security_audit is not None
            else SecurityAuditBuffer()
        )

    def on_tool_call(self, event: ToolCallEvent) -> None:
        self._pending.append(event)

    def drain(self) -> list[ToolCallEvent]:
        """endpoint 呼叫,取出待寫事件並清空。"""
        events, self._pending = self._pending, []
        return events


class SSEObserver:
    """同步的 on_tool_call callback → 推進 async queue,讓 stream() 取出 yield。

    這是 sync observer 餵 async generator 的橋接:observer 不能 yield,
    但它能 put_nowait 進一個 queue,generator 那端再 await get。
    """

    def __init__(self, queue: asyncio.Queue) -> None:
        self._queue = queue

    def on_tool_call(self, event: ToolCallEvent) -> None:
        # 工具一跑完,推一筆 tool_result 事件進 queue(non-blocking)
        self._queue.put_nowait(StreamEvent(
            type="tool_result",
            data={
                "tool_call_id": str(event.id),
                "tool_name": event.tool_name,
                "status": event.status,
                "latency_ms": event.latency_ms,
            },
        ))
