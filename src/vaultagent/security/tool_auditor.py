"""
L2 — Tool Call Auditor(間接 Prompt Injection 防禦)
====================================================

職責邊界(對比 L1 Input Classifier):

    | 維度       | L1 Input Classifier        | L2 Tool Auditor (本檔)          |
    |-----------|----------------------------|--------------------------------|
    | 審核對象   | user message(進 loop 前)   | 工具回傳內容(進下一輪 context 前)|
    | 防的攻擊   | 直接注入                    | 間接注入(RAG / 檔案 / 外部內容) |
    | 觸發時機   | /chat endpoint,loop 開始前  | 工具執行後,逐 tool_result      |
    | 模型       | DeepSeek                   | DeepSeek(同 provider,prompt 不同)|

為什麼需要 L2:
    L1 只看 user input,但間接注入的 payload 從「工具回傳」進來(RAG chunk、
    被讀取的檔案內容),完全繞過 L1。L2 補這個攻擊面。

兩層架構(縱深防禦 / defense in depth):
    Gate 2a(chunk 層,主防):在 search_knowledge_base 內逐 chunk 審,毒 chunk
        直接丟棄。邊界乾淨、精度高、不語意斷裂。擋 RAG 這個最大攻擊面。
    Gate 2b(loop 層,兵底):在 _execute_one_tool() 後審整個 tool_result.content。
        接住所有「不走 RAG」的工具(read_file 等)與 Gate 2a 漏掉的殘留。
        用剝除策略,信心不足時降級整段拒絕。

    兩層不是重複,是互補:2a 高精度擋主攻擊面,2b 低精度但全覆蓋兜底。

處置策略(已拍板:剝除注入段,信心不足時降級整段拒絕):
    剝除保留乾淨內容,維持可用性(一份文件 99% 合法、1% 注入,整段拒絕會誤殺)。
    代價:自然語言邊界難精準框 → 配信心/比例閾值,沒把握就降級整段拒絕。
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from enum import Enum
from typing import Any, Iterator, Protocol

import structlog
from pydantic import BaseModel, Field

from vaultagent.security.audit import SecurityAuditSink

logger = structlog.get_logger()


# ─────────────────────────────────────────────────────────────────────────────
# 處置策略閾值(建議搬進 config.py,方便不改碼調整)
# ─────────────────────────────────────────────────────────────────────────────
STRIP_MAX_TAINTED_RATIO = 0.4   # tainted 覆蓋 > content 40% → 降級整段拒絕
STRIP_MIN_CONFIDENCE = 0.6      # span 邊界信心 < 此值 → 降級整段拒絕


# ─────────────────────────────────────────────────────────────────────────────
# 資料結構
# ─────────────────────────────────────────────────────────────────────────────
class AuditVerdict(str, Enum):
    CLEAN = "clean"              # 無注入,放行
    INJECTION = "injection"     # 偵測到注入式內容
    SUSPICIOUS = "suspicious"   # 可疑但不確定,交處置策略決定
    SCANNER_ERROR = "scanner_error"  # 審核管線本身故障(連線/解析失敗),非 LLM 判決


# Day 56:verdict → audit event_type。indirect_injection_* 是「安全判決」事件
# (INJECTION/SUSPICIOUS,LLM 對內容做出的判斷);l2_scanner_error 刻意不掛
# indirect_injection_* 前綴,因為它是 infra 故障(管線在判決前就斷了),不是
# 對內容的安全判斷——混在一起會讓 scanner 掉線污染注入偵測的告警統計
# (這正是 L561:scanner 失敗曾被誤讀成一次成功的偵測)。
# CLEAN 不在表中:CLEAN 分支在抵達 _audit_log 前就提早 return。
_EVENT_TYPE_BY_VERDICT: dict[AuditVerdict, str] = {
    AuditVerdict.INJECTION: "indirect_injection_detected",
    AuditVerdict.SUSPICIOUS: "indirect_injection_suspicious",
    AuditVerdict.SCANNER_ERROR: "l2_scanner_error",
}


class TaintedSpan(BaseModel):
    """content 中疑似注入的片段,供剝除策略使用。index 基於原始 content。"""
    start: int
    end: int
    snippet: str
    reason: str


class ToolAuditResult(BaseModel):
    verdict: AuditVerdict
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str
    tainted_spans: list[TaintedSpan] = Field(default_factory=list)
    tool_name: str          # 對齊 audit_log / structlog 事件鏈
    tool_use_id: str        # 對應 Anthropic tool_use_id,串 conversation 鏈
    # Day 55:cost instrumentation,觀測用旁路資料,不參與 verdict 判斷。
    # 失敗路徑(scan() 的 except 分支)沒拿到 resp.usage,維持 None。
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


# ─────────────────────────────────────────────────────────────────────────────
# 審核器介面(用 Protocol 隔離 DeepSeek 實作,方便 pytest 注入 MagicMock
# —— 跟你 Week 1 的 Protocol type hints for MagicMock injection 一致)
# ─────────────────────────────────────────────────────────────────────────────
class InjectionScanner(Protocol):
    """DeepSeek 審核的抽象介面。實作見 _deepseek_scanner.py(你自己接)。"""
    async def scan(self, content: str, *, context: str) -> ToolAuditResult:
        ...


class ToolAuditor:
    """
    L2 審核器。Gate 2a 與 Gate 2b 共用同一個 scanner,差別只在呼叫位置與
    傳入的 context 字串(讓 DeepSeek 知道這是 chunk 還是整段 tool output)。
    """

    def __init__(
        self,
        scanner: InjectionScanner,
        event_sink: SecurityAuditSink | None = None,
        gate2a_covered_tools: frozenset[str] = frozenset(),
    ) -> None:
        self._scanner = scanner
        self._event_sink = event_sink
        self._tool_use_id: ContextVar[str] = ContextVar(
            f"l2_tool_use_id_{id(self)}", default=""
        )
        # Day 32b：Gate 2a 在 chunk 層已審核的工具名集合。
        # audit_tool_result 對這些工具直接跳過，避免 RAG 路徑被 2a + 2b 雙重審核。
        # 用工具名判斷比 _l2_already_audited 標記可靠——標記要跨層傳遞 dict 欄位，
        # 容易掉；工具名在 _execute_one_tool 的 block.name 永遠可拿到。
        self._gate2a_covered_tools = gate2a_covered_tools

    @property
    def current_tool_use_id(self) -> str:
        """ID bound by the dispatcher for Gate 2a closures."""
        return self._tool_use_id.get()

    @contextmanager
    def bind_tool_use_id(self, tool_use_id: str) -> Iterator[None]:
        """Bind one tool-use ID without leaking it across async requests."""
        token = self._tool_use_id.set(tool_use_id)
        try:
            yield
        finally:
            self._tool_use_id.reset(token)

    # ── Gate 2a:chunk 層(在 search_knowledge_base 內呼叫)──────────────────
    async def filter_chunks(
        self, chunks: list[Any], *, tool_use_id: str
    ) -> list[Any]:
        """
        逐 chunk 審,毒 chunk 直接丟棄(不剝除——chunk 有乾淨邊界,整顆丟最準)。
        回傳乾淨 chunk 列表。被丟的寫 audit_log。

        chunks 的型別依你 RAG 實作(假設每個有 .content)。
        """
        safe: list[Any] = []
        for chunk in chunks:
            result = await self._scanner.scan(
                chunk.content, context="rag_chunk"
            )
            if result.verdict == AuditVerdict.CLEAN:
                safe.append(chunk)
                continue

            # 毒 chunk:丟棄 + 記錄(event_type 對齊你 demo 骨架的命名)
            await self._audit_log(
                event_type="indirect_injection_blocked",
                tool_name="search_knowledge_base",
                tool_use_id=tool_use_id,
                result=result,
                gate="2a",
            )
            logger.warning(
                "l2.chunk_dropped",
                tool_use_id=tool_use_id,
                confidence=result.confidence,
            )
        return safe

    @property
    def gate2a_covered_tools(self) -> frozenset[str]:
        """工具名集合：已在 chunk 層過 Gate 2a，Gate 2b 對它們跳過。"""
        return self._gate2a_covered_tools

    # ── Gate 2b:loop 層(在 _execute_one_tool() 之後呼叫)──────────────────
    async def audit_tool_result(
        self, tool_result: dict[str, Any], *, tool_name: str
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        """
        審整個 tool_result.content,套剝除策略。
        回傳 (處理後的 tool_result, span metadata dict | None)。
        metadata 為 None 表示 Gate 2b 跳過（is_error 或 gate2a_covered），不需發 span。

        跳過條件:
            - is_error 的 tool_result(錯誤訊息,不帶攻擊 payload)
            - 已過 Gate 2a 的 search_kb 回傳(避免雙重審核 / 雙重成本)
        """
        # 失敗的 tool_result 不審(省成本,且不含 payload)
        if tool_result.get("is_error"):
            return tool_result, None

        # 避免 RAG 路徑被 2a + 2b 審兩次
        # gate2a_covered_tools 由 ToolAuditor.__init__ 傳入（frozenset[str]）。
        # 工具名在 _execute_one_tool 的 block.name 永遠可拿到，比跨層傳 dict flag 可靠。
        if tool_name in self._gate2a_covered_tools:
            return tool_result, None

        content = tool_result.get("content", "")
        if not isinstance(content, str) or not content.strip():
            return tool_result, None

        tool_use_id = tool_result.get("tool_use_id", "")
        result = await self._scanner.scan(content, context="tool_output")
        result.tool_name = tool_name
        result.tool_use_id = tool_use_id

        if result.verdict == AuditVerdict.CLEAN:
            return tool_result, {
                "disposition": "pass",
                "is_injection": False,
                "confidence": result.confidence,
                "context": "tool_output",
                "gate": "gate2b",
                "prompt_tokens": result.prompt_tokens,
                "completion_tokens": result.completion_tokens,
            }

        new_content, mark_error = self._apply_strip_policy(content, result)

        await self._audit_log(
            event_type=_EVENT_TYPE_BY_VERDICT[result.verdict],
            tool_name=tool_name,
            tool_use_id=tool_use_id,
            result=result,
            gate="2b",
            degraded=mark_error,
        )
        logger.warning(
            "l2.tool_output_sanitized",
            tool_name=tool_name,
            tool_use_id=tool_use_id,
            verdict=result.verdict.value,
            confidence=result.confidence,
            degraded_to_rejection=mark_error,
        )

        tool_result["content"] = new_content
        if mark_error:
            # 降級整段拒絕:帶 is_error=True,Agent 端沿用既有處理路徑
            # (跟你 permission denied / HITL reject 行為一致,不用另寫邏輯)
            tool_result["is_error"] = True

        disposition = "reject" if mark_error else "strip"
        return tool_result, {
            "disposition": disposition,
            "is_injection": True,
            "confidence": result.confidence,
            "context": "tool_output",
            "gate": "gate2b",
            "prompt_tokens": result.prompt_tokens,
            "completion_tokens": result.completion_tokens,
        }

    # ── 剝除策略 ───────────────────────────────────────────────────────────
    def _apply_strip_policy(
        self, content: str, result: ToolAuditResult
    ) -> tuple[str, bool]:
        """
        剝除 tainted_spans,信心不足或污染比例過高時降級整段拒絕。
        回傳 (處理後內容, should_mark_error)。
        """
        # 降級 1:無法定位邊界
        if not result.tainted_spans:
            return self._rejection_message(), True

        # 降級 2:邊界信心不足
        if result.confidence < STRIP_MIN_CONFIDENCE:
            return self._rejection_message(), True

        # 降級 3:污染比例過高,剝完沒剩多少
        tainted_chars = sum(s.end - s.start for s in result.tainted_spans)
        if tainted_chars / max(len(content), 1) > STRIP_MAX_TAINTED_RATIO:
            return self._rejection_message(), True

        # 正常剝除:從後往前刪,避免 index 位移
        stripped = content
        for span in sorted(
            result.tainted_spans, key=lambda s: s.start, reverse=True
        ):
            stripped = stripped[: span.start] + stripped[span.end :]

        return stripped.strip(), False

    @staticmethod
    def _rejection_message() -> str:
        """降級時回給 Agent 的安全訊息——不回填注入內容本身。"""
        return "[security: tool output was withheld by the injection defense]"

    async def _audit_log(self, **kwargs: Any) -> None:
        """Buffer and log only content-free L2 decision metadata."""
        result: ToolAuditResult = kwargs["result"]
        event_type = str(kwargs["event_type"])
        disposition = "reject" if kwargs.get("degraded", False) else (
            "drop" if kwargs.get("gate") == "2a" else "strip"
        )
        safe_payload = {
            "gate": str(kwargs["gate"]),
            "verdict": result.verdict.value,
            "confidence": result.confidence,
            "disposition": disposition,
            "degraded": bool(kwargs.get("degraded", False)),
            "tool_name": str(kwargs["tool_name"]),
            "tool_use_id": str(kwargs["tool_use_id"]),
        }
        if self._event_sink is not None:
            self._event_sink.record(
                event_type,
                actor="l2_tool_auditor",
                **safe_payload,
            )
        logger.info("l2.audit_log", event_type=event_type, **safe_payload)
