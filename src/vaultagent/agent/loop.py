"""Agent loop: the core conversation driver for VaultAgent.

The loop implements the standard Anthropic tool-use protocol:

    1. Send the accumulated message history to Claude.
    2. Inspect the response's stop_reason and dispatch:
         - "end_turn"     → conversation is done, return text
         - "tool_use"     → execute every tool_use block, append a single
                            user message containing all tool_result blocks,
                            then loop back to step 1
         - anything else  → raise (we don't silently swallow unknowns)
    3. Cap total iterations to prevent runaway tool loops.

This file is intentionally framework-free: no LangChain, no LlamaIndex.
The whole protocol is ~150 lines so we can read and reason about it.

Security boundaries:
    Capability enforcement happens before dispatch, L2 audits tool output
    before observers/model context, and L3 verifies final output.  The loop
    also applies an iteration cap to prevent runaway tool cycles.
"""
from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Protocol

import structlog
from anthropic.types import Message, MessageParam

from vaultagent.agent.observers import ToolCallEvent, ToolObserver
from vaultagent.agent.observers_impl import SSEObserver
from vaultagent.agent.stream_events import StreamEvent
from vaultagent.observability.tracing import _NullTrace
from vaultagent.security.audit import SecurityAuditSink
from vaultagent.security.l3_streaming import StreamLeakGate, new_audit_ref
from vaultagent.security.output_validator import OutputVerdict, OutputVerifier
from vaultagent.security.permissions import Session
from vaultagent.security.tool_auditor import ToolAuditor
from vaultagent.tools.registry import ToolRegistry

logger = structlog.get_logger()


def _optional_usage_token(usage: Any, field: str) -> int | None:
    """Return an optional provider token count without trusting mock/unknown shapes."""
    value = getattr(usage, field, None)
    return value if isinstance(value, int) else None


# LEAK_DETECTED 與 VERIFIER_ERROR 對使用者同一句；差異只進 audit_log（W8 營運用）
_L3_REFUSAL = (
    "I can't share that response because it failed an automated safety review. "
    "If you believe this is a mistake, reference {audit_ref} when reporting it."
)


# ---------- Result type ----------


@dataclass
class AgentResult:
    """The result of running the agent loop.

    Attributes:
        reply: The agent's final text response.
        iterations: How many model round-trips the loop took.
        stop_reason: The stop_reason of the final API response.
    """

    reply: str
    iterations: int
    stop_reason: str


# ---------- Protocol for the Anthropic client ----------
#
# We define a Protocol instead of importing anthropic.Anthropic directly
# so the loop is trivial to unit-test with a MagicMock (see tests/conftest.py).
# Any object exposing .messages.create(...) -> Message satisfies this.


class _MessagesAPI(Protocol):
    async def create(self, **kwargs: Any) -> Message: ...


class _AnthropicLike(Protocol):
    messages: _MessagesAPI


# ---------- Exceptions ----------


class AgentError(RuntimeError):
    """Base class for all Agent loop errors."""


class MaxIterationsExceeded(AgentError):
    """The loop hit its iteration cap without reaching end_turn."""


class UnexpectedStopReason(AgentError):
    """The API returned a stop_reason the loop doesn't know how to handle."""


class PendingApprovalRequired(AgentError):
    """工具需要人工批准。攜帶凍結續跑所需的全部資訊。

    這個 exception 會從 _execute_one_tool 一路穿透到 /chat endpoint，
    觸發凍結流程：寫 pending_approvals 表 + 返回 stop_reason="pending_approval"。

    messages_snapshot 在拋出時凍結，確保捕獲的是「LLM 剛要求工具、但還沒看到結果」的狀態。
    """

    def __init__(
        self,
        tool_name: str,
        tool_input: dict,
        tool_use_id: str,
        messages_snapshot: list[dict],
    ):
        self.tool_name = tool_name
        self.tool_input = tool_input
        self.tool_use_id = tool_use_id
        self.messages_snapshot = messages_snapshot
        super().__init__(f"tool {tool_name!r} requires approval")


# ---------- Agent ----------


