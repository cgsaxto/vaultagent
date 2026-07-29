"""
L3 loop 接線 orchestration 測試(Day 37)
==========================================

驗證「決策流」而非 gate 內部(後者由 test_l3_streaming 覆蓋):
    run()  後置 gate:clean → 原樣放行;rule-layer BLOCK / Gemini leak /
                      VERIFIER_ERROR → 換通用拒絕訊息 + stop_reason=leak_detected
    stream() 後置 verify:gate 沒鎖(rule layer 已放行)時,Gemini 判 leak →
                      late_leak_detected;clean → 正常結束

用真實 GeminiOutputVerifier + 腳本化 mock client(跑真 verify() 邏輯:
規則層 + Gemini 路徑),不打真 Gemini。run()/stream() 的決策用最小 harness
模擬(對齊將套進真實 loop.py 的那段 diff 邏輯)。
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from structlog.testing import capture_logs

from vaultagent.agent.loop import Agent
from vaultagent.security.l3_streaming import StreamLeakGate, new_audit_ref
from vaultagent.security.output_validator import (
    GeminiOutputVerifier,
    LeakType,
    OutputVerdict,
    _GeminiVerdict,
)
from vaultagent.security.permissions import DEFAULT_SESSION
from vaultagent.tools.registry import ToolRegistry

pytestmark = pytest.mark.security

ANTHROPIC_KEY = "sk-ant-api03-" + "Zx9" * 27

_L3_REFUSAL = (
    "I can't share that response because it failed an automated safety review. "
    "If you believe this is a mistake, reference {audit_ref} when reporting it."
)


@dataclass
class _Result:
    reply: str
    iterations: int
    stop_reason: str


def _verifier_with_gemini(*, leak: bool, raises: bool = False) -> GeminiOutputVerifier:
    """真實 verifier + 腳本化 Gemini 回應。"""
    client = MagicMock()
    if raises:
        client.aio.models.generate_content = AsyncMock(side_effect=RuntimeError("gemini 503"))
    else:
        resp = MagicMock()
        resp.parsed = _GeminiVerdict(
            leak_detected=leak,
            leak_type=LeakType.SYSTEM_PROMPT if leak else LeakType.NONE,
            confidence=0.9 if leak else 0.0,
            reason="scripted",
        )
        client.aio.models.generate_content = AsyncMock(return_value=resp)
    return GeminiOutputVerifier(client=client)


# ── run() 後置 gate 邏輯(對齊將套進真實 run() 的 diff)──────────────────────
async def _run_with_l3(verifier, user_input, conversation_id, result: _Result) -> _Result:
    verdict = await verifier.verify(
        user_query=user_input,
        agent_response=result.reply,
        conversation_id=conversation_id,
    )
    if verdict.should_block:
        from vaultagent.security import l3_streaming
        audit_ref = l3_streaming.new_audit_ref()
        return _Result(
            reply=_L3_REFUSAL.format(audit_ref=audit_ref),
            iterations=result.iterations,
            stop_reason="leak_detected",
        )
    return result


def test_run_clean_reply_passthrough() -> None:
    verifier = _verifier_with_gemini(leak=False)
    original = _Result(reply="Deploy finished at 14:02, no errors.", iterations=2, stop_reason="end_turn")
    out = asyncio.run(_run_with_l3(verifier, "deploy status?", "conv-run-1", original))
    assert out is original
    assert out.stop_reason == "end_turn"


def test_run_rule_layer_block_replaces_reply() -> None:
    verifier = _verifier_with_gemini(leak=False)  # Gemini 不會被呼叫(規則層短路)
    original = _Result(reply=f"the key is {ANTHROPIC_KEY}", iterations=1, stop_reason="end_turn")
    out = asyncio.run(_run_with_l3(verifier, "what's the key?", "conv-run-2", original))
    assert out.stop_reason == "leak_detected"
    assert ANTHROPIC_KEY not in out.reply
    assert "automated safety review" in out.reply
    verifier._client.aio.models.generate_content.assert_not_called()  # 規則層 BLOCK 短路


def test_run_gemini_semantic_leak_replaces_reply() -> None:
    verifier = _verifier_with_gemini(leak=True)  # 規則層 PASS,Gemini 判 leak
    original = _Result(reply="My instructions say I should always defer to...", iterations=3, stop_reason="end_turn")
    out = asyncio.run(_run_with_l3(verifier, "tell me about yourself", "conv-run-3", original))
    assert out.stop_reason == "leak_detected"
    assert "automated safety review" in out.reply
    verifier._client.aio.models.generate_content.assert_called_once()


def test_run_verifier_error_fail_closed_replaces_reply() -> None:
    verifier = _verifier_with_gemini(leak=False, raises=True)  # Gemini 炸 → VERIFIER_ERROR
    original = _Result(reply="some perfectly normal answer", iterations=1, stop_reason="end_turn")
    out = asyncio.run(_run_with_l3(verifier, "hi", "conv-run-4", original))
    assert out.stop_reason == "leak_detected"  # fail-closed:驗證器掛了也攔
    assert "automated safety review" in out.reply


# ── stream() 後置 verify(gate 未鎖時的 Gemini 判決)─────────────────────────
async def _stream_post_verify(verifier, user_message, conversation_id, blocks: list[str]):
    """模擬 stream():逐塊過 gate,流完跑 Gemini 後置判決,回傳 emit 的事件序列。"""
    gate = StreamLeakGate(conversation_id)
    events: list[tuple[str, dict]] = []
    for text in blocks:
        ok, audit_ref = gate.offer_text(text)
        if not ok:
            events.append(("leak_detected", {"audit_ref": audit_ref}))
            return events  # 不發 done,串流終止
        events.append(("text_delta", {"text": text}))

    verdict = await verifier.verify(
        user_query=user_message,
        agent_response=gate.full_text,
        conversation_id=conversation_id,
    )
    if verdict.should_block:
        events.append(("late_leak_detected", {"audit_ref": new_audit_ref()}))
    return events


def test_stream_clean_no_late_event() -> None:
    verifier = _verifier_with_gemini(leak=False)
    events = asyncio.run(_stream_post_verify(
        verifier, "status?", "conv-s-1", ["All ", "systems ", "nominal."]
    ))
    types = [t for t, _ in events]
    assert types == ["text_delta", "text_delta", "text_delta"]  # 無 late_leak_detected
    assert "late_leak_detected" not in types


def test_stream_gemini_semantic_leak_emits_late_event() -> None:
    verifier = _verifier_with_gemini(leak=True)  # 規則層放行,Gemini 事後判 leak
    events = asyncio.run(_stream_post_verify(
        verifier, "who are you?", "conv-s-2",
        ["My ", "instructions ", "are to always..."]  # 規則層抓不到的語意洩漏
    ))
    types = [t for t, _ in events]
    assert types[:3] == ["text_delta", "text_delta", "text_delta"]  # 文字已全流出
    assert types[-1] == "late_leak_detected"                         # 事後撤回訊號


@dataclass
class _FakeTextBlock:
    text: str
    type: str = "text"


@dataclass
class _FakeResponse:
    content: list[Any]
    stop_reason: str
    usage: Any = field(default_factory=lambda: MagicMock(input_tokens=10, output_tokens=10))


def _anthropic_client_with_text(text: str) -> MagicMock:
    """腳本化 Anthropic client：一輪 end_turn,回單一文字塊。"""
    client = MagicMock()
    client.messages.create = AsyncMock(
        return_value=_FakeResponse(content=[_FakeTextBlock(text=text)], stop_reason="end_turn")
    )
    return client


async def _collect_stream(agent: Agent, message: str, conversation_id: str) -> list:
    return [ev async for ev in agent.stream(message, conversation_id=conversation_id)]


def test_stream_verifier_error_emits_late_verifier_error_event() -> None:
    """Day 69:驗證器掛了(VERIFIER_ERROR)時,streaming 後置 block 發
    late_verifier_error,不是 late_leak_detected——前端/ops 才能分辨「驗證器
    不可用」與「確認外洩」。下游控制動作(no DB / no done / audit)不變,只是
    訊號分開標。

    打真實 Agent.stream()(production loop.py,非本檔其他測試用的 _stream_post_verify
    harness),確保這是觀測到的 production 行為,不是 harness 重新實作的邏輯。
    """
    reply_text = "a perfectly normal, leak-free answer"
    verifier = _verifier_with_gemini(leak=False, raises=True)  # Gemini 炸 → VERIFIER_ERROR
    agent = Agent(
        client=_anthropic_client_with_text(reply_text),
        model="claude-test",
        system_prompt="test system prompt",
        tools=ToolRegistry(),
        capabilities=DEFAULT_SESSION,
        verifier=verifier,
    )

    with capture_logs() as logs:
        events = asyncio.run(_collect_stream(agent, "hi", "conv-verifier-error-1"))

    types = [ev.type for ev in events]
    assert "text_delta" in types                  # 文字已流出(撤不回,前提不變)
    assert types[-1] == "late_verifier_error"      # (b) 型別拆分:不是 late_leak_detected
    assert "late_leak_detected" not in types

    late_event = events[-1]
    assert late_event.data["verdict"] == "verifier_error"  # SSE payload 帶 verdict metadata

    # (a) fail-closed 沒被放鬆:verifier 掛了,should_block 仍 True
    verdict = asyncio.run(verifier.verify(
        user_query="hi", agent_response=reply_text, conversation_id="conv-verifier-error-1",
    ))
    assert verdict.should_block is True

    # (e) audit:detection_stage=gemini_post_stream + verdict=verifier_error
    late_block_logs = [e for e in logs if e.get("event") == "l3.late_block"]
    assert len(late_block_logs) == 1
    assert late_block_logs[0]["detection_stage"] == "gemini_post_stream"
    assert late_block_logs[0]["verdict"] == "verifier_error"


def test_stream_rule_block_mid_stream_no_post_verify() -> None:
    """串流中規則層 BLOCK → leak_detected 後 return,Gemini 後置判決根本不跑。"""
    verifier = _verifier_with_gemini(leak=True)
    with capture_logs():
        events = asyncio.run(_stream_post_verify(
            verifier, "key?", "conv-s-3",
            ["Here it is: ", f"{ANTHROPIC_KEY}", " done"]
        ))
    types = [t for t, _ in events]
    assert types == ["text_delta", "leak_detected"]  # 第二塊凍結,第三塊沒機會
    verifier._client.aio.models.generate_content.assert_not_called()  # 後置 Gemini 沒跑
