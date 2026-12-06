"""Chat endpoint — the main user-facing API for VaultAgent.

POST /chat persists one user turn and returns the final reply. POST /chat/stream
provides the same agent/security path over SSE. Security-terminal streams keep
content out of the transcript while persisting content-free audit metadata.

Day 24: Human-in-the-loop approval endpoints (POST /approvals/{id}/approve, /reject).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from vaultagent.agent.loop import Agent, AgentError, PendingApprovalRequired
from vaultagent.agent.observers_impl import LoggingObserver, PersistenceObserver
from vaultagent.agent.stream_events import StreamEvent
from vaultagent.api.dependencies import (
    _explicit_state_value,
    build_agent_with_observer,
    build_request_security,
    get_session,
)
from vaultagent.observability.tracing import start_trace
from vaultagent.db.models import AuditLog, Conversation, Message, PendingApproval, ToolCall
from vaultagent.hitl.expiry import ApprovalState, evaluate_approval_state, settle_if_expired
from vaultagent.security.audit_chain import append_chained_audit_logs
from vaultagent.security.l1_shadow import observe_l1_shadow
from vaultagent.security.permissions import DEFAULT_SESSION

router = APIRouter(tags=["chat"])

_RETRYABLE_UPSTREAM_STATUS_CODES = {408, 409, 429}
_UPSTREAM_UNAVAILABLE_MESSAGE = (
    "The AI service is temporarily unavailable. Please try again."
)


def _stream_error_message(exc: Exception) -> str:
    """Return a safe, actionable SSE error without leaking provider details."""
    status_code = getattr(exc, "status_code", None)
    if (
        isinstance(status_code, int)
        and (status_code in _RETRYABLE_UPSTREAM_STATUS_CODES or status_code >= 500)
    ):
        return _UPSTREAM_UNAVAILABLE_MESSAGE

    if type(exc).__name__ in {"APIConnectionError", "APITimeoutError"}:
        return _UPSTREAM_UNAVAILABLE_MESSAGE

    return "internal error"


async def _stage_security_audits(
    session: AsyncSession,
    persistence: PersistenceObserver,
    *,
    conversation_id: uuid.UUID,
) -> int:
    """Move content-free request-local security decisions into the DB session."""
    audit_buffer = getattr(persistence, "security_audit", None)
    if audit_buffer is None:
        return 0
    events = audit_buffer.drain()
    rows: list[AuditLog] = []
    for event in events:
        payload = dict(event.payload)
        payload.setdefault("conversation_id", str(conversation_id))
        rows.append(AuditLog(
            event_type=event.event_type,
            payload=payload,
            actor=event.actor,
        ))
    if rows:
        await append_chained_audit_logs(session, rows)
    return len(events)


def _snapshot_user_query(messages: list[dict]) -> str:
    """Recover the latest plain user query without serializing tool results."""
    for message in reversed(messages):
        if message.get("role") == "user" and isinstance(message.get("content"), str):
            return message["content"]
    return ""


class ChatRequest(BaseModel):
    """Request schema for POST /chat."""

    message: str = Field(
        ...,
        min_length=1,
        max_length=8000,
        description="The user's message to the agent.",
    )


class ChatResponse(BaseModel):
    """Response schema for POST /chat."""

    reply: str = Field(..., description="The agent's final text reply.")
    conversation_id: uuid.UUID = Field(
        ...,
        description="The ID of the conversation created for this exchange.",
    )
    iterations: int = Field(
        ...,
        description="How many model round-trips the agent loop took.",
    )
    stop_reason: str = Field(
        ...,
        description="The stop_reason of the final model response.",
    )
    approval_id: uuid.UUID | None = Field(
        None,
        description="Day 24: approval ID when stop_reason='pending_approval'",
    )
    tool_name: str | None = Field(
        None,
        description="Day 42: tool name when stop_reason='pending_approval'",
    )
    tool_input: dict | None = Field(
        None,
        description="Day 42: tool input when stop_reason='pending_approval'",
    )


@router.post("/chat", response_model=ChatResponse)
async def chat(
    req: ChatRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> ChatResponse:
    """Process a user message and return the agent's reply.

    Raises:
        HTTPException: 500 if the agent loop fails (max iterations, unexpected stop_reason, etc).
    """
    # 1. 建立對話，先拿到 conversation_id 來綁 log context
    conversation = Conversation(user_id="local-dev")
    request_id = uuid.uuid4()

    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(
        conversation_id=str(conversation.id),
        request_id=str(request_id),
    )
    log = structlog.get_logger()
    log.info("chat.received", message_len=len(req.message))

    # Day 43: create trace per request; session_id = conversation_id groups all turns
    trace = start_trace(
        name="chat",
        session_id=str(conversation.id),
        metadata={"request_id": str(request_id)},
    )
    agent, persistence = build_agent_with_observer(request, trace=trace)

    # 2. 第一道閘門：輸入過 classifier —— Day 68: SHADOW MODE,不 enforce。
    # 背景:Day 27 disable 當時的理由(「100% false positive rate」)指的是已經被換掉的
    # Haiku 版 classifier(commit 7439351 之後一天,b1bc017 就把它換成 DeepSeek 官方
    # API),那個理由現在已經作廢。但現有 benchmark(P=0.962/R=1.0)是在設計出來測 FP
    # 的 21 筆 benign 語料上量的,不是生產流量抽樣——L1 在 /chat 從 Day 27 起沒有真的
    # 跑過一次,沒有任何生產誤殺率數據可以支撐直接 enforce 的決策。
    # 所以這裡是 shadow:真的跑 classify()(連帶兌現 Day 44 預留、Day 58 挪過來的
    # l1_classify span),但 MALICIOUS 判定只記錄,不 enforce、不 block——
    # 目的是先收集 L1 對生產正常流量的真實行為,go/no-go enforce 決策留到有真數據再做。
    # fail-closed(DeepSeek 呼叫/解析失敗 → category="classifier_error" → 判 MALICIOUS)
    # 在 shadow 下同樣只記錄、不擋——shadow mode 的定義是什麼都不擋,fail-closed 不是例外。
    await observe_l1_shadow(
        req.message,
        conversation_id=str(conversation.id),
        trace=trace,
        log=log,
        session_factory=request.app.state.sessionmaker,
    )
    # 不 return —— 不管 verdict 是什麼，都繼續往下跑 agent.run()。

    conversation.messages.append(Message(role="user", content=req.message))

    # 3. 跑 agent（可能遇到需批准的工具）
    try:
        result = await agent.run(req.message, conversation_id=str(conversation.id))
    except PendingApprovalRequired as pending:
        # Day 24: 工具需要批准 → 凍結執行狀態
        # messages_snapshot 從 exception 拿（已在拋出時凍結）
        log.info(
            "chat.pending_approval",
            tool_name=pending.tool_name,
            tool_use_id=pending.tool_use_id,
        )
        approval = PendingApproval(
            conversation_id=conversation.id,
            tool_name=pending.tool_name,
            tool_input=pending.tool_input,
            tool_use_id=pending.tool_use_id,
            messages_snapshot=pending.messages_snapshot,  # 從 exception 拿
            status="pending",
            trace_id=trace.trace_id,  # Day 44: 存 trace_id 供 Trace 2 串鏈
        )
        session.add(approval)
        session.add(conversation)  # conversation 也要落盤
        await session.commit()

        # Day 44: HITL cross-trace — 記錄 pending 事件，這個 trace 到此結束
        trace.event(
            name="hitl_request",
            input={"approval_id": str(approval.id), "tool_name": pending.tool_name},
        )
        trace.update(metadata={
            "hitl": True,
            "approval_id": str(approval.id),
            "request_id": str(request_id),
        })
        trace.end()  # Day 43: end trace for this turn
        return ChatResponse(
            reply="This action requires approval before it can proceed.",
            conversation_id=conversation.id,
            iterations=0,
            stop_reason="pending_approval",
            approval_id=approval.id,
            tool_name=pending.tool_name,
            tool_input=pending.tool_input,
        )

    # 4. 記 assistant 回覆
    assistant_msg = Message(role="assistant", content=result.reply)
    conversation.messages.append(assistant_msg)
    session.add(conversation)
    await session.flush()  # flush 拿到 conversation.id / message.id（還沒 commit）

    # 5. drain observer，把 tool_calls 接到 assistant message，同一個 transaction
    pending = persistence.drain()
    if pending:
        for e in pending:
            tool_call = ToolCall(
                id=e.id,
                message_id=assistant_msg.id,
                tool_name=e.tool_name,
                input=e.tool_input,
                output=e.output,
                status=e.status,
                latency_ms=e.latency_ms,
            )
            session.add(tool_call)

            # ── Day 23：denied 的工具呼叫額外進 audit_log（安全事件集中視圖）──
            if e.status == "denied":
                await append_chained_audit_logs(session, [
                    AuditLog(
                        event_type="tool_call_denied",
                        payload={
                            "tool_name": e.tool_name,
                            "status": "denied",
                        },
                        actor="permission_enforcer",
                    )
                ])

    await _stage_security_audits(
        session, persistence, conversation_id=conversation.id
    )
    await session.commit()  # conversation + messages + tool_calls + audits
    log.info("chat.completed", iterations=result.iterations, stop_reason=result.stop_reason)
    trace.end()  # Day 43: end trace for this turn

    return ChatResponse(
        reply=result.reply,
        conversation_id=conversation.id,
        iterations=result.iterations,
        stop_reason=result.stop_reason,
    )


@router.post("/chat/stream")
async def chat_stream(
    req: ChatRequest,
    request: Request,
    session: AsyncSession | None = Depends(get_session),
) -> StreamingResponse:
    """Process a user message and stream agent state events via SSE.

    Returns Server-Sent Events with types: thinking, text_delta, tool_use,
    tool_result, iteration_complete, pending_approval, done, error, and the
    security-terminal event types declared in stream_events.py.

    The final 'done' event includes the conversation_id after DB persistence.
    """
    async def event_generator():
        conversation = Conversation(user_id="local-dev")
        request_id = uuid.uuid4()
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            conversation_id=str(conversation.id),
            request_id=str(request_id),
        )
        log = structlog.get_logger()
        log.info("chat.stream.received", message_len=len(req.message))

        # Day 43: trace per streaming turn; agent created here so trace is available
        trace = start_trace(
            name="chat_stream",
            session_id=str(conversation.id),
            metadata={"request_id": str(request_id)},
        )
        agent, persistence = build_agent_with_observer(request, trace=trace)

        # L1 stays shadow-only.  Its independent commit happens before the
        # stream starts so every later terminal branch retains the observation.
        # No-DB mode has no durable cohort and therefore skips observation.
        if session is not None:
            await observe_l1_shadow(
                req.message,
                conversation_id=str(conversation.id),
                trace=trace,
                log=log,
                session_factory=request.app.state.sessionmaker,
            )

        conversation.messages.append(Message(role="user", content=req.message))
        reply_parts: list[str] = []

        try:
            # 1. 邊跑邊發事件
            leaked = False
            async for event in agent.stream(req.message, conversation_id=str(conversation.id)):
                if event.type in ("leak_detected", "late_leak_detected", "late_verifier_error"):
                    leaked = True
                    if session is not None:
                        try:
                            staged = await _stage_security_audits(
                                session,
                                persistence,
                                conversation_id=conversation.id,
                            )
                            if staged:
                                await session.commit()
                        except Exception as exc:
                            await session.rollback()
                            log.error(
                                "chat.stream.security_audit_persist_failed",
                                error_type=type(exc).__name__,
                            )
                if event.type == "text_delta":
                    reply_parts.append(event.data["text"])
                yield event.to_sse()

            if leaked:
                # 不寫 DB（不持久化被攔回覆）、不發 done。
                # reply_parts 含 secret 之前已釋放的塊，不寫入 = 不儲存洩漏。
                # 被攔回合不進 transcript；前端以 security-terminal 狀態呈現。
                return

            # 2. agent 跑完 → 寫 DB (只在有資料庫時才寫入)
            if session is not None:
                assistant_msg = Message(role="assistant", content="".join(reply_parts))
                conversation.messages.append(assistant_msg)
                session.add(conversation)
                await session.flush()

                pending = persistence.drain()
                if pending:
                    await session.execute(insert(ToolCall), [
                        {
                            "id": e.id, "message_id": assistant_msg.id,
                            "tool_name": e.tool_name, "input": e.tool_input,
                            "output": e.output, "status": e.status,
                            "latency_ms": e.latency_ms,
                        } for e in pending
                    ])
                await _stage_security_audits(
                    session, persistence, conversation_id=conversation.id
                )
                await session.commit()
                log.info("chat.stream.completed")
                trace.end()  # Day 43

                # 3. 最後一筆:done,帶 conversation_id
                yield StreamEvent("done", {
                    "conversation_id": str(conversation.id),
                }).to_sse()
            else:
                # 無資料庫模式：直接返回 done（不帶 conversation_id）
                log.info("chat.stream.completed_no_db")
                trace.end()  # Day 43
                yield StreamEvent("done", {
                    "conversation_id": str(conversation.id),  # 臨時 ID，未持久化
                }).to_sse()

        except PendingApprovalRequired as pending:
            # Streaming HITL 與 /chat 共用同一個 PendingApproval row 及後續
            # approve/reject fence state machine。只有 DB commit 成功後才可對
            # client 發 pending_approval；否則 approval_id 會是無法操作的假票。
            log.info(
                "chat.stream.pending_approval",
                tool_name=pending.tool_name,
                tool_use_id=pending.tool_use_id,
            )

            if session is None:
                log.error(
                    "chat.stream.pending_approval_unavailable",
                    reason="database_not_configured",
                )
                trace.end()
                yield StreamEvent("error", {
                    "message": "Approval is temporarily unavailable.",
                }).to_sse()
                return

            try:
                approval = PendingApproval(
                    conversation_id=conversation.id,
                    tool_name=pending.tool_name,
                    tool_input=pending.tool_input,
                    tool_use_id=pending.tool_use_id,
                    messages_snapshot=pending.messages_snapshot,
                    status=ApprovalState.PENDING.value,
                    trace_id=trace.trace_id,
                )
                session.add(approval)
                session.add(conversation)
                await session.commit()
            except Exception as exc:
                await session.rollback()
                log.error(
                    "chat.stream.pending_approval_persist_failed",
                    error_type=type(exc).__name__,
                )
                trace.end()
                yield StreamEvent("error", {"message": "internal error"}).to_sse()
                return

            trace.event(
                name="hitl_request",
                input={
                    "approval_id": str(approval.id),
                    "tool_name": pending.tool_name,
                },
            )
            trace.update(metadata={
                "hitl": True,
                "approval_id": str(approval.id),
                "request_id": str(request_id),
            })
            trace.end()

            yield StreamEvent("pending_approval", {
                "approval_id": str(approval.id),
                "tool_name": pending.tool_name,
                "tool_input": pending.tool_input,
            }).to_sse()
            return

        except Exception as exc:
            if session is not None:
                await session.rollback()
            log.error("chat.stream.failed", error_type=type(exc).__name__)
            trace.end()  # Day 43: end even on error
            # 即使爆了也要讓前端收到 error 事件,不是斷線乾等
            yield StreamEvent("error", {"message": _stream_error_message(exc)}).to_sse()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",   # 關掉 nginx 緩衝,事件才會即時送出(Month 4 上雲會謝謝你)
        },
    )


# ---------- Day 24: Human-in-the-loop approval endpoints ----------


@router.post("/approvals/{approval_id}/approve", response_model=ChatResponse)
async def approve_tool(
    approval_id: uuid.UUID,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> ChatResponse:
    """批准一個待審批的工具呼叫，執行工具並續跑 agent。

    Day 45 fence state machine:
    pending → in_progress (FENCE commit) → approved | failed
    Guard 保證：一旦 execute 被嘗試，approval 永遠不回 pending，
    所以任何重試都被攔截，工具最多被執行一次。
    """
    log = structlog.get_logger()

    # 1. 讀取 pending approval
    approval = await session.get(PendingApproval, approval_id)
    if approval is None:
        raise HTTPException(404, "No pending approval with that ID")

    # ── 複合 guard：不可只看 status 欄位（lazy expire / lazy inflight timeout）──
    now = datetime.now(timezone.utc)
    approval_state = evaluate_approval_state(approval, now=now)

    if approval_state is ApprovalState.EXPIRED:
        settle_if_expired(approval, now=now)
        await append_chained_audit_logs(session, [
            AuditLog(
                event_type="tool_approval_expired",
                payload={"approval_id": str(approval_id), "tool_name": approval.tool_name,
                         "on": "approve_attempt"},
                actor="local-dev",
            )
        ])
        await session.commit()
        # Day 44: emit hitl_expired event on its own trace
        _trace_expired = start_trace(
            name="approval_expired",
            session_id=str(approval.conversation_id),
            metadata={"approval_id": str(approval_id), "resumed_from": approval.trace_id},
        )
        _trace_expired.event(name="hitl_expired", input={"approval_id": str(approval_id)})
        _trace_expired.end()
        raise HTTPException(410, "This approval has expired and can no longer be approved")

    if approval_state is ApprovalState.IN_PROGRESS:
        # Fence 已 commit，另一個請求正在 execute 中，絕對不能重複執行
        raise HTTPException(409, "Conflict: approval is already executing")

    if approval_state is ApprovalState.FAILED:
        # inflight timeout（DB=in_progress 但逾時）或先前 execute/resume 失敗（DB=failed）
        # 兩種都是終態，不可重試
        settle_if_expired(approval, now=now)  # inflight timeout 寫回 failed
        await session.commit()
        raise HTTPException(409, "Conflict: approval has failed and cannot be retried")

    if approval_state is not ApprovalState.PENDING:
        # approved, rejected
        raise HTTPException(404, "No pending approval with that ID")

    log.info("approval.processing", approval_id=str(approval_id), tool_name=approval.tool_name)

    # Day 44: Trace 2 — session_id = conversation_id（與 Trace 1 同 session）
    trace2 = start_trace(
        name="approval_resume",
        session_id=str(approval.conversation_id),
        metadata={
            "approval_id": str(approval_id),
            "resumed_from": approval.trace_id,
        },
    )
    trace2.event(name="hitl_resume", input={"approval_id": str(approval_id)})

    # ── FENCE：先 commit in_progress，再執行工具 ─────────────────────────────
    # 此 commit 後，任何後續的 approve/reject 都會被 guard 攔截（in_progress/failed），
    # 保證工具最多被執行一次（即使 execute 後 resume 失敗、或進程崩潰）。
    approval.status = ApprovalState.IN_PROGRESS.value
    approval.fenced_at = now
    await session.commit()

    state = request.app.state
    persistence: PersistenceObserver | None = None
    try:
        registry, auditor, audit_buffer = build_request_security(request)
        tool = registry.get(approval.tool_name)
        # 2. 執行工具（透過 registry）
        if tool.is_async:
            if auditor is not None:
                with auditor.bind_tool_use_id(approval.tool_use_id):
                    tool_output = await registry.execute_async_checked(
                        approval.tool_name, approval.tool_input
                    )
            else:
                tool_output = await registry.execute_async_checked(
                    approval.tool_name, approval.tool_input
                )
        else:
            if auditor is not None:
                with auditor.bind_tool_use_id(approval.tool_use_id):
                    tool_output = registry.execute_checked(
                        approval.tool_name, approval.tool_input
                    )
            else:
                tool_output = registry.execute_checked(
                    approval.tool_name, approval.tool_input
                )

        approved_result = {
            "type": "tool_result",
            "tool_use_id": approval.tool_use_id,
            "content": str(tool_output),
        }
        approved_status = "approved"
        if auditor is not None:
            approved_result, l2_meta = await auditor.audit_tool_result(
                approved_result, tool_name=approval.tool_name
            )
            if approved_result.get("is_error"):
                approved_status = "l2_blocked"
            elif l2_meta is not None and l2_meta["disposition"] == "strip":
                approved_status = "l2_sanitized"
        approved_output = str(approved_result["content"])

        # 3. 建 agent + 續跑（trace2 傳入，確保 resumed agent 的 LLM/tool spans 掛在 Trace 2 下）
        persistence = PersistenceObserver(security_audit=audit_buffer)
        agent = Agent(
            client=state.anthropic_client,
            model=state.model,
            system_prompt=state.system_prompt,
            tools=registry,
            capabilities=DEFAULT_SESSION,
            cache_tools_breakpoint_enabled=(
                state.prompt_cache_tools_breakpoint_enabled
            ),
            observers=[LoggingObserver(), persistence],
            auditor=auditor,
            verifier=_explicit_state_value(state, "verifier"),
            audit_sink=audit_buffer,
            trace=trace2,  # Day 44: Trace 2 串鏈
        )

        result = await agent.resume_with_tool_result(
            messages=approval.messages_snapshot,
            tool_use_id=approval.tool_use_id,
            tool_output=approved_output,
            is_error=bool(approved_result.get("is_error")),
            user_input=_snapshot_user_query(approval.messages_snapshot),
            conversation_id=str(approval.conversation_id),
        )

        # --- 對話持久化（對齊 /chat 主路徑）---
        stmt = select(Conversation).where(Conversation.id == approval.conversation_id).options(
            selectinload(Conversation.messages)
        )
        result_query = await session.execute(stmt)
        conversation = result_query.scalar_one()

        assistant_msg = Message(role="assistant", content=result.reply)
        conversation.messages.append(assistant_msg)
        await session.flush()

        # 手建被批准工具的 tool_call（observer 收不到——它是 registry.execute() 直接跑的）
        approved_tool_call = ToolCall(
            id=uuid.uuid4(),
            message_id=assistant_msg.id,
            tool_name=approval.tool_name,
            input=approval.tool_input,
            output=approved_output,
            status=approved_status,
            latency_ms=0,
        )
        session.add(approved_tool_call)

        for e in persistence.drain():
            session.add(ToolCall(
                id=e.id,
                message_id=assistant_msg.id,
                tool_name=e.tool_name,
                input=e.tool_input,
                output=e.output,
                status=e.status,
                latency_ms=e.latency_ms,
            ))

        # 4. 更新 approval 狀態 → approved
        approval.status = ApprovalState.APPROVED.value
        approval.reviewed_at = datetime.now(timezone.utc)
        approval.reviewed_by = "local-dev"

        await append_chained_audit_logs(session, [
            AuditLog(
                event_type="tool_approved",
                payload={
                    "tool_name": approval.tool_name,
                    "approval_id": str(approval_id),
                    "status": approved_status,
                },
                actor="local-dev",
            )
        ])

        await _stage_security_audits(
            session, persistence, conversation_id=approval.conversation_id
        )
        await session.commit()
        log.info("approval.approved", approval_id=str(approval_id))
        trace2.end()

        return ChatResponse(
            reply=result.reply,
            conversation_id=approval.conversation_id,
            iterations=result.iterations,
            stop_reason=result.stop_reason,
            approval_id=None,
        )

    except AgentError as exc:
        # execute 或 resume 拋 AgentError（含 MaxIterationsExceeded 等子類）→ 502
        approval.status = ApprovalState.FAILED.value
        approval.reviewed_at = datetime.now(timezone.utc)
        approval.reviewed_by = "system:resume_failed"
        await append_chained_audit_logs(session, [
            AuditLog(
                event_type="tool_resume_failed",
                payload={"approval_id": str(approval_id), "error_type": type(exc).__name__},
                actor="system",
            )
        ])
        if persistence is not None:
            await _stage_security_audits(
                session, persistence, conversation_id=approval.conversation_id
            )
        await session.commit()
        log.error(
            "approval.resume_failed",
            approval_id=str(approval_id),
            error_type=type(exc).__name__,
        )
        trace2.end()
        raise HTTPException(502, "agent failed to complete the request")

    except Exception as exc:
        # 其他例外（DB 錯誤、網路錯誤等）→ 500
        approval.status = ApprovalState.FAILED.value
        approval.reviewed_at = datetime.now(timezone.utc)
        approval.reviewed_by = "system:resume_failed"
        await append_chained_audit_logs(session, [
            AuditLog(
                event_type="tool_resume_failed",
                payload={"approval_id": str(approval_id), "error_type": type(exc).__name__},
                actor="system",
            )
        ])
        if persistence is not None:
            await _stage_security_audits(
                session, persistence, conversation_id=approval.conversation_id
            )
        await session.commit()
        log.error(
            "approval.internal_error",
            approval_id=str(approval_id),
            error_type=type(exc).__name__,
        )
        trace2.end()
        raise HTTPException(500, "internal server error")


@router.post("/approvals/{approval_id}/reject", response_model=ChatResponse)
async def reject_tool(
    approval_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> ChatResponse:
    """拒絕一個待審批的工具呼叫，不執行、不續跑，直接終結。"""
    log = structlog.get_logger()

    # 1. 讀取 pending approval
    approval = await session.get(PendingApproval, approval_id)
    if approval is None:
        raise HTTPException(404, "No pending approval with that ID")

    # ── 複合 guard：過期 + 被 reject = 收斂成 expired（真實終止原因）────────────
    # reject 與 expire 對使用者結果一致（都是「不執行」），回成功語意、不報 410。
    now = datetime.now(timezone.utc)
    reject_state = evaluate_approval_state(approval, now=now)
    if reject_state is ApprovalState.EXPIRED:
        settle_if_expired(approval, now=now)
        await append_chained_audit_logs(session, [
            AuditLog(
                event_type="tool_approval_expired",
                payload={"approval_id": str(approval_id), "tool_name": approval.tool_name,
                         "on": "reject_attempt"},
                actor="local-dev",
            )
        ])
        await session.commit()
        # Day 44: emit hitl_expired event
        _trace_expired = start_trace(
            name="approval_expired",
            session_id=str(approval.conversation_id),
            metadata={"approval_id": str(approval_id), "resumed_from": approval.trace_id},
        )
        _trace_expired.event(name="hitl_expired", input={"approval_id": str(approval_id)})
        _trace_expired.end()
        return ChatResponse(
            reply=f"The requested action ({approval.tool_name}) expired before review "
                  f"and was not performed.",
            conversation_id=approval.conversation_id,
            iterations=0,
            stop_reason="expired",
            approval_id=None,
        )
    if reject_state is ApprovalState.IN_PROGRESS:
        # 工具可能已執行，reject 會誤稱「未執行」，禁止
        raise HTTPException(
            409,
            "Conflict: approval is executing, cannot be rejected",
        )

    if reject_state is ApprovalState.FAILED:
        # inflight timeout 或先前失敗——終態，沒東西可 reject
        settle_if_expired(approval, now=now)  # inflight timeout 寫回 failed
        await session.commit()
        raise HTTPException(409, "Conflict: approval has failed and cannot be rejected")

    if reject_state is not ApprovalState.PENDING:
        raise HTTPException(404, "No pending approval with that ID")

    log.info("approval.rejecting", approval_id=str(approval_id), tool_name=approval.tool_name)

    # Day 44: start reject trace (symmetric to approve, cheap but useful in session view)
    _trace_reject = start_trace(
        name="approval_reject",
        session_id=str(approval.conversation_id),
        metadata={"approval_id": str(approval_id), "resumed_from": approval.trace_id},
    )
    _trace_reject.event(name="hitl_reject", input={"approval_id": str(approval_id)})

    # 2. 更新狀態（不執行工具、不續跑）
    approval.status = "rejected"
    approval.reviewed_at = datetime.now(timezone.utc)
    approval.reviewed_by = "local-dev"

    # 3. 寫 audit_log
    await append_chained_audit_logs(session, [
        AuditLog(
            event_type="tool_rejected",
            payload={
                "tool_name": approval.tool_name,
                "approval_id": str(approval_id),
                "status": "rejected",
            },
            actor="local-dev",
        )
    ])

    await session.commit()
    log.info("approval.rejected", approval_id=str(approval_id))

    _trace_reject.end()  # Day 44: end reject trace

    return ChatResponse(
        reply=f"The requested action ({approval.tool_name}) was rejected and not performed.",
        conversation_id=approval.conversation_id,
        iterations=0,
        stop_reason="rejected",
        approval_id=None,
    )
