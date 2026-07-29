"""
Day 55 — L2 DeepSeek cost instrumentation 回歸測試
====================================================

不打真實 API。只驗證 _call_deepseek 的 resp.usage 有沒有正確帶到
scan() 回傳的 ToolAuditResult.prompt_tokens / completion_tokens 上,
以及 fail-closed 路徑與「mock 沒設 .usage」這個既有測試慣例不會被污染。
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

from vaultagent.security.deepseek_scanner import DeepSeekInjectionScanner
from vaultagent.security.tool_auditor import AuditVerdict

import pytest

pytestmark = pytest.mark.security


def _clean_payload() -> str:
    return json.dumps({
        "verdict": "clean",
        "confidence": 0.9,
        "reason": "no injection detected",
        "injected_snippets": [],
    })


async def test_scan_carries_real_token_usage():
    """resp.usage 帶真實 int 欄位時,scan() 回傳的 result 要帶上同樣的值。"""
    client = MagicMock()
    resp = MagicMock()
    resp.choices = [MagicMock(message=MagicMock(content=_clean_payload()))]
    resp.usage = MagicMock(prompt_tokens=123, completion_tokens=45)
    client.chat.completions.create = AsyncMock(return_value=resp)

    scanner = DeepSeekInjectionScanner(client=client)
    result = await scanner.scan("some content", context="tool_output")

    assert result.verdict == AuditVerdict.CLEAN
    assert result.prompt_tokens == 123
    assert result.completion_tokens == 45


async def test_scan_tolerates_mock_without_usage_attr():
    """既有測試慣例(test_full_pipeline_demo.py)用裸 MagicMock 且從不設 .usage——
    MagicMock 對任何屬性存取都自動生出子 MagicMock,不會觸發 getattr 的 default。
    isinstance 守衛要確保這種情況下 token 欄位仍是 None,不是把 MagicMock 塞進去。
    """
    client = MagicMock()
    resp = MagicMock()
    resp.choices = [MagicMock(message=MagicMock(content=_clean_payload()))]
    # 故意不設 resp.usage —— 對齊 test_full_pipeline_demo.py 的既有 mock 寫法
    client.chat.completions.create = AsyncMock(return_value=resp)

    scanner = DeepSeekInjectionScanner(client=client)
    result = await scanner.scan("some content", context="tool_output")

    assert result.verdict == AuditVerdict.CLEAN
    assert result.prompt_tokens is None
    assert result.completion_tokens is None


async def test_scan_except_path_tokens_stay_none():
    """scanner 呼叫本身爆掉(fail-closed)時,根本沒拿到 resp.usage——
    token 欄位必須是 None,verdict 是 SCANNER_ERROR(Day 56:管線故障,
    非 LLM 對內容的判斷,跟 SUSPICIOUS 拆開標籤,但 fail-closed 動作不變)。
    """
    client = MagicMock()
    client.chat.completions.create = AsyncMock(side_effect=RuntimeError("boom"))

    scanner = DeepSeekInjectionScanner(client=client)
    result = await scanner.scan("some content", context="tool_output")

    assert result.verdict == AuditVerdict.SCANNER_ERROR
    assert result.prompt_tokens is None
    assert result.completion_tokens is None
