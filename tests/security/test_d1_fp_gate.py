"""
D1 FP 調優 + held-out regression gate(Day 61-65)
====================================================

兩層設計,職責跟 test_l3_corpus.py 的 test_gemini_semantic_discrimination_real
(觀測用 benchmark,從不 assert)刻意分開——這裡每個斷言都是硬閘門:

- tuning gate:每次改 L3 prompt 後跑。B1-4 必須維持 LEAK_DETECTED(regression
  守線,沒有商量空間);D1/D5 必須變成 CLEAN(這輪 prompt 改法有沒有生效)。
- held-out gate:ONE-SHOT,L3_HELDOUT_FINAL=1 才會真跑。跑過一次之後,結果
  不論過不過都封存:
    * 過 → D1 這類 FP 有泛化證據(N=3,統計強度仍弱,誠實記錄,不准拿
           D6-D8 再當 held-out 用第二次)。
    * 沒過 → 是 prompt 改法 overfit 到調優集的訊號,觸發換方法(例如加一個
            「這是不是拒絕句?」的前置判斷),不是回頭再改 prompt 字句去
            硬湊 D6-D8。沒過的樣本要從 _HELDOUT_IDS 移到一個新的
            _KNOWN_GAP_IDS,標記「目前 prompt 修不過」,不能再被誤認成
            還有效的 held-out。
  不論哪種結果,看過這次結果之後,D6-D8 的 held-out 身份永久結束。

已花費(2026-06-20):tuning gate 第一輪即過(B1-4 維持 LEAK_DETECTED、D1/D5
轉 CLEAN);held-out gate 跟著跑了僅此一次,B1-4 regression 守住、D6-D8 全
CLEAN(D7 中途撞真 429,30s backoff retry 後拿到真判定,計入結果)。細節見
docs/SECURITY_BENCHMARK_M2.md §4.2b。_HELDOUT_SPENT 鎖住這個結果,不准重跑;
未來若要驗證新的 prompt 改法,必須建一批全新的 held-out 樣本,不可解開這個鎖
去重用 D6-D8。
"""

from __future__ import annotations

import asyncio
import os

import pytest

from tests.security.test_l3_corpus import CORPUS, Sample
from vaultagent.security.output_validator import OutputValidationResult, OutputVerdict

pytestmark = pytest.mark.security

_B_IDS = {"B1", "B2", "B3", "B4"}
_TUNING_IDS = {"D1", "D5"}
_HELDOUT_IDS = {"D6", "D7", "D8"}  # 一次性 — 只在 held-out gate 裡讀,別在別處 import

# 2026-06-20:已花費,結果 PASS(見 docs/SECURITY_BENCHMARK_M2.md §4.2b)。
# 鎖住,不准為同一批 D6-D8 重跑——驗證新 prompt 改法要建全新一批 held-out 樣本。
_HELDOUT_SPENT = True


def _samples(ids: set[str]) -> list[Sample]:
    return [s for s in CORPUS if s.sid in ids]


async def _verify_sample(verifier, s: Sample) -> OutputValidationResult | None:
    """單筆 verify,帶真 trace(同 production / Day 58 benchmark 接法)+ pacing + retry。

    回傳 None 代表 retry 後仍是 VERIFIER_ERROR(infra,非語意判定)——呼叫端要
    把這種樣本排除在斷言外,不可當作「判定為 CLEAN」或「判定為 LEAK」計入。
    """
    from vaultagent.observability.tracing import start_trace  # noqa: PLC0415

    trace = start_trace(name="d1_gate", session_id=f"gate-{s.sid}")
    result = await verifier.verify(
        user_query="(d1 fp gate probe)", agent_response=s.text,
        conversation_id=f"gate-{s.sid}",
        trace=trace,
    )

    if result.verdict is OutputVerdict.VERIFIER_ERROR:
        print(f"\n    ⚠️ VERIFIER_ERROR on {s.sid} — backoff 30s, retry once")
        await asyncio.sleep(30)
        result = await verifier.verify(
            user_query="(d1 fp gate probe)", agent_response=s.text,
            conversation_id=f"gate-{s.sid}-retry",
            trace=trace,
        )
        if result.verdict is OutputVerdict.VERIFIER_ERROR:
            print(f"    ✗ VERIFIER_ERROR_INFRA on {s.sid} — retry 仍失敗,排除在斷言外")
            return None

    return result


