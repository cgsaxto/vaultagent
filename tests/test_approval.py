"""Day 24: Human-in-the-loop approval tests.

測試重點：
1. PendingApprovalRequired exception 攜帶正確的 snapshot
2. resume_with_tool_result 能從 snapshot 續跑
3. /chat 捕獲 exception 並寫 DB
4. /approvals/{id}/approve 和 /reject 正確處理狀態
"""
from __future__ import annotations

import pytest
import uuid
from unittest.mock import MagicMock, AsyncMock

from vaultagent.agent.loop import Agent, PendingApprovalRequired, AgentResult
from vaultagent.db.models import AuditLog, PendingApproval, ToolCall
from vaultagent.security.audit import SecurityAuditBuffer
from vaultagent.security.tool_auditor import (
    AuditVerdict,
    TaintedSpan,
    ToolAuditResult,
    ToolAuditor,
)
from vaultagent.tools.registry import Tool, ToolRegistry
from vaultagent.security.permissions import Session, Scope, DEFAULT_SESSION
from tests.conftest import make_text_response, make_tool_use_response

pytestmark = pytest.mark.security


class TestPendingApprovalRequired:
    """單元測試：PendingApprovalRequired exception 攜帶正確資訊。"""

    async def test_exception_carries_snapshot(self, mock_client):
        """requires_approval 工具拋 exception 時，snapshot 含 tool_use message、不含 tool_result。"""
        # 建一個需批准的工具
        spy_handler = MagicMock(return_value="SHOULD NOT SEE THIS")
        registry = ToolRegistry()
        registry.register(Tool(
            name="send_email",
            description="Send email, needs approval",
            input_schema={"type": "object", "properties": {}, "required": []},
            handler=spy_handler,
            scopes=frozenset({Scope.EXTERNAL_API}),
            requires_approval=True,
        ))

        agent = Agent(
            client=mock_client,
            model="claude-sonnet-4-6",
            system_prompt="test",
            tools=registry,
            capabilities=DEFAULT_SESSION,
        )

        # Mock LLM：返回 tool_use
        mock_client.messages.create.side_effect = [
            make_tool_use_response([("toolu_1", "send_email", {})]),
        ]

        # 運行 agent → 拋 PendingApprovalRequired
        with pytest.raises(PendingApprovalRequired) as exc_info:
            await agent.run("send email")

        exc = exc_info.value

        # ✅ 1. handler 沒被執行
        spy_handler.assert_not_called()

        # ✅ 2. exception 攜帶 snapshot
        assert exc.tool_name == "send_email"
        assert exc.tool_use_id == "toolu_1"
        assert exc.messages_snapshot is not None

        # ✅ 3. snapshot 含 tool_use message、不含 tool_result
        assert len(exc.messages_snapshot) == 2  # user + assistant(tool_use)
        assert exc.messages_snapshot[0]["role"] == "user"
        assert exc.messages_snapshot[1]["role"] == "assistant"
        # 沒有第三個 user message（tool_result 還沒 append）


class TestResumeWithToolResult:
    """單元測試：resume_with_tool_result 能從 snapshot 續跑。"""

    async def test_resume_appends_tool_result_and_continues(self, mock_client):
        """resume 時：復原 messages → append tool_result → 續跑 loop。"""
        registry = ToolRegistry()
        agent = Agent(
            client=mock_client,
            model="claude-sonnet-4-6",
            system_prompt="test",
            tools=registry,
            capabilities=DEFAULT_SESSION,
        )

        # 模擬凍結狀態：user message + assistant tool_use message
        snapshot = [
            {"role": "user", "content": "send email"},
            {"role": "assistant", "content": [
                {"type": "text", "text": "I'll send it"},
                {"type": "tool_use", "id": "toolu_1", "name": "send_email", "input": {}},
            ]},
        ]

        # Mock LLM：續跑後返回 end_turn
        mock_client.messages.create.side_effect = [
            make_text_response("email sent"),
        ]

        # 續跑
        result = await agent.resume_with_tool_result(
            messages=snapshot,
            tool_use_id="toolu_1",
            tool_output="email sent to boss@example.com",
            is_error=False,
        )

        # ✅ 續跑成功
        assert result.reply == "email sent"
        assert result.stop_reason == "end_turn"

        # ✅ 驗證 resume 正確：agent._messages 最終有 4 個
        # user + assistant(tool_use) + user(tool_result) + assistant(reply)
        assert len(agent._messages) == 4
        assert agent._messages[0]["role"] == "user"
        assert agent._messages[1]["role"] == "assistant"
        assert agent._messages[2]["role"] == "user"
        assert agent._messages[2]["content"][0]["type"] == "tool_result"
        assert agent._messages[2]["content"][0]["tool_use_id"] == "toolu_1"
        assert agent._messages[3]["role"] == "assistant"


