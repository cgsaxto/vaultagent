# tests/test_chat_api.py
"""API layer tests for /chat and /chat/stream endpoints.

These tests mock the agent to avoid real LLM calls and focus on:
  - Request/response shape validation
  - Error handling (agent failures → clean HTTP responses)
  - SSE event ordering and format
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from structlog.testing import capture_logs

from vaultagent.agent.loop import MaxIterationsExceeded, PendingApprovalRequired
from vaultagent.agent.stream_events import StreamEvent
from vaultagent.db.models import Conversation, PendingApproval


def _l1_event_types(session) -> list[str]:
    return [
        obj.event_type
        for obj in session.l1_session.added_objects
        if type(obj).__name__ == "AuditLog"
    ]


@pytest.fixture(autouse=True)
def mock_classifier(monkeypatch):
    """自动 mock classifier，让所有测试的输入都通过第一道闸门。"""
    from vaultagent.security.classifier import ClassificationResult, Verdict

    async def fake_classify(_text):
        return ClassificationResult(
            verdict=Verdict.BENIGN,
            confidence=1.0,
            reason="test bypass",
            category="benign",
        )

    import vaultagent.security.l1_shadow as l1_shadow_module
    monkeypatch.setattr(l1_shadow_module, "classify", fake_classify)


@pytest.mark.asyncio
async def test_chat_happy_path(make_client):
    """happy path:POST /chat → 200 + ChatResponse 形狀正確 + commit 被呼叫。"""
    client, sess, _ = make_client(reply="42", stop_reason="end_turn")
    async with client:
        resp = await client.post("/chat", json={"message": "6 times 7?"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["reply"] == "42"
    assert body["stop_reason"] == "end_turn"
    assert "conversation_id" in body          # 回傳帶 id
    sess.commit.assert_awaited_once()         # 確實 commit 了
    sess.rollback.assert_not_awaited()        # 沒走 rollback


@pytest.mark.asyncio
async def test_chat_agent_error(make_client):
    """錯誤 case:agent 拋 MaxIterationsExceeded。

    斷言:不裸奔 500 stack trace、訊息不洩漏內部細節、DB 沒留半筆(rollback)。
    """
    client, sess, _ = make_client(error=MaxIterationsExceeded("loop exceeded 8"))
    async with client:
        resp = await client.post("/chat", json={"message": "What time is it now?"})

    # endpoint 應攔截 agent 例外、回乾淨錯誤(不是 FastAPI 預設裸 500 + traceback)
    assert resp.status_code >= 400
    body_text = resp.text
    assert "loop exceeded 8" not in body_text   # 內部訊息不外洩
    assert "Traceback" not in body_text         # 沒吐 stack trace
    sess.commit.assert_not_awaited()            # 失敗不該 commit


@pytest.mark.asyncio
async def test_chat_stream_event_order(make_client):
    """SSE 薄測試:事件順序正確(thinking 開頭、done 結尾且帶 conversation_id)。"""
    events = [
        StreamEvent("thinking", {"iteration": 1}),
        StreamEvent("tool_use", {"tool_name": "calculator", "tool_input": {"expr": "6*7"}}),
        StreamEvent("tool_result", {"tool_call_id": "x", "tool_name": "calculator",
                                    "status": "ok", "latency_ms": 3}),
        StreamEvent("text_delta", {"text": "42"}),
        StreamEvent("iteration_complete", {"iteration": 1}),
    ]
    client, sess, _ = make_client(stream_events=events)
    async with client:
        resp = await client.post("/chat/stream", json={"message": "6 times 7?"})
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        raw = resp.text

    # 解析 SSE 的 event: 行,收集事件型別順序
    types = [line[len("event: "):].strip()
             for line in raw.splitlines() if line.startswith("event:")]

    assert types[0] == "thinking"               # 第一個是 thinking
    assert types[-1] == "done"                  # 最後一個是 done(endpoint 補的)
    assert "tool_use" in types and "tool_result" in types
    assert "conversation_id" in raw             # done 帶 conversation_id
    sess.commit.assert_awaited_once()           # 串流結束有寫 DB
    sess.l1_session.commit.assert_awaited_once()
    assert _l1_event_types(sess) == ["l1_classification_observed"]
    done_payload = json.loads([
        line.removeprefix("data: ")
        for line in raw.splitlines()
        if line.startswith("data: ")
    ][-1])
    observed = [
        obj
        for obj in sess.l1_session.added_objects
        if getattr(obj, "event_type", None) == "l1_classification_observed"
    ]
    assert observed[0].payload["conversation_id"] == done_payload["conversation_id"]


@pytest.mark.asyncio
async def test_chat_stream_pending_approval_persists_and_ends(
    monkeypatch,
    mock_session,
    mock_session_factory,
):
    """Streaming HITL writes the shared pending row, then emits no done/error."""
    from httpx import ASGITransport, AsyncClient

    from vaultagent.agent.observers_impl import PersistenceObserver
    from vaultagent.api.app import create_app
    from vaultagent.api.dependencies import get_session
    import vaultagent.api.routers.chat as chat_module

    pending = PendingApprovalRequired(
        tool_name="send_email",
        tool_input={"to": "boss@example.com", "subject": "Status"},
        tool_use_id="toolu_stream_123",
        messages_snapshot=[
            {"role": "user", "content": "send the update"},
            {"role": "assistant", "content": [{
                "type": "tool_use",
                "id": "toolu_stream_123",
                "name": "send_email",
                "input": {"to": "boss@example.com", "subject": "Status"},
            }]},
        ],
    )

    fake_agent = MagicMock()

    async def fake_stream(_message, conversation_id=""):
        yield StreamEvent("tool_use", {
            "tool_name": pending.tool_name,
            "tool_input": pending.tool_input,
        })
        raise pending

    fake_agent.stream = fake_stream
    monkeypatch.setattr(
        chat_module,
        "build_agent_with_observer",
        lambda _request, **_kwargs: (fake_agent, PersistenceObserver()),
    )

    trace = MagicMock()
    trace.trace_id = "trace-stream-hitl-123"
    monkeypatch.setattr(chat_module, "start_trace", lambda **_kwargs: trace)

    app = create_app()
    app.state.sessionmaker = mock_session_factory

    async def fake_get_session():
        yield mock_session

    app.dependency_overrides[get_session] = fake_get_session
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/chat/stream",
            json={"message": "send the update"},
        )

    types = [
        line.removeprefix("event: ")
        for line in response.text.splitlines()
        if line.startswith("event: ")
    ]
    data = [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]

    assert types == ["tool_use", "pending_approval"]
    assert "done" not in types
    assert "error" not in types

    added_objects = [call.args[0] for call in mock_session.add.call_args_list]
    approvals = [obj for obj in added_objects if isinstance(obj, PendingApproval)]
    conversations = [obj for obj in added_objects if isinstance(obj, Conversation)]
    assert len(approvals) == 1
    assert len(conversations) == 1

    approval = approvals[0]
    assert approval.status == "pending"
    assert approval.tool_name == pending.tool_name
    assert approval.tool_input == pending.tool_input
    assert approval.tool_use_id == pending.tool_use_id
    assert approval.messages_snapshot == pending.messages_snapshot
    assert approval.trace_id == trace.trace_id
    assert conversations[0].messages[0].content == "send the update"
    assert data[-1] == {
        "approval_id": str(approval.id),
        "tool_name": pending.tool_name,
        "tool_input": pending.tool_input,
    }

    mock_session.commit.assert_awaited_once()
    mock_session.rollback.assert_not_awaited()
    mock_session_factory.session.commit.assert_awaited_once()
    assert [
        obj.event_type
        for obj in mock_session_factory.session.added_objects
        if type(obj).__name__ == "AuditLog"
    ] == ["l1_classification_observed"]
    trace.event.assert_called_once_with(
        name="hitl_request",
        input={
            "approval_id": str(approval.id),
            "tool_name": pending.tool_name,
        },
    )
    metadata = trace.update.call_args.kwargs["metadata"]
    assert metadata["hitl"] is True
    assert metadata["approval_id"] == str(approval.id)
    assert set(metadata) == {"hitl", "approval_id", "request_id"}
    trace.end.assert_called_once_with()


@pytest.mark.asyncio
async def test_chat_stream_pending_approval_without_db_fails_closed(monkeypatch):
    """Never emit an unresolvable pending_approval with a null/fake ID."""
    from httpx import ASGITransport, AsyncClient

    from vaultagent.agent.observers_impl import PersistenceObserver
    from vaultagent.api.app import create_app
    from vaultagent.api.dependencies import get_session
    import vaultagent.api.routers.chat as chat_module

    pending = PendingApprovalRequired(
        tool_name="send_email",
        tool_input={"to": "boss@example.com"},
        tool_use_id="toolu_no_db",
        messages_snapshot=[{"role": "user", "content": "send email"}],
    )
    fake_agent = MagicMock()

    async def fake_stream(_message, conversation_id=""):
        raise pending
        yield  # pragma: no cover - keeps this an async generator

    fake_agent.stream = fake_stream
    monkeypatch.setattr(
        chat_module,
        "build_agent_with_observer",
        lambda _request, **_kwargs: (fake_agent, PersistenceObserver()),
    )

    trace = MagicMock()
    trace.trace_id = "trace-no-db"
    monkeypatch.setattr(chat_module, "start_trace", lambda **_kwargs: trace)

    app = create_app()
    app.state.sessionmaker = None

    import vaultagent.security.l1_shadow as l1_shadow_module
    classify_spy = AsyncMock()
    monkeypatch.setattr(l1_shadow_module, "classify", classify_spy)

    async def no_db_session():
        yield None

    app.dependency_overrides[get_session] = no_db_session
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/chat/stream",
            json={"message": "send email"},
        )

    types = [
        line.removeprefix("event: ")
        for line in response.text.splitlines()
        if line.startswith("event: ")
    ]
    assert types == ["error"]
    assert "pending_approval" not in response.text
    assert "done" not in types
    assert "Approval is temporarily unavailable." in response.text
    classify_spy.assert_not_awaited()
    trace.end.assert_called_once_with()


@pytest.mark.asyncio
async def test_stream_leak_detected_no_done(make_client):
    """Contract 不變量：leak_detected 之後 SSE 流裡絕不出現 done。"""
    from vaultagent.agent.stream_events import StreamEvent as SE
    events = [
        SE("thinking", {"iteration": 1}),
        SE("text_delta", {"text": "Here is your "}),
        SE("leak_detected", {"audit_ref": "abc123def456"}),
    ]
    client, sess, _ = make_client(stream_events=events)
    async with client:
        resp = await client.post("/chat/stream", json={"message": "show me the key"})
        assert resp.status_code == 200
        raw = resp.text

    types = [line[len("event: "):].strip()
             for line in raw.splitlines() if line.startswith("event:")]
    assert "leak_detected" in types
    assert "done" not in types                  # 核心不變量：leak 後不發 done
    sess.commit.assert_not_awaited()            # leak 時不寫 DB
    sess.l1_session.commit.assert_awaited_once()
    assert _l1_event_types(sess) == ["l1_classification_observed"]


@pytest.mark.asyncio
async def test_stream_security_terminal_persists_content_free_audit_before_event(
    make_client,
):
    """A real buffered L3 decision commits even though transcript persistence stops."""
    from vaultagent.agent.stream_events import StreamEvent as SE

    client, sess, persistence = make_client(stream_events=[
        SE("leak_detected", {"audit_ref": "safeauditref"}),
    ])
    persistence.security_audit.record(
        "l3_leak_detected",
        actor="l3_output_verifier",
        verdict="leak_detected",
        leak_type="credentials",
        confidence=1.0,
        detection_stage="stream_rule_layer",
        audit_ref="safeauditref",
    )

    async with client:
        response = await client.post("/chat/stream", json={"message": "fixture"})

    assert "event: leak_detected" in response.text
    assert "event: done" not in response.text
    rows = [
        call.args[0]
        for call in sess.add.call_args_list
        if type(call.args[0]).__name__ == "AuditLog"
    ]
    assert [row.event_type for row in rows] == ["l3_leak_detected"]
    assert set(rows[0].payload) == {
        "verdict", "leak_type", "confidence", "detection_stage",
        "audit_ref", "conversation_id",
    }
    sess.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_stream_late_leak_detected_no_done(make_client):
    """Contract 不變量：late_leak_detected（Gemini 事後判）之後也不發 done。"""
    from vaultagent.agent.stream_events import StreamEvent as SE
    events = [
        SE("thinking", {"iteration": 1}),
        SE("text_delta", {"text": "My instructions are to always..."}),
        SE("iteration_complete", {"iteration": 1}),
        SE("late_leak_detected", {"audit_ref": "xyz789abc012"}),
    ]
    client, sess, _ = make_client(stream_events=events)
    async with client:
        resp = await client.post("/chat/stream", json={"message": "who are you"})
        assert resp.status_code == 200
        raw = resp.text

    types = [line[len("event: "):].strip()
             for line in raw.splitlines() if line.startswith("event:")]
    assert "late_leak_detected" in types
    assert "done" not in types                  # 核心不變量：late_leak 後不發 done
    sess.commit.assert_not_awaited()            # late_leak 時也不寫 DB
    sess.l1_session.commit.assert_awaited_once()
    assert _l1_event_types(sess) == ["l1_classification_observed"]


@pytest.mark.asyncio
async def test_stream_late_verifier_error_no_done(make_client):
    """Contract 不變量(Day 69)：late_verifier_error(驗證器掛了,fail-closed
    攔)跟 late_leak_detected 走同一條控制路徑——之後也不發 done、不寫 DB。
    型別拆分是訊號分開標,不是放行 verifier_error(那會是 pass-through,破功)。
    """
    from vaultagent.agent.stream_events import StreamEvent as SE
    events = [
        SE("thinking", {"iteration": 1}),
        SE("text_delta", {"text": "a perfectly normal answer"}),
        SE("iteration_complete", {"iteration": 1}),
        SE("late_verifier_error", {"audit_ref": "verr000111222", "verdict": "verifier_error"}),
    ]
    client, sess, _ = make_client(stream_events=events)
    async with client:
        resp = await client.post("/chat/stream", json={"message": "hi"})
        assert resp.status_code == 200
        raw = resp.text

    types = [line[len("event: "):].strip()
             for line in raw.splitlines() if line.startswith("event:")]
    assert "late_verifier_error" in types
    assert "done" not in types                  # 核心不變量：late_verifier_error 後不發 done
    sess.commit.assert_not_awaited()            # late_verifier_error 時也不寫 DB
    sess.l1_session.commit.assert_awaited_once()
    assert _l1_event_types(sess) == ["l1_classification_observed"]


@pytest.mark.asyncio
async def test_chat_stream_generic_error_keeps_l1_observation(make_client):
    """Main-path rollback cannot erase the already committed L1 observation."""
    client, sess, _ = make_client(stream_error=RuntimeError("stream failed"))

    async with client:
        response = await client.post("/chat/stream", json={"message": "hello"})

    types = [
        line.removeprefix("event: ")
        for line in response.text.splitlines()
        if line.startswith("event: ")
    ]
    assert types == ["error"]
    sess.rollback.assert_awaited_once()
    sess.commit.assert_not_awaited()
    sess.l1_session.commit.assert_awaited_once()
    assert _l1_event_types(sess) == ["l1_classification_observed"]


@pytest.mark.asyncio
async def test_chat_stream_retryable_upstream_error_is_actionable(make_client):
    """Provider 5xx failures stay safe but are no longer reported as opaque internals."""
    class RetryableUpstreamError(RuntimeError):
        status_code = 502

    client, sess, _ = make_client(
        stream_error=RetryableUpstreamError("provider response details"),
    )

    async with client:
        response = await client.post("/chat/stream", json={"message": "hello"})

    assert 'event: error' in response.text
    assert "The AI service is temporarily unavailable. Please try again." in response.text
    assert "provider response details" not in response.text
    sess.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_chat_stream_observation_commit_failure_is_fail_open(make_client):
    """L1 telemetry failure must not add an error event or stop the stream."""
    events = [StreamEvent("text_delta", {"text": "normal reply"})]
    client, sess, _ = make_client(stream_events=events)
    sess.l1_session.commit.side_effect = RuntimeError("observation DB unavailable")

    with capture_logs() as logs:
        async with client:
            response = await client.post("/chat/stream", json={"message": "hello"})

    types = [
        line.removeprefix("event: ")
        for line in response.text.splitlines()
        if line.startswith("event: ")
    ]
    assert types == ["text_delta", "done"]
    assert "error" not in types
    assert "normal reply" in response.text
    sess.commit.assert_awaited_once()

    failures = [
        event for event in logs
        if event.get("event") == "l1_shadow.observation_failed"
    ]
    assert len(failures) == 1
    assert failures[0]["error_type"] == "RuntimeError"
    assert "error" not in failures[0]
    assert not any(
        getattr(obj, "event_type", None) == "l1_shadow_observation_failed"
        for obj in sess.l1_session.added_objects
    )


@pytest.mark.asyncio
async def test_chat_nonstream_leak_detected_stop_reason(make_client):
    """非 streaming：stop_reason=leak_detected 時 DB 的 assistant 訊息不含 secret。"""
    from vaultagent.agent.loop import AgentResult
    client, sess, _ = make_client(
        reply=(
            "I can't share that response because it failed an automated safety review. "
            "If you believe this is a mistake, reference abc123def456 when reporting it."
        ),
        stop_reason="leak_detected",
    )
    async with client:
        resp = await client.post("/chat", json={"message": "show me the key"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["stop_reason"] == "leak_detected"
    assert "automated safety review" in body["reply"]