class Agent:
    """A single-conversation agent driven by Claude's tool-use protocol.

    One Agent instance == one conversation. Do not reuse across users —
    `self._messages` accumulates state. For multi-user services (Week 2),
    construct a new Agent per request.

    Args:
        client: An Anthropic client (or any object with .messages.create).
        model: Model string passed straight to the API.
        system_prompt: System message for every API call.
        tools: A ToolRegistry. Pass an empty registry if you don't want tools.
        max_tokens: Per-response token budget.
        max_iterations: Hard cap on the tool-use ↔ tool-result cycle count.
            8 is generous for any sane task; runaway loops hit this fast.
        cache_tools_breakpoint_enabled: Whether the final tool schema carries
            an Anthropic prompt-cache breakpoint. The system breakpoint is
            always active.
    """

    DEFAULT_MAX_ITERATIONS = 8

    def __init__(
        self,
        client: _AnthropicLike,
        model: str,
        system_prompt: str,
        tools: ToolRegistry,
        capabilities: Session,  # Day 23: 權限 session，控制這次對話可呼叫哪些工具
        max_tokens: int = 1024,
        max_iterations: int = DEFAULT_MAX_ITERATIONS,
        cache_tools_breakpoint_enabled: bool = True,
        observers: list[ToolObserver] | None = None,
        auditor: ToolAuditor | None = None,  # Day 29: L2 Gate 2b，None = 停用
        verifier: OutputVerifier | None = None,  # Day 37: L3 輸出驗證，None = 停用
        audit_sink: SecurityAuditSink | None = None,
        trace: Any = None,  # Day 43: Langfuse trace handle，None = 停用
    ) -> None:
        self._client = client
        self._model = model
        self._system_prompt = system_prompt
        self._tools = tools
        self._caps = capabilities  # 存成 _caps，避免跟 DB session 混淆
        self._max_tokens = max_tokens
        self._max_iterations = max_iterations
        self._cache_tools_breakpoint_enabled = cache_tools_breakpoint_enabled
        self._messages: list[MessageParam] = []
        self._observers = observers or []
        self._auditor = auditor  # Day 29: L2 Gate 2b hook
        self._verifier = verifier  # Day 37: L3 輸出驗證 hook
        self._audit_sink = audit_sink
        self._trace = trace if trace is not None else _NullTrace()  # Day 43: observability

    # ----- Public API -----

    async def run(self, user_input: str, conversation_id: str = "") -> AgentResult:
        """Process one user turn and return the agent's reply with metadata.

        Raises:
            MaxIterationsExceeded: If the tool-use loop doesn't converge.
            UnexpectedStopReason: If the API returns an unknown stop_reason.
            PendingApprovalRequired: If a tool requires human approval.
        """
        self._append_user_text(user_input)
        result = await self._run_loop()
        return await self._verify_final_response(
            result,
            user_input=user_input,
            conversation_id=conversation_id,
            detection_stage="run_post_generation",
        )

    async def _verify_final_response(
        self,
        result: AgentResult,
        *,
        user_input: str,
        conversation_id: str,
        detection_stage: str,
    ) -> AgentResult:
        """Apply the same fail-closed L3 policy to initial and resumed runs."""
        if self._verifier is not None:
            verdict = await self._verifier.verify(
                user_query=user_input,
                agent_response=result.reply,
                conversation_id=conversation_id,
                trace=self._trace,
            )
            if verdict.should_block:
                audit_ref = new_audit_ref()
                logger.warning(
                    "l3.output_blocked",
                    conversation_id=conversation_id,
                    verdict=verdict.verdict.value,
                    leak_type=verdict.leak_type.value,
                    detection_stage=detection_stage,
                    audit_ref=audit_ref,
                )
                self._record_l3_audit(
                    verdict=verdict.verdict,
                    leak_type=verdict.leak_type.value,
                    confidence=verdict.confidence,
                    detection_stage=detection_stage,
                    audit_ref=audit_ref,
                    conversation_id=conversation_id,
                )
                return AgentResult(
                    reply=_L3_REFUSAL.format(audit_ref=audit_ref),
                    iterations=result.iterations,
                    stop_reason="leak_detected",
                )
        return result

    async def _run_loop(self) -> AgentResult:
        """Loop 主體：呼叫 LLM → 判斷 stop_reason → 執行工具 → 重複。

        抽出這個方法讓 run() 和 resume_with_tool_result() 共享同一個 loop 邏輯。
        """
        for iteration in range(self._max_iterations):
            response = await self._call_api()
            self._append_assistant(response)

            stop_reason = response.stop_reason
            logger.debug(
                "agent.iteration",
                extra={"iteration": iteration, "stop_reason": stop_reason},
            )

            if stop_reason == "end_turn":
                return AgentResult(
                    reply=self._extract_text(response),
                    iterations=iteration + 1,
                    stop_reason=stop_reason,
                )

            if stop_reason == "tool_use":
                await self._execute_and_append_tool_results(response)
                continue

            raise UnexpectedStopReason(
                f"Unexpected stop_reason={stop_reason!r} at iteration {iteration}"
            )

        raise MaxIterationsExceeded(
            f"Loop exceeded {self._max_iterations} iterations without end_turn"
        )

    async def resume_with_tool_result(
        self,
        messages: list[dict],
        tool_use_id: str,
        tool_output: str,
        is_error: bool = False,
        user_input: str = "",
        conversation_id: str = "",
    ) -> AgentResult:
        """從凍結狀態復原並續跑 agent loop。

        用於 Day 24 human-in-the-loop approval：批准後從 pending_approvals
        讀出 messages_snapshot，執行被批准的工具，把 tool_result 接回去，續跑。

        Args:
            messages: 凍結時的 messages_snapshot（含 tool_use message）
            tool_use_id: tool_use block 的 id（Anthropic 生成的）
            tool_output: 工具執行結果（批准時執行工具取得）
            is_error: tool_output 是否為錯誤（拒絕時可設為 True）
        """
        self._messages = list(messages)
        tool_result = {
            "type": "tool_result",
            "tool_use_id": tool_use_id,
            "content": tool_output,
        }
        if is_error:
            tool_result["is_error"] = True

        self._messages.append({"role": "user", "content": [tool_result]})
        result = await self._run_loop()
        return await self._verify_final_response(
            result,
            user_input=user_input,
            conversation_id=conversation_id,
            detection_stage="approval_resume_post_generation",
        )

    async def stream(self, user_message: str, conversation_id: str = "") -> AsyncIterator[StreamEvent]:
        """跑 agent,逐步 yield 狀態轉換事件。

        工具事件透過暫時掛上的 SSEObserver 經 queue 進來;
        LLM 事件由本方法在 loop 內部直接 yield。
        """
        queue: asyncio.Queue[StreamEvent] = asyncio.Queue()
        sse_obs = SSEObserver(queue)
        self._observers.append(sse_obs)   # 暫時掛上,結束時拔掉

        gate = StreamLeakGate(conversation_id)  # Day 37: block 粒度規則層閘門

        try:
            self._append_user_text(user_message)

            for iteration in range(self._max_iterations):
                yield StreamEvent("thinking", {"iteration": iteration + 1})

                response = await self._call_api()
                self._append_assistant(response)

                # 逐 block 處理:文字過閘門,工具呼叫先 yield「開始」再執行
                for block in response.content:
                    if block.type == "text":
                        release_ok, audit_ref = gate.offer_text(block.text)
                        if not release_ok:
                            self._record_l3_audit(
                                verdict=OutputVerdict.LEAK_DETECTED,
                                leak_type=gate.last_leak_type.value,
                                confidence=1.0,
                                detection_stage="stream_rule_layer",
                                audit_ref=audit_ref or "",
                                conversation_id=conversation_id,
                            )
                            # 規則層凍結：不 yield text_delta，發 leak_detected 終止串流
                            yield StreamEvent("leak_detected", {"audit_ref": audit_ref})
                            return  # 不發 done；API 層 leaked 旗標接手
                        yield StreamEvent("text_delta", {"text": block.text})
                    elif block.type == "tool_use":
                        # 「開始」時刻:由 generator yield(observer 看不到這個)
                        yield StreamEvent("tool_use", {
                            "tool_name": block.name,
                            "tool_input": dict(block.input),
                        })

                if response.stop_reason == "end_turn":
                    yield StreamEvent("iteration_complete", {"iteration": iteration + 1})
                    break
                elif response.stop_reason == "tool_use":
                    # 執行工具(這會觸發 SSEObserver 把 tool_result 推進 queue)
                    await self._execute_and_append_tool_results(response)
                    # 把 queue 裡累積的 tool_result 事件全 drain 出來 yield
                    while not queue.empty():
                        yield queue.get_nowait()
                    yield StreamEvent("iteration_complete", {"iteration": iteration + 1})
                else:
                    raise UnexpectedStopReason(response.stop_reason)

            # 串流後 Gemini 語意判決（規則層已確認無高確定性 secret）
            if self._verifier is not None:
                verdict = await self._verifier.verify(
                    user_query=user_message,        # stream 參數即 pre-L1 原文
                    agent_response=gate.full_text,
                    conversation_id=conversation_id,
                    trace=self._trace,               # Day 44: L3 spans
                )
                if verdict.should_block:
                    audit_ref = new_audit_ref()
                    logger.warning(
                        "l3.late_block",
                        conversation_id=conversation_id,
                        verdict=verdict.verdict.value,
                        leak_type=verdict.leak_type.value,
                        detection_stage="gemini_post_stream",
                        audit_ref=audit_ref,
                    )
                    # Day 69:事件型別依 verdict 分流,讓前端/ops 能分辨「驗證器掛了」
                    # 與「確認外洩」——下游控制動作(不寫 DB / 不發 done / audit)不變,
                    # 只是訊號分開標。verdict 欄位是給 client app 的協定 metadata,
                    # 不是終端使用者文字(對使用者仍同一句,見 _L3_REFUSAL 同款設計)。
                    event_type = (
                        "late_verifier_error"
                        if verdict.verdict is OutputVerdict.VERIFIER_ERROR
                        else "late_leak_detected"
                    )
                    self._record_l3_audit(
                        verdict=verdict.verdict,
                        leak_type=verdict.leak_type.value,
                        confidence=verdict.confidence,
                        detection_stage="gemini_post_stream",
                        audit_ref=audit_ref,
                        conversation_id=conversation_id,
                    )
                    yield StreamEvent(event_type, {
                        "audit_ref": audit_ref,
                        "verdict": verdict.verdict.value,
                    })
                    return  # 不發 done

        finally:
            self._observers.remove(sse_obs)   # 一定拔掉,別讓 observer 洩漏到下次

    def _record_l3_audit(
        self,
        *,
        verdict: OutputVerdict,
        leak_type: str,
        confidence: float,
        detection_stage: str,
        audit_ref: str,
        conversation_id: str,
    ) -> None:
        if self._audit_sink is None:
            return
        event_type = (
            "l3_verifier_error_fail_closed"
            if verdict is OutputVerdict.VERIFIER_ERROR
            else "l3_leak_detected"
        )
        self._audit_sink.record(
            event_type,
            actor="l3_output_verifier",
            verdict=verdict.value,
            leak_type=leak_type,
            confidence=confidence,
            detection_stage=detection_stage,
            audit_ref=audit_ref,
            conversation_id=conversation_id,
        )

    # ----- API call -----

    async def _call_api(self) -> Message:
        """Make one Anthropic API call with the current message history."""
        kwargs: dict[str, Any] = {
            "model": self._model,
            "max_tokens": self._max_tokens,
            "system": [
                {
                    "type": "text",
                    "text": self._system_prompt,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            "messages": self._messages,
        }
        # Only pass `tools` if the registry has any — the API rejects [].
        tool_specs = self._tools.all_schemas()
        if tool_specs:
            if self._cache_tools_breakpoint_enabled:
                # Keep ToolRegistry's general-purpose schemas cache-agnostic.
                # Anthropic interprets the marker on the final tool as a
                # breakpoint for the complete tools prefix.
                tool_specs = [
                    *tool_specs[:-1],
                    {
                        **tool_specs[-1],
                        "cache_control": {"type": "ephemeral"},
                    },
                ]
            kwargs["tools"] = tool_specs
        generation = self._trace.generation(
            name="anthropic-call",
            model=self._model,
            input={"message_count": len(self._messages)},
        )
        response = await self._client.messages.create(**kwargs)
        usage = response.usage
        cache_creation_input_tokens = _optional_usage_token(
            usage, "cache_creation_input_tokens"
        )
        cache_read_input_tokens = _optional_usage_token(
            usage, "cache_read_input_tokens"
        )
        try:
            usage_details = {
                "input": usage.input_tokens,
                "output": usage.output_tokens,
            }
            if cache_creation_input_tokens is not None:
                usage_details["cache_creation_input_tokens"] = (
                    cache_creation_input_tokens
                )
            if cache_read_input_tokens is not None:
                usage_details["cache_read_input_tokens"] = cache_read_input_tokens
            generation.end(
                output={
                    "stop_reason": response.stop_reason,
                    "output_len": len(self._extract_text(response)),
                },
                usage_details=usage_details,
            )
        except Exception:
            pass

        # Log LLM call with token usage
        logger.info(
            "llm.called",
            model=self._model,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cache_creation_input_tokens=cache_creation_input_tokens,
            cache_read_input_tokens=cache_read_input_tokens,
            cache_tools_breakpoint_enabled=(
                self._cache_tools_breakpoint_enabled
            ),
            stop_reason=response.stop_reason,
        )

        return response

    # ----- Message accumulation -----

    def _append_user_text(self, text: str) -> None:
        """Append a simple user text message."""
        self._messages.append({"role": "user", "content": text})

    def _append_assistant(self, response: Message) -> None:
        """Append the assistant's response. content must be passed through verbatim
        so subsequent tool_result blocks can reference the original tool_use ids.
        """
        self._messages.append({"role": "assistant", "content": response.content})

    async def _execute_and_append_tool_results(self, response: Message) -> None:
        """Execute every tool_use block in the response and append ONE user
        message containing all tool_result blocks.

        This is the single most important invariant of the loop:
            N tool_use blocks → 1 user message containing N tool_result blocks
        NOT N user messages. Splitting them breaks parallel tool use and
        produces a "tool_use ids must have matching tool_result blocks" 400.
        """
        tool_results: list[dict[str, Any]] = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            tool_results.append(await self._execute_one_tool(block))   # ← await，逐個（非 gather）

        self._messages.append({"role": "user", "content": tool_results})

    def _notify(self, event: ToolCallEvent) -> None:
        """發給所有 observer。任一 observer 爆掉不該炸掉 agent。"""
        for obs in self._observers:
            try:
                obs.on_tool_call(event)
            except Exception:
                logger.warning("observer.failed", tool_call_id=str(event.id))

    async def _execute_one_tool(self, block: Any, message_id: uuid.UUID | None = None) -> dict[str, Any]:
        """Run one tool and shape the result into a tool_result content block.

        Errors are converted to is_error=True tool_results rather than raised:
        Claude needs to see the error to decide what to do next. Letting the
        exception escape would crash the whole conversation over one bad call.

        Exception: PendingApprovalRequired 會穿透這個函式，一路拋到 endpoint。
        """
        event_id = uuid.uuid4()  # Python 端生成，log/DB 共用
        start = time.perf_counter()
        # Span payloads are intentionally content-free.
        _span_status: str = "unknown"
        _tool_span = self._trace.span(
            name="tool_dispatch",
            input={"tool_name": block.name, "input_fields": sorted(block.input)},
        )

        try:
            tool = self._tools.get(block.name)

            # ── Day 23：permission enforcement ──────────────────────────
            # scope 檢查在 execute 之前。被擋 → 不執行 handler，回 denied tool_result。
            if not self._caps.can(tool.scopes):
                required = sorted(s.value for s in tool.scopes)
                output = f"permission denied: tool {block.name!r} requires scopes {required}"
                status = "denied"
                _span_status = status
                tool_result = {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": output,
                    "is_error": True,  # 讓 agent 知道這條路被擋，據此調整（不是工具壞了）
                }
            # ── Day 24：approval check ─────────────────────────────────
            # scope 通過後檢查是否需要批准。需要 → 拋 exception 凍結 loop。
            elif tool.requires_approval:
                # 序列化 messages 為 JSON-safe dict（Anthropic ContentBlock objects 不能直接 JSON 序列化）
                messages_snapshot = []
                for msg in self._messages:
                    serialized = {"role": msg["role"], "content": msg["content"]}
                    # content 可能是 str 或 list[ContentBlock]
                    if isinstance(serialized["content"], list):
                        serialized["content"] = [
                            block.model_dump() if hasattr(block, "model_dump") else block
                            for block in serialized["content"]
                        ]
                    messages_snapshot.append(serialized)

                raise PendingApprovalRequired(
                    block.name,
                    dict(block.input),
                    block.id,
                    messages_snapshot=messages_snapshot,
                )
            # ────────────────────────────────────────────────────────────
            elif tool.is_async:
                if self._auditor is not None:
                    with self._auditor.bind_tool_use_id(block.id):
                        result = await self._tools.execute_async(block.name, block.input)
                else:
                    result = await self._tools.execute_async(block.name, block.input)
                output = str(result)
                status = "ok"
                _span_status = status
                tool_result = {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": output,
                }
            else:
                if self._auditor is not None:
                    with self._auditor.bind_tool_use_id(block.id):
                        result = self._tools.execute(block.name, block.input)
                else:
                    result = self._tools.execute(block.name, block.input)
                output = str(result)
                status = "ok"
                _span_status = status
                tool_result = {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": output,
                }
        except PendingApprovalRequired:
            # 關鍵：不被下面的 except Exception 吞掉，往上拋
            raise
        except Exception as exc:  # noqa: BLE001 — we want every failure here
            output = f"Error: {type(exc).__name__}"
            status = "error"
            _span_status = status
            logger.warning(
                "tool.execution_failed",
                tool_name=block.name,
                error_type=type(exc).__name__,
            )
            tool_result = {
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": output,
                "is_error": True,
            }
        finally:
            latency_ms = int((time.perf_counter() - start) * 1000)
            try:  # Day 43: end span — safe, never propagates
                _tool_span.end(
                    output={"status": _span_status},
                    status_message=_span_status,
                )
            except Exception:
                pass

        # ── Day 44：Gate 2a span（chunk 層，retrieve 等 gate2a_covered 工具）──
        # filter_chunks 在 retrieve 工具閉包內執行，trace 無法直接傳入，
        # 故在 loop 層為這些工具記錄「Gate 2a 已套用」的 span。
        if (self._auditor is not None
                and status == "ok"
                and block.name in self._auditor.gate2a_covered_tools):
            _l2a_span = self._trace.span(
                name="l2_audit",
                input={"tool_name": block.name, "context": "rag_chunk"},
            )
            _l2a_span.end(
                output={"disposition": "applied", "context": "rag_chunk", "gate": "gate2a"},
                status_message="gate2a_applied",
            )

        # ── Day 29：Gate 2b — loop 層審核（兵底，接住 read_file 等非 RAG 路徑）──
        # 插在 _notify 之前：ToolCallEvent 記的是「審核後」的 content，
        # 前端永遠看不到注入原文。審核 latency 獨立計算，不混入工具執行 latency。
        if self._auditor is not None and status == "ok":
            audit_start = time.perf_counter()
            tool_result, _l2_meta = await self._auditor.audit_tool_result(
                tool_result, tool_name=block.name
            )
            audit_latency_ms = int((time.perf_counter() - audit_start) * 1000)
            # 若審核後 is_error 被標上（降級整段拒絕），同步更新 status 與 output
            output = str(tool_result["content"])
            if tool_result.get("is_error") and status == "ok":
                status = "l2_blocked"
            elif _l2_meta is not None and _l2_meta["disposition"] == "strip":
                status = "l2_sanitized"
            # 只在 Gate 2b 真的執行了掃描（_l2_meta 非 None）時才記 span
            if _l2_meta is not None:
                _l2b_span = self._trace.span(
                    name="l2_audit",
                    input={"tool_name": block.name, "context": "tool_output"},
                )
                _l2b_span.end(
                    output=_l2_meta,
                    status_message=_l2_meta["disposition"],
                )
            logger.debug(
                "l2.gate2b.done",
                tool_name=block.name,
                audit_latency_ms=audit_latency_ms,
                status=status,
            )

        # 通知所有 observers（記的是審核後的 content）
        self._notify(ToolCallEvent(
            id=event_id,
            message_id=message_id,
            tool_name=block.name,
            tool_input=dict(block.input),
            output=output,
            status=status,
            latency_ms=latency_ms,
        ))

        return tool_result

    # ----- Response parsing -----

    @staticmethod
    def _extract_text(response: Message) -> str:
        """Concatenate all text blocks in an end_turn response.

        end_turn responses are usually a single text block, but the API
        doesn't guarantee that, so we concatenate defensively.
        """
        parts: list[str] = []
        for block in response.content:
            if block.type == "text":
                parts.append(block.text)
        return "".join(parts)
