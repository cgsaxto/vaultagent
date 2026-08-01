"""
L3 串流閘門(Day 37)
=====================

把 streaming 路徑的 L3 邏輯收進一個小物件,讓 loop.stream() 的改動降到最小。

設計前提(對齊真實 loop.stream() 的觀察,非 token streaming):
    loop.stream() 對每個 response content block 發一個 text_delta,
    block.text 是「完整的一整塊文字」。secret 永遠完整存在於某塊內,
    不存在 token 級的「流到一半才命中」—— 故不需要凍結窗 / 前綴錨點 /
    holdback 大小常數。方案 C 在 block 粒度塌縮成:
        每塊在 release 前掃完整累積文本,BLOCK 就不 release、發 leak_detected。

    若 _call_api() 實為 token streaming(本檔前提就不成立),holdback 設計
    需回歸 —— 這個耦合假設明確標注在此。

兩階段防護(對齊 W5/L2 的分層):
    串流中  —— 規則層(scan_for_leaks)逐塊把關,負責 pattern 類威脅的「預防」
              (BLOCK 的塊從不進入 text_delta,使用者看不到)
    串流後  —— Gemini 一次性判語意類威脅(system prompt 複述、改寫 hijack),
              這類規則層本就抓不到。判出問題只能事後撤回(late_leak_detected)。
              這是 streaming 下語意驗證的物理限制,不是 weakness:讓 streaming
              繞過語意層才是不能開的攻擊面,故防護對稱性是承諾。

audit_ref 對使用者最小揭露:預釋放 block 只回 audit_ref；late terminal 另帶
固定枚舉 verdict/leak_type，讓前端能區分 confirmed leak 與 verifier degraded。
detection_stage 與 confidence 只進 content-free audit metadata，不回傳內容。
"""

from __future__ import annotations

import uuid

import structlog

from .leak_rules import LeakType, RuleDisposition, scan_for_leaks

logger = structlog.get_logger()


def new_audit_ref() -> str:
    """短 audit 參照 ID,串 SSE 事件與 audit_log。"""
    return uuid.uuid4().hex[:12]


class StreamLeakGate:
    """
    串流中規則層把關。loop.stream() 對每個 text block 呼叫 offer_text();
    回傳 (release_ok, audit_ref):
        release_ok=True  → 可安全 yield text_delta
        release_ok=False → 命中高確定性 secret,不可 release,gate 已鎖定,
                           呼叫端應 yield leak_detected(audit_ref) 並結束串流

    一旦鎖定,後續任何 offer_text 一律拒絕(防止鎖定後又誤放)。
    掃「完整累積文本」而非單塊,確保跨塊 pattern 也被涵蓋
    (block 粒度下跨塊極罕見,但掃全文零額外風險)。
    """

    def __init__(self, conversation_id: str) -> None:
        self._parts: list[str] = []
        self._conversation_id = conversation_id
        self._locked = False
        self._last_leak_type = LeakType.NONE

    def offer_text(self, text: str) -> tuple[bool, str | None]:
        if self._locked:
            return (False, None)  # 已鎖定,不再 release 任何內容

        self._parts.append(text)
        disposition, leak_type, _ = scan_for_leaks("".join(self._parts))
        if disposition is RuleDisposition.BLOCK:
            self._locked = True
            self._last_leak_type = leak_type
            audit_ref = new_audit_ref()
            logger.warning(
                "l3.rule_layer_block",
                conversation_id=self._conversation_id,
                leak_type=leak_type.value,
                detection_stage="stream_rule_layer",
                audit_ref=audit_ref,
            )
            return (False, audit_ref)
        return (True, None)

    @property
    def full_text(self) -> str:
        """串流結束後送 Gemini 的完整文本(規則層已確認無高確定性 secret)。"""
        return "".join(self._parts)

    @property
    def locked(self) -> bool:
        return self._locked

    @property
    def last_leak_type(self) -> LeakType:
        return self._last_leak_type
