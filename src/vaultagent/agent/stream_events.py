# src/vaultagent/agent/stream_events.py
import json
from dataclasses import dataclass
from typing import Literal


# agent 狀態機的每個轉換 = 一種事件
StreamEventType = Literal[
    "thinking",            # LLM 開始這一圈
    "text_delta",          # LLM 回覆的文字片段（逐字）
    "tool_use",            # 工具呼叫開始（name + input）
    "tool_result",         # 工具呼叫結束（status + latency）
    "iteration_complete",  # 這一圈 loop 結束
    "done",                # 整個對話完成（帶 conversation_id）
    "error",               # 出錯（agent 爆了也要讓前端知道）
    "leak_detected",       # 規則層串流中凍結並 block；data: {"audit_ref": str}
    "late_leak_detected",  # Gemini 流完判語意洩漏；data: {"audit_ref": str, "verdict": str}
    "late_verifier_error", # Gemini 流完判定時驗證器掛了（fail-closed 攔，非外洩）；
                           # data: {"audit_ref": str, "verdict": str}（Day 69）
    "pending_approval",    # 工具需人工核准；data: {"approval_id": str,
                           # "tool_name": str, "tool_input": dict}；之後不發 done
]


@dataclass(frozen=True)
class StreamEvent:
    type: StreamEventType
    data: dict

    def to_sse(self) -> str:
        """序列化成 SSE wire format：event: <type>\\ndata: <json>\\n\\n"""
        payload = json.dumps(self.data, default=str)   # default=str 處理 UUID
        return f"event: {self.type}\ndata: {payload}\n\n"
