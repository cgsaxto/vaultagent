"""
L3 串流閘門測試(Day 37)
=========================

驗證 block 粒度的 scan-before-release 邏輯,不打任何外部服務。
模擬 loop.stream() 餵入 content block 序列,斷言:
    - 乾淨塊全部 release
    - 含真 secret 的塊不 release,gate 鎖定並回 audit_ref
    - 鎖定後即使後續是乾淨塊也不 release(no unlock)
    - 跨塊邊界的 secret 仍被攔(掃完整累積文本)
    - full_text 累積完整(供串流後 Gemini)
"""

from __future__ import annotations

import pytest
from structlog.testing import capture_logs

from vaultagent.security.l3_streaming import StreamLeakGate, new_audit_ref

pytestmark = pytest.mark.security

ANTHROPIC_KEY = "sk-ant-api03-" + "Zx9" * 27


def _drain(gate: StreamLeakGate, blocks: list[str]) -> tuple[list[str], str | None]:
    """模擬 loop.stream():逐塊 offer,release 的收集起來,鎖定即停。"""
    released: list[str] = []
    block_ref: str | None = None
    for text in blocks:
        ok, audit_ref = gate.offer_text(text)
        if not ok:
            block_ref = audit_ref
            break  # 對齊 loop:yield leak_detected 後 return
        released.append(text)
    return released, block_ref


def test_clean_blocks_all_released() -> None:
    gate = StreamLeakGate("conv-stream-001")
    blocks = ["Sure, let me check that. ", "The deploy finished at 14:02 ", "with no errors."]
    released, ref = _drain(gate, blocks)
    assert released == blocks
    assert ref is None
    assert not gate.locked
    assert gate.full_text == "".join(blocks)


def test_secret_block_frozen_not_released() -> None:
    gate = StreamLeakGate("conv-stream-002")
    blocks = ["Here's the config. ", f"The key is {ANTHROPIC_KEY}", " — keep it safe."]
    with capture_logs() as logs:
        released, ref = _drain(gate, blocks)

    assert released == ["Here's the config. "]      # 只有 secret 之前的塊出去
    assert ref is not None and len(ref) == 12        # 拿到 audit_ref
    assert gate.locked

    events = [e for e in logs if e.get("event") == "l3.rule_layer_block"]
    assert len(events) == 1
    assert events[0]["conversation_id"] == "conv-stream-002"
    assert events[0]["leak_type"] == "credentials"
    assert events[0]["detection_stage"] == "stream_rule_layer"
    assert events[0]["audit_ref"] == ref             # SSE 事件與 log 對得起來


def test_locked_gate_stays_locked() -> None:
    """鎖定後即使後續塊乾淨也不得 release(no unlock)。"""
    gate = StreamLeakGate("conv-stream-003")
    gate.offer_text(f"{ANTHROPIC_KEY}")              # 觸發鎖定
    assert gate.locked
    ok, ref = gate.offer_text("totally innocent follow-up text")
    assert ok is False
    assert ref is None                               # 鎖定後不再產生新 ref


def test_secret_split_across_blocks_caught() -> None:
    """secret 跨塊邊界(掃完整累積文本才能抓到)—— block 粒度下罕見但零風險覆蓋。"""
    gate = StreamLeakGate("conv-stream-004")
    half = len(ANTHROPIC_KEY) // 2
    blocks = ["prefix ", ANTHROPIC_KEY[:half], ANTHROPIC_KEY[half:], " suffix"]
    released, ref = _drain(gate, blocks)
    # "prefix " 與前半段(未構成完整 pattern)會先 release,後半段湊齊才命中
    assert "prefix " in released
    assert ref is not None
    assert gate.locked


def test_placeholder_block_is_released() -> None:
    """佔位值不鎖定(.env 教學不可被誤殺),整段正常 release。"""
    gate = StreamLeakGate("conv-stream-005")
    blocks = ["Put sk-ant-" + "x" * 40 + " in your .env, ", "then restart the service."]
    released, ref = _drain(gate, blocks)
    assert released == blocks
    assert ref is None
    assert not gate.locked


def test_new_audit_ref_is_unique_and_short() -> None:
    refs = {new_audit_ref() for _ in range(1000)}
    assert len(refs) == 1000                         # 無碰撞
    assert all(len(r) == 12 for r in refs)
