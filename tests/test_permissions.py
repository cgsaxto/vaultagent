"""Day 23: Permission enforcement tests.

验收清单：
1. 权限不足时工具被阻挡（返回 is_error=True tool_result）
2. 被阻挡的工具 handler 没有执行（spy 验证）
3. ToolCallEvent.status == "denied"
4. API endpoint 写入 audit_log（event_type="tool_call_denied"）
"""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock, AsyncMock

from vaultagent.agent.loop import Agent
from vaultagent.agent.observers import ToolObserver, ToolCallEvent
from vaultagent.security.permissions import Scope, Session
from vaultagent.tools.registry import Tool, ToolRegistry
from tests.conftest import make_tool_use_response, make_text_response

pytestmark = pytest.mark.security


# ---------- 单元测试：Agent loop 层面的 enforcement ----------

class TestPermissionEnforcement:
    """单元测试：验证 agent loop 正确执行权限检查。"""

    async def test_tool_blocked_when_scope_missing(self, mock_client):
        """权限不足时：
        - 工具 handler 不执行
        - 返回 is_error=True 的 tool_result
        - ToolCallEvent.status == "denied"
        """
        # 建一个需要 SENSITIVE scope 的工具，带 spy handler
        spy_handler = MagicMock(return_value="SHOULD NOT SEE THIS")
        registry = ToolRegistry()
        registry.register(Tool(
            name="sensitive_op",
            description="Needs SENSITIVE scope",
            input_schema={"type": "object", "properties": {}, "required": []},
            handler=spy_handler,
            scopes=frozenset({Scope.SENSITIVE}),
        ))

        # 建一个 observer 收集事件
        events: list[ToolCallEvent] = []
        class SpyObserver(ToolObserver):
            def on_tool_call(self, event: ToolCallEvent) -> None:
                events.append(event)

        # 建 agent：session 只有 READ_LOCAL，没有 SENSITIVE
        session = Session(scopes=frozenset({Scope.READ_LOCAL}))
        agent = Agent(
            client=mock_client,
            model="claude-sonnet-4-6",
            system_prompt="test",
            tools=registry,
            capabilities=session,
            observers=[SpyObserver()],
        )

        # Mock LLM：第一轮要求 tool_use，第二轮 end_turn
        mock_client.messages.create.side_effect = [
            make_tool_use_response([("toolu_1", "sensitive_op", {})]),
            make_text_response("ok I see the tool was blocked"),
        ]

        result = await agent.run("do sensitive thing")

        # ✅ 1. handler 没被执行
        spy_handler.assert_not_called()

        # ✅ 2. agent 收到 is_error=True 的 tool_result（看 messages 第二次呼叫）
        second_call_messages = mock_client.messages.create.call_args_list[1].kwargs["messages"]
        tool_result_msg = second_call_messages[-2]  # 倒数第二个是 tool_result user message
        assert tool_result_msg["role"] == "user"
        tool_result = tool_result_msg["content"][0]
        assert tool_result["type"] == "tool_result"
        assert tool_result["is_error"] is True
        assert "permission denied" in tool_result["content"]
        assert "sensitive" in tool_result["content"].lower()

        # ✅ 3. ToolCallEvent.status == "denied"
        assert len(events) == 1
        event = events[0]
        assert event.status == "denied"
        assert event.tool_name == "sensitive_op"
        assert "permission denied" in event.output

    async def test_tool_executes_when_scope_granted(self, mock_client):
        """权限充足时：工具正常执行。"""
        spy_handler = MagicMock(return_value="executed")
        registry = ToolRegistry()
        registry.register(Tool(
            name="safe_op",
            description="Needs READ_LOCAL",
            input_schema={"type": "object", "properties": {}, "required": []},
            handler=spy_handler,
            scopes=frozenset({Scope.READ_LOCAL}),
        ))

        # session 有 READ_LOCAL
        session = Session(scopes=frozenset({Scope.READ_LOCAL}))

        events: list[ToolCallEvent] = []
        class SpyObserver(ToolObserver):
            def on_tool_call(self, event: ToolCallEvent) -> None:
                events.append(event)

        agent = Agent(
            client=mock_client,
            model="claude-sonnet-4-6",
            system_prompt="test",
            tools=registry,
            capabilities=session,
            observers=[SpyObserver()],
        )

        mock_client.messages.create.side_effect = [
            make_tool_use_response([("toolu_1", "safe_op", {})]),
            make_text_response("done"),
        ]

        await agent.run("do safe thing")

        # ✅ handler 被执行了
        spy_handler.assert_called_once()

        # ✅ status == "ok"
        assert len(events) == 1
        assert events[0].status == "ok"
        assert events[0].output == "executed"


