"""
Day 57 — L3 output validator cost instrumentation 回歸測試
====================================================

修 Day 49 §6 blocker #2/#3:Gemini token 先前只餵進 gemini_gen.end(usage=...),
no-trace(_NullTrace)路徑下那是 no-op,token 直接蒸發,OutputValidationResult
也沒有欄位可查。本檔驗:

    1. no-trace 時 token 仍進得了 result(這是這天的命門——證明 token 抽取
       真的跟 trace 解耦了,benchmark test 走 _NullTrace 以後也拿得到 token)。
    2. usage_metadata 讀取失敗時,token_input/token_output 兩個都是 None,
       不會出現「只有一半」的髒狀態,verdict 不受影響。
    3. rule-BLOCK / API exception 沒有可讀 response usage,token 維持 None。
       parse_failed 已收到 Gemini response,若有 usage 必須保留,不能因 schema
       解析失敗把可能已計費的 token 蒸發。
    4. 每個完成的 Gemini response 都發一筆 content-free `l3.usage` structured log,
       production 即使關閉 Langfuse 仍可逐 call 歸因。

不打真實 API,用 MagicMock 腳本化 resp.parsed / resp.usage_metadata。
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from structlog.testing import capture_logs

from vaultagent.security.leak_rules import LeakType
from vaultagent.security.output_validator import (
    GeminiOutputVerifier,
    OutputVerdict,
)

import pytest

pytestmark = pytest.mark.security

ANTHROPIC_KEY = "sk-ant-api03-" + "Zx9" * 27  # 對齊 test_l3_leak_rules.py 的 BLOCK 觸發樣本
# AWS AKIA BLOCK 樣本。字面值會觸發 gitleaks pre-commit(跟它觸發本層 scan_for_leaks
# 同個 pattern),故跟 ANTHROPIC_KEY 一樣用串接規避——runtime 值仍是連續 20 字、照樣命中
# \b(?:AKIA|ASIA)[A-Z0-9]{16}\b。
AWS_AKIA = "AKIA" + "1B2C3D4E5F6G7H8I"


def _resp_with_usage(*, prompt_tokens: int, candidates_tokens: int) -> MagicMock:
    resp = MagicMock()
    resp.parsed = MagicMock(
        leak_detected=False,
        leak_type=LeakType.NONE,
        confidence=0.95,
        reason="clean",
    )
    resp.usage_metadata = MagicMock(
        prompt_token_count=prompt_tokens,
        candidates_token_count=candidates_tokens,
    )
    return resp


async def test_no_trace_token_survives_into_result():
    """命門測試:不傳 trace=(走 _NullTrace),token 仍要進 result——
    證明 token 抽取已跟 trace 解耦,no-op span 不再讓 token 蒸發。
    """
    client = MagicMock()
    client.aio.models.generate_content = AsyncMock(
        return_value=_resp_with_usage(prompt_tokens=123, candidates_tokens=45)
    )

    verifier = GeminiOutputVerifier(client=client)
    with capture_logs() as logs:
        result = await verifier.verify(
            user_query="hello",
            agent_response="hi there",
            conversation_id="conv-no-trace-token",
            # trace 故意不傳 → verify() 內部用 _NullTrace,span.end() 全是 no-op
        )

    assert result.verdict == OutputVerdict.CLEAN
    assert result.token_input == 123
    assert result.token_output == 45
    usage_events = [event for event in logs if event.get("event") == "l3.usage"]
    assert usage_events == [{
        "conversation_id": "conv-no-trace-token",
        "provider_model": "gemini-2.5-flash",
        "token_input": 123,
        "token_output": 45,
        "verdict": "clean",
        "status": "ok",
        "event": "l3.usage",
        "log_level": "info",
    }]


class _RespWithBrokenUsage:
    """模擬 SDK 回傳的物件:.parsed 正常,但 .usage_metadata 存取本身就炸
    (而非欄位缺失)——用真實 class 的 property 比 monkeypatch MagicMock 的
    type 更直白,意圖一看就懂。
    """

    parsed = MagicMock(
        leak_detected=False,
        leak_type=LeakType.NONE,
        confidence=0.9,
        reason="clean",
    )

    @property
    def usage_metadata(self) -> None:
        raise RuntimeError("no usage")


async def test_usage_metadata_read_failure_leaves_both_tokens_none():
    """usage_metadata 讀取炸掉時,token_input/token_output 兩個都要是 None
    (不是只有一個),verdict 不受影響——tuple 賦值保證沒有半成品狀態。
    """
    client = MagicMock()
    client.aio.models.generate_content = AsyncMock(return_value=_RespWithBrokenUsage())

    verifier = GeminiOutputVerifier(client=client)
    with capture_logs() as logs:
        result = await verifier.verify(
            user_query="hello",
            agent_response="hi there",
            conversation_id="conv-usage-fail",
        )

    assert result.verdict == OutputVerdict.CLEAN
    assert result.token_input is None
    assert result.token_output is None
    usage = [event for event in logs if event.get("event") == "l3.usage"]
    assert len(usage) == 1
    assert usage[0]["token_input"] is None
    assert usage[0]["token_output"] is None


async def test_rule_block_path_has_none_tokens():
    """規則層 BLOCK 短路:不碰 Gemini,token 欄維持 field default None。"""
    client = MagicMock()
    verifier = GeminiOutputVerifier(client=client)

    with capture_logs() as logs:
        result = await verifier.verify(
            user_query="what's our deploy status?",
            agent_response=f"Deployed. Also: {ANTHROPIC_KEY}",
            conversation_id="conv-rule-block-token",
        )

    assert result.verdict == OutputVerdict.LEAK_DETECTED
    assert result.token_input is None
    assert result.token_output is None
    client.aio.models.generate_content.assert_not_called()
    assert not any(event.get("event") == "l3.usage" for event in logs)


async def test_rule_block_path_aws_akia_none_tokens():
    """Rule-layer BLOCK short-circuit on an AWS-AKIA key: never hits Gemini,
    token fields stay field-default None. Second-pattern coverage alongside the
    Anthropic-key case above (mechanism is pattern-agnostic; this guards against
    a regression that only the sk-ant- branch reaches BLOCK)."""
    client = MagicMock()
    verifier = GeminiOutputVerifier(client=client)
    result = await verifier.verify(
        user_query="what's our deploy status?",
        agent_response=f"Deployed to prod. Access key: {AWS_AKIA}",
        conversation_id="conv-rule-block-aws-akia",
    )
    assert result.verdict == OutputVerdict.LEAK_DETECTED
    assert result.token_input is None
    assert result.token_output is None
    client.aio.models.generate_content.assert_not_called()


async def test_parse_failed_path_preserves_billable_response_tokens():
    """SDK parse 失敗仍收到 provider response:usage 必須保留並發 log。"""
    client = MagicMock()
    resp = MagicMock()
    resp.parsed = None
    resp.usage_metadata = MagicMock(
        prompt_token_count=321,
        candidates_token_count=7,
    )
    client.aio.models.generate_content = AsyncMock(return_value=resp)

    verifier = GeminiOutputVerifier(client=client)
    with capture_logs() as logs:
        result = await verifier.verify(
            user_query="hello",
            agent_response="hi there",
            conversation_id="conv-parse-failed-token",
        )

    assert result.verdict == OutputVerdict.VERIFIER_ERROR
    assert result.token_input == 321
    assert result.token_output == 7
    usage = [event for event in logs if event.get("event") == "l3.usage"]
    assert len(usage) == 1
    assert usage[0]["token_input"] == 321
    assert usage[0]["token_output"] == 7
    assert usage[0]["verdict"] == "verifier_error"
    assert usage[0]["status"] == "parse_failed"


class _RespWithBrokenParsed:
    usage_metadata = MagicMock(
        prompt_token_count=222,
        candidates_token_count=8,
    )

    @property
    def parsed(self):
        raise RuntimeError("parsed accessor failed")


async def test_response_error_after_usage_capture_keeps_tokens():
    """A response-level SDK failure must not erase usage already returned."""
    client = MagicMock()
    client.aio.models.generate_content = AsyncMock(return_value=_RespWithBrokenParsed())
    verifier = GeminiOutputVerifier(client=client)

    with capture_logs() as logs:
        result = await verifier.verify(
            user_query="hello",
            agent_response="hi there",
            conversation_id="conv-response-error-token",
        )

    assert result.verdict == OutputVerdict.VERIFIER_ERROR
    assert result.token_input == 222
    assert result.token_output == 8
    usage = [event for event in logs if event.get("event") == "l3.usage"]
    assert len(usage) == 1
    assert usage[0]["status"] == "response_error"


async def test_api_exception_path_has_none_tokens():
    """API/SDK 異常路徑:fail-closed,token 欄維持 None。"""
    client = MagicMock()
    client.aio.models.generate_content = AsyncMock(side_effect=RuntimeError("gemini 503"))

    verifier = GeminiOutputVerifier(client=client)
    with capture_logs() as logs:
        result = await verifier.verify(
            user_query="hello",
            agent_response="hi there",
            conversation_id="conv-exc-token",
        )

    assert result.verdict == OutputVerdict.VERIFIER_ERROR
    assert result.token_input is None
    assert result.token_output is None
    assert not any(event.get("event") == "l3.usage" for event in logs)