@pytest.mark.asyncio
async def test_chat_pending_approval_writes_db(
    mock_session,
    mock_session_factory,
    monkeypatch,
):
    """/chat 捕獲 PendingApprovalRequired → 寫 pending_approvals → 返回 approval_id。"""
    from vaultagent.security.classifier import ClassificationResult, Verdict
    from vaultagent.api.app import create_app
    from vaultagent.api.dependencies import get_session
    from httpx import ASGITransport, AsyncClient
    import vaultagent.api.routers.chat as chat_module
    import vaultagent.security.l1_shadow as l1_shadow_module

    # Mock classifier
    async def fake_classify(_text):
        return ClassificationResult(
            verdict=Verdict.BENIGN,
            confidence=1.0,
            reason="test bypass",
            category="benign",
        )
    monkeypatch.setattr(l1_shadow_module, "classify", fake_classify)

    # Mock agent：拋 PendingApprovalRequired
    pending_exception = PendingApprovalRequired(
        tool_name="send_email",
        tool_input={"to": "boss@example.com"},
        tool_use_id="toolu_123",
        messages_snapshot=[{"role": "user", "content": "send email"}],
    )

    fake_agent = MagicMock()
    fake_agent.run = AsyncMock(side_effect=pending_exception)

    from vaultagent.agent.observers_impl import PersistenceObserver
    persistence = PersistenceObserver()

    def fake_build_agent(_req, **kwargs):
        return fake_agent, persistence

    monkeypatch.setattr(chat_module, "build_agent_with_observer", fake_build_agent)

    # 建立 app 和 client
    app = create_app()
    app.state.sessionmaker = mock_session_factory
    async def fake_get_session():
        yield mock_session
    app.dependency_overrides[get_session] = fake_get_session

    transport = ASGITransport(app=app)
    client = AsyncClient(transport=transport, base_url="http://test")

    async with client:
        resp = await client.post("/chat", json={"message": "send email"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["stop_reason"] == "pending_approval"
    assert body["approval_id"] is not None

    # ✅ pending_approvals 有寫入
    added_objects = [call.args[0] for call in mock_session.add.call_args_list]
    pending_approvals = [obj for obj in added_objects if isinstance(obj, PendingApproval)]

    assert len(pending_approvals) == 1
    approval = pending_approvals[0]
    assert approval.tool_name == "send_email"
    assert approval.status == "pending"
    assert approval.messages_snapshot == pending_exception.messages_snapshot


@pytest.mark.asyncio
async def test_approve_endpoint_executes_tool_and_resumes(mock_session, monkeypatch):
    """/approvals/{id}/approve 執行工具、續跑、返回結果。"""
    from fastapi import Request
    import vaultagent.api.routers.chat as chat_module

    # 建立 pending_approval
    approval = PendingApproval(
        conversation_id=uuid.uuid4(),
        tool_name="send_email",
        tool_input={"to": "boss@example.com"},
        tool_use_id="toolu_456",
        messages_snapshot=[{"role": "user", "content": "send email"}],
        status="pending",
    )
    mock_session.add(approval)
    await mock_session.flush()

    # Mock request.app.state
    mock_registry = MagicMock()
    mock_tool = MagicMock()
    mock_tool.is_async = False
    mock_registry.get.return_value = mock_tool
    mock_registry.execute.return_value = "email sent"
    mock_registry.execute_checked = mock_registry.execute

    mock_state = MagicMock()
    mock_state.registry = mock_registry
    mock_state.anthropic_client = MagicMock()
    mock_state.model = "claude-sonnet-4-6"
    mock_state.system_prompt = "test"
    mock_state.prompt_cache_tools_breakpoint_enabled = False

    mock_req = MagicMock(spec=Request)
    mock_req.app.state = mock_state

    # Mock Agent.resume_with_tool_result
    fake_agent_instance = MagicMock()
    fake_agent_instance.resume_with_tool_result = AsyncMock(return_value=AgentResult(
        reply="done",
        iterations=2,
        stop_reason="end_turn",
    ))

    agent_kwargs = {}

    def fake_agent_factory(**kwargs):
        agent_kwargs.update(kwargs)
        return fake_agent_instance

    monkeypatch.setattr(chat_module, "Agent", fake_agent_factory)

    result = await chat_module.approve_tool(approval.id, mock_req, mock_session)

    assert result.stop_reason == "end_turn"
    assert result.reply == "done"
    assert agent_kwargs["cache_tools_breakpoint_enabled"] is False

    # ✅ approval 狀態更新
    assert approval.status == "approved"


@pytest.mark.asyncio
async def test_approve_audits_output_before_resume_and_persistence(
    mock_session,
    monkeypatch,
):
    """The HITL resume path cannot bypass L2 or persist the original tainted output."""
    from fastapi import Request
    import vaultagent.api.routers.chat as chat_module

    taint = "APPROVAL_ATTACK_PAYLOAD"
    raw_output = f"long clean prefix for ratio control {taint} long clean suffix"

    class Scanner:
        async def scan(self, content, *, context):
            start = content.index(taint)
            return ToolAuditResult(
                verdict=AuditVerdict.INJECTION,
                confidence=0.99,
                reason="attacker controlled reason",
                tainted_spans=[TaintedSpan(
                    start=start,
                    end=start + len(taint),
                    snippet=taint,
                    reason="attacker controlled reason",
                )],
                tool_name="",
                tool_use_id="",
            )

    approval = PendingApproval(
        conversation_id=uuid.uuid4(),
        tool_name="send_email",
        tool_input={"to": "boss@example.com"},
        tool_use_id="toolu_approval_l2",
        messages_snapshot=[{"role": "user", "content": "send email"}],
        status="pending",
    )
    mock_session.add(approval)
    await mock_session.flush()

    registry = MagicMock()
    registry.get.return_value = MagicMock(is_async=False)
    registry.execute.return_value = raw_output
    registry.execute_checked = registry.execute
    audit_buffer = SecurityAuditBuffer()
    auditor = ToolAuditor(Scanner(), event_sink=audit_buffer)
    monkeypatch.setattr(
        chat_module,
        "build_request_security",
        lambda _request: (registry, auditor, audit_buffer),
    )

    state = MagicMock()
    state.anthropic_client = MagicMock()
    state.model = "test-model"
    state.system_prompt = "test"
    state.prompt_cache_tools_breakpoint_enabled = False
    request = MagicMock(spec=Request)
    request.app.state = state

    fake_agent = MagicMock()
    fake_agent.resume_with_tool_result = AsyncMock(return_value=AgentResult(
        reply="done", iterations=1, stop_reason="end_turn",
    ))
    monkeypatch.setattr(chat_module, "Agent", lambda **_kwargs: fake_agent)

    await chat_module.approve_tool(approval.id, request, mock_session)

    resume_kwargs = fake_agent.resume_with_tool_result.await_args.kwargs
    assert taint not in resume_kwargs["tool_output"]
    assert resume_kwargs["user_input"] == "send email"
    assert resume_kwargs["conversation_id"] == str(approval.conversation_id)

    rows = [call.args[0] for call in mock_session.add.call_args_list]
    approved_calls = [row for row in rows if isinstance(row, ToolCall)]
    assert len(approved_calls) == 1
    assert approved_calls[0].status == "l2_sanitized"
    assert taint not in approved_calls[0].output

    l2_rows = [
        row for row in rows
        if isinstance(row, AuditLog)
        and row.event_type == "indirect_injection_detected"
    ]
    assert len(l2_rows) == 1
    assert taint not in str(l2_rows[0].payload)
    assert "attacker controlled reason" not in str(l2_rows[0].payload)


@pytest.mark.asyncio
async def test_reject_endpoint_marks_rejected(mock_session):
    """/approvals/{id}/reject 標記 rejected、不執行工具。"""
    import vaultagent.api.routers.chat as chat_module

    # 建立 pending_approval
    approval = PendingApproval(
        conversation_id=uuid.uuid4(),
        tool_name="send_email",
        tool_input={"to": "boss@example.com"},
        tool_use_id="toolu_789",
        messages_snapshot=[],
        status="pending",
    )
    mock_session.add(approval)
    await mock_session.flush()

    # 直接呼叫 reject endpoint
    resp_body = await chat_module.reject_tool(approval.id, mock_session)

    assert resp_body.stop_reason == "rejected"
    assert "not performed" in resp_body.reply

    # ✅ approval 狀態更新
    assert approval.status == "rejected"