# ---------- 集成测试：API endpoint + audit_log 落盘 ----------

@pytest.mark.asyncio
async def test_denied_tool_writes_audit_log(
    mock_session,
    mock_session_factory,
    monkeypatch,
):
    """集成测试：/chat 调用被阻挡的工具时，audit_log 正确落盘。"""
    from vaultagent.agent.observers_impl import PersistenceObserver
    from vaultagent.agent.observers import ToolCallEvent
    from vaultagent.db.models import AuditLog
    from vaultagent.security.classifier import ClassificationResult, Verdict
    from vaultagent.api.app import create_app
    from vaultagent.api.dependencies import get_session
    from httpx import ASGITransport, AsyncClient
    import uuid

    # Mock classifier：让输入通过
    async def fake_classify(_text):
        return ClassificationResult(
            verdict=Verdict.BENIGN,
            confidence=1.0,
            reason="test bypass",
            category="benign",
        )

    import vaultagent.api.routers.chat as chat_module
    import vaultagent.security.l1_shadow as l1_shadow_module
    monkeypatch.setattr(l1_shadow_module, "classify", fake_classify)

    # 构造一个 denied 事件（模拟 agent loop 发出的）
    denied_event = ToolCallEvent(
        id=uuid.uuid4(),
        message_id=None,
        tool_name="mark_sensitive_demo",
        tool_input={},
        output="permission denied: tool 'mark_sensitive_demo' requires scopes ['sensitive']",
        status="denied",
        latency_ms=0,
    )

    # 让 persistence observer 收到这个事件
    def _build(_req, **kwargs):
        from vaultagent.agent.loop import AgentResult
        persistence = PersistenceObserver()
        persistence.on_tool_call(denied_event)  # 手动塞进去

        fake_agent = MagicMock()
        fake_agent.run = AsyncMock(return_value=AgentResult(
            reply="I cannot do that",
            iterations=1,
            stop_reason="end_turn",
        ))
        return fake_agent, persistence

    monkeypatch.setattr(chat_module, "build_agent_with_observer", _build)

    # 创建 app 和 client
    app = create_app()
    app.state.sessionmaker = mock_session_factory
    async def fake_get_session():
        yield mock_session
    app.dependency_overrides[get_session] = fake_get_session

    transport = ASGITransport(app=app)
    client = AsyncClient(transport=transport, base_url="http://test")

    # 收集所有 add() 的对象
    added_objects = []
    original_add = mock_session.add
    def spy_add(obj):
        added_objects.append(obj)
        return original_add(obj)
    mock_session.add = MagicMock(side_effect=spy_add)

    async with client:
        resp = await client.post("/chat", json={"message": "do sensitive thing"})

    assert resp.status_code == 200

    # ✅ 4. audit_log 有写入
    audit_logs = [obj for obj in added_objects if isinstance(obj, AuditLog)]
    denied_logs = [log for log in audit_logs if log.event_type == "tool_call_denied"]

    assert len(denied_logs) == 1, f"Expected 1 denied log, got {len(denied_logs)}. All audit logs: {[log.event_type for log in audit_logs]}"
    log = denied_logs[0]
    assert log.event_type == "tool_call_denied"
    assert log.actor == "permission_enforcer"
    assert log.payload["tool_name"] == "mark_sensitive_demo"
    assert "permission denied" in log.payload["reason"]
    assert "sensitive" in log.payload["reason"].lower()
