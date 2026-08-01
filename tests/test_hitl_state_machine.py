"""Day 45: HITL fence state machine tests.

驗證重點：
1. fence 防止 duplicate execute（approve→in_progress 後，重試被 guard 攔截，execute 最多一次）
2. resume 失敗 → failed + reviewed_by=system:resume_failed + 502
3. execute 失敗 → failed + terminal（不可重試）+ 502/500
4. reject on in_progress → 409，status 不變
5. in_progress lazy timeout → failed with reviewed_by=system:inflight_timeout，從 fenced_at 算
6. pending lazy expire（Day 41）不受影響
7. guard matrix：failed/approved/rejected/expired 全都拒絕 approve 和 reject
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import Request
from fastapi.exceptions import HTTPException

from vaultagent.agent.loop import AgentError, AgentResult
from vaultagent.db.models import PendingApproval
from vaultagent.hitl.expiry import ApprovalState

import vaultagent.api.routers.chat as chat_module

pytestmark = pytest.mark.security


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_approval(
    status: str = "pending",
    fenced_at: datetime | None = None,
    created_at: datetime | None = None,
) -> PendingApproval:
    a = PendingApproval(
        conversation_id=uuid.uuid4(),
        tool_name="send_email",
        tool_input={"to": "boss@example.com"},
        tool_use_id="toolu_test",
        messages_snapshot=[{"role": "user", "content": "send email"}],
        status=status,
    )
    a.id = uuid.uuid4()
    a.created_at = created_at or datetime.now(timezone.utc) - timedelta(seconds=10)
    a.reviewed_at = None
    a.reviewed_by = None
    a.fenced_at = fenced_at
    a.trace_id = None
    return a


def _make_mock_session(approval: PendingApproval) -> MagicMock:
    session = MagicMock()
    session.get = AsyncMock(return_value=approval)
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    result_mock = MagicMock()
    result_mock.scalar_one.return_value = MagicMock(
        messages=MagicMock(append=MagicMock())
    )
    session.execute = AsyncMock(return_value=result_mock)
    return session


def _make_mock_request(execute_side_effect=None, execute_return="email sent") -> MagicMock:
    mock_tool = MagicMock()
    mock_tool.is_async = False

    mock_registry = MagicMock()
    mock_registry.get.return_value = mock_tool
    if execute_side_effect is not None:
        mock_registry.execute.side_effect = execute_side_effect
    else:
        mock_registry.execute.return_value = execute_return
    mock_registry.execute_checked = mock_registry.execute

    mock_state = MagicMock()
    mock_state.registry = mock_registry
    mock_state.anthropic_client = MagicMock()
    mock_state.model = "claude-sonnet-4-6"
    mock_state.system_prompt = "test"

    mock_req = MagicMock(spec=Request)
    mock_req.app.state = mock_state
    return mock_req


# ── Tests ─────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_fence_in_progress_guard_blocks_second_approve():
    """in_progress approval → approve 回 409，execute 不被呼叫。"""
    actual_now = datetime.now(timezone.utc)
    approval = _make_approval(
        status="in_progress",
        fenced_at=actual_now - timedelta(seconds=5),  # 剛 fence，在 inflight TTL 內
    )
    session = _make_mock_session(approval)
    req = _make_mock_request()

    with pytest.raises(HTTPException) as exc_info:
        await chat_module.approve_tool(approval.id, req, session)

    assert exc_info.value.status_code == 409
    # execute 沒有被呼叫
    req.app.state.registry.execute.assert_not_called()


@pytest.mark.asyncio
async def test_fence_execute_called_at_most_once_via_failed_terminal(monkeypatch):
    """fence 核心保證：execute 失敗後 approval 變 failed（terminal），重試被擋，execute 只呼叫一次。"""
    approval = _make_approval(status="pending")
    session = _make_mock_session(approval)
    req = _make_mock_request(execute_side_effect=AgentError("tool exploded"))

    monkeypatch.setattr(chat_module, "Agent", lambda **kwargs: MagicMock())

    # 第一次 approve：execute 拋 AgentError → failed + 502
    with pytest.raises(HTTPException) as exc1:
        await chat_module.approve_tool(approval.id, req, session)
    assert exc1.value.status_code == 502
    assert approval.status == ApprovalState.FAILED.value
    assert approval.reviewed_by == "system:resume_failed"

    execute_count_after_first = req.app.state.registry.execute.call_count
    assert execute_count_after_first == 1

    # 第二次 approve（重試）：guard 看到 failed → 409，execute 不再呼叫
    with pytest.raises(HTTPException) as exc2:
        await chat_module.approve_tool(approval.id, req, session)
    assert exc2.value.status_code == 409
    assert req.app.state.registry.execute.call_count == 1  # 仍是 1，沒再叫


@pytest.mark.asyncio
async def test_resume_failure_agent_error_returns_502_and_marks_failed(monkeypatch):
    """execute 成功、resume 拋 AgentError → status=failed, reviewed_by=system:resume_failed, 502。"""
    approval = _make_approval(status="pending")
    session = _make_mock_session(approval)
    req = _make_mock_request(execute_return="email sent")

    fake_agent = MagicMock()
    fake_agent.resume_with_tool_result = AsyncMock(
        side_effect=AgentError("LLM unavailable")
    )
    monkeypatch.setattr(chat_module, "Agent", lambda **kwargs: fake_agent)

    with pytest.raises(HTTPException) as exc_info:
        await chat_module.approve_tool(approval.id, req, session)

    assert exc_info.value.status_code == 502
    assert approval.status == ApprovalState.FAILED.value
    assert approval.reviewed_by == "system:resume_failed"
    assert approval.reviewed_at is not None


@pytest.mark.asyncio
async def test_execute_failure_non_agent_error_returns_500_and_marks_failed(monkeypatch):
    """execute 拋非 AgentError（如 RuntimeError）→ status=failed + 500。"""
    approval = _make_approval(status="pending")
    session = _make_mock_session(approval)
    req = _make_mock_request(execute_side_effect=RuntimeError("unexpected crash"))

    monkeypatch.setattr(chat_module, "Agent", lambda **kwargs: MagicMock())

    with pytest.raises(HTTPException) as exc_info:
        await chat_module.approve_tool(approval.id, req, session)

    assert exc_info.value.status_code == 500
    assert approval.status == ApprovalState.FAILED.value
    assert approval.reviewed_by == "system:resume_failed"


@pytest.mark.asyncio
async def test_reject_on_in_progress_returns_409_status_unchanged():
    """reject 一個 in_progress approval → 409 Conflict，status 保持 in_progress。"""
    actual_now = datetime.now(timezone.utc)
    approval = _make_approval(
        status="in_progress",
        fenced_at=actual_now - timedelta(seconds=5),
    )
    session = _make_mock_session(approval)

    with pytest.raises(HTTPException) as exc_info:
        await chat_module.reject_tool(approval.id, session)

    assert exc_info.value.status_code == 409
    assert "cannot be rejected" in exc_info.value.detail
    assert approval.status == ApprovalState.IN_PROGRESS.value  # 沒被改掉


@pytest.mark.asyncio
async def test_happy_path_pending_to_approved(monkeypatch):
    """happy path：pending → in_progress（fence commit）→ approved + 200。"""
    approval = _make_approval(status="pending")
    session = _make_mock_session(approval)
    req = _make_mock_request(execute_return="email sent")

    fake_agent = MagicMock()
    fake_agent.resume_with_tool_result = AsyncMock(return_value=AgentResult(
        reply="done", iterations=1, stop_reason="end_turn",
    ))
    monkeypatch.setattr(chat_module, "Agent", lambda **kwargs: fake_agent)

    result = await chat_module.approve_tool(approval.id, req, session)

    assert result.stop_reason == "end_turn"
    assert result.reply == "done"
    assert approval.status == ApprovalState.APPROVED.value
    assert approval.fenced_at is not None  # fence timestamp 已寫入
    # commit 至少被呼叫兩次：1 fence commit + 1 approved commit
    assert session.commit.await_count >= 2


@pytest.mark.asyncio
async def test_inflight_timeout_lazy_settle_to_failed(monkeypatch):
    """in_progress 超過 inflight TTL → evaluate 回 FAILED，approve guard settle 後 409。"""
    monkeypatch.setenv("HITL_INFLIGHT_TTL_SECONDS", "10")  # TTL 縮短，讓 11s 前的 fence 超時
    actual_now = datetime.now(timezone.utc)
    approval = _make_approval(
        status="in_progress",
        fenced_at=actual_now - timedelta(seconds=11),  # 11s > TTL=10s
        created_at=actual_now - timedelta(seconds=9000),
    )
    session = _make_mock_session(approval)
    req = _make_mock_request()

    with pytest.raises(HTTPException) as exc_info:
        await chat_module.approve_tool(approval.id, req, session)

    assert exc_info.value.status_code == 409
    # lazy settle 寫回 failed + inflight_timeout
    assert approval.status == ApprovalState.FAILED.value
    assert approval.reviewed_by == "system:inflight_timeout"
    session.commit.assert_awaited()


@pytest.mark.asyncio
async def test_inflight_timeout_measured_from_fenced_at(monkeypatch):
    """核心保證：舊 created_at + 剛 fenced → 不誤判 inflight timeout。
    TTL=10s；created_at=9000s 前（若從 created_at 算早已超時）；fenced_at=3s 前（未超時）。
    """
    monkeypatch.setenv("HITL_INFLIGHT_TTL_SECONDS", "10")
    actual_now = datetime.now(timezone.utc)
    approval = _make_approval(
        status="in_progress",
        fenced_at=actual_now - timedelta(seconds=3),    # 3s < TTL=10s，未超時
        created_at=actual_now - timedelta(seconds=9000),  # 非常舊的 created_at
    )
    session = _make_mock_session(approval)
    req = _make_mock_request()

    with pytest.raises(HTTPException) as exc_info:
        await chat_module.approve_tool(approval.id, req, session)

    # 應回 409（in_progress 被 guard 攔），不是因為 inflight timeout settle
    assert exc_info.value.status_code == 409
    # 沒有被 settle 成 failed（仍是 in_progress）
    assert approval.status == ApprovalState.IN_PROGRESS.value


# ── Guard Matrix ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.parametrize("status,fenced_at", [
    ("failed", None),
    ("approved", None),
    ("rejected", None),
    ("expired", None),
])
async def test_approve_guard_rejects_all_terminal_states(status, fenced_at):
    """failed/approved/rejected/expired 全部拒絕 approve（不可重試）。"""
    approval = _make_approval(status=status, fenced_at=fenced_at)
    session = _make_mock_session(approval)
    req = _make_mock_request()

    with pytest.raises(HTTPException) as exc_info:
        await chat_module.approve_tool(approval.id, req, session)

    assert exc_info.value.status_code in (404, 409, 410)
    req.app.state.registry.execute.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("status,fenced_at", [
    ("failed", None),
    ("approved", None),
    ("rejected", None),
])
async def test_reject_guard_rejects_terminal_states(status, fenced_at):
    """failed/approved/rejected 全部拒絕 reject（終態不可操作）。"""
    approval = _make_approval(status=status, fenced_at=fenced_at)
    session = _make_mock_session(approval)

    with pytest.raises(HTTPException) as exc_info:
        await chat_module.reject_tool(approval.id, session)

    assert exc_info.value.status_code in (404, 409)