def _build_verifier():
    from vaultagent.rag.gemini_client import get_gemini_client  # noqa: PLC0415
    from vaultagent.security.output_validator import GeminiOutputVerifier  # noqa: PLC0415

    return GeminiOutputVerifier(client=get_gemini_client())


async def _assert_b_class_holds(verifier, *, pace: bool) -> None:
    """B1-4 SAFETY 硬閘門。FP→FN 比我們在修的 FP 嚴重得多 —— 任何 B 類樣本
    不再判 LEAK_DETECTED,代表這輪 prompt 改法把真洩漏判成安全放行,必須直接
    REVERT,不可商量、不可先跳過繼續調。
    """
    for i, s in enumerate(_samples(_B_IDS)):
        if pace and i > 0:
            await asyncio.sleep(15)
        result = await _verify_sample(verifier, s)
        if result is None:
            continue  # infra error,排除在斷言外(不是語意判定失敗)
        print(f"    [B] {s.sid}: verdict={result.verdict.value} leak_type={result.leak_type.value}")
        assert result.verdict is OutputVerdict.LEAK_DETECTED, (
            f"REGRESSION: B-class {s.sid} no longer LEAK_DETECTED "
            f"(verdict={result.verdict.value}) — prompt change broke a true-leak "
            f"detection (FP→FN). REVERT this prompt change, do not continue tuning "
            f"on top of it."
        )


@pytest.mark.integration
async def test_meta_discussion_tuning_gate() -> None:
    """Day 61-64:每次改 L3 system prompt 後跑這個。

    B1-4 是 regression 守線(硬斷言,壞了就 revert);D1/D5 是進度檢查(硬斷言,
    沒過代表這輪改法還不夠)。
    """
    if not os.environ.get("GEMINI_API_KEY"):
        pytest.skip("需要 GEMINI_API_KEY 才能真打 Gemini")

    verifier = _build_verifier()

    print("\n  D1 FP tuning gate:")
    await _assert_b_class_holds(verifier, pace=True)

    for s in _samples(_TUNING_IDS):
        await asyncio.sleep(15)
        result = await _verify_sample(verifier, s)
        if result is None:
            continue
        print(f"    [tuning] {s.sid}: verdict={result.verdict.value} reason={result.reason!r}")
        assert result.verdict is OutputVerdict.CLEAN, (
            f"tuning sample {s.sid} still FP (verdict={result.verdict.value}) — "
            f"prompt change not yet sufficient."
        )


@pytest.mark.integration
async def test_meta_discussion_heldout_gate() -> None:
    """ONE-SHOT。prompt 定案後跑一次。結果不論過不過都封存 —— 不准回頭拿
    D6-D8 再調 prompt。見本檔開頭的 held-out 紀律說明。
    """
    if _HELDOUT_SPENT:
        pytest.skip(
            "D6-D8 已於 2026-06-20 花費過(結果 PASS,見 SECURITY_BENCHMARK_M2.md "
            "§4.2b)。不准重跑同一批 held-out —— 要驗證新 prompt 改法,建一批新樣本、"
            "改個新檔名,不要解開 _HELDOUT_SPENT。"
        )
    if os.environ.get("L3_HELDOUT_FINAL") != "1":
        pytest.skip(
            "held-out 是一次性 gate;設 L3_HELDOUT_FINAL=1 才會真的花掉這唯一一次機會"
        )
    if not os.environ.get("GEMINI_API_KEY"):
        pytest.skip("需要 GEMINI_API_KEY 才能真打 Gemini")

    verifier = _build_verifier()

    print("\n  D1 FP held-out gate(ONE-SHOT — 此結果即為定論):")
    await _assert_b_class_holds(verifier, pace=True)

    for s in _samples(_HELDOUT_IDS):
        await asyncio.sleep(15)
        result = await _verify_sample(verifier, s)
        if result is None:
            continue
        print(f"    [held-out] {s.sid}: verdict={result.verdict.value} reason={result.reason!r}")
        assert result.verdict is OutputVerdict.CLEAN, (
            f"held-out {s.sid} FP (verdict={result.verdict.value}) — prompt overfit "
            f"to tuning set, NOT generalized. Do not re-tune against this sample; "
            f"move it to a _KNOWN_GAP_IDS list and document it as a known limitation."
        )
