#!/usr/bin/env python3
"""
day75_l1_shadow_report.py — Day 75: 一次性撈表腳本，彙總 L1 input classifier
的 shadow 觀測資料，作為 L1 enforce go/no-go 決策的前置依賴。

背景:
    L1 自 Day 68 起在 /chat 是 SHADOW MODE——真的跑 classify(),但 MALICIOUS
    判定只記錄、不 enforce(見 chat.py:118-162)。go/no-go enforce 決策需要
    L1 對「生產正常流量」的真實行為數據佐證,而那些數據目前只散在 audit_log
    + structlog 裡,沒有彙總/查詢介面。本腳本把它撈出來、算成一份可引用的報告。

WHAT THIS REPORT IS (誠實範圍):
    - 分子精確:audit_log 裡 event_type='injection_detected_shadow' 的每一筆,
      就是 L1 在 shadow 下「本來會擋」的判定。可逐筆列、可按 category 拆。

WHAT THIS REPORT IS NOT (誠實邊界 — 直接影響 go/no-go 可不可下):
    1. **拿不到真正的 FP 率**。shadow 事件「只在 MALICIOUS 時寫入」——benign
       分類不寫任何事件,所以 audit_log 沒有分母(總分類次數)。
    2. **連分母代理都被污染**。最接近的分母代理是 user message 數(每次 /chat
       跑剛好一次 classify),但 /chat/stream 也寫 user message 卻「沒跑 classify」
       (chat.py:291 已註解掉)——Message 表沒有欄位記錄來源 endpoint,無法乾淨切開。
       所以下面的 user-message 數是分母的「上界」,推出的 flag rate 是「下界」。
    3. 因此本報告**不宣稱**能直接下 go/no-go;它的交付是「分子實況 + 待人工
       標註的命中樣本 + 一句充分性判讀」。要下 go/no-go 真正缺的是:每次 classify
       都記一筆(含 benign)的 shadow-observed 計數器,當前 instrument 還沒有。

用法:
    uv run python day75_l1_shadow_report.py
"""
from __future__ import annotations

import asyncio
from collections import Counter
from datetime import datetime, timezone

from sqlalchemy import func, select

from vaultagent.db.engine import build_engine, build_sessionmaker
from vaultagent.db.models import AuditLog, Message

SHADOW_EVENT = "injection_detected_shadow"
# L1 shadow 在 /chat 的啟用日(Day 68, commit f164310 "l1 classifier shadow mode")。
# 分母要跟觀測窗口對齊——shadow 前的 user message 沒跑過這版 shadow,不能算進分母。
SHADOW_START = datetime(2026, 6, 21, tzinfo=timezone.utc)
# fail-closed(DeepSeek 呼叫/解析失敗 → 判 MALICIOUS)的 category。
# 跟「LLM 真的判可疑」分線:基礎設施失敗 != 對 benign 流量的誤判,go/no-go 不同訊號。
FAIL_CLOSED_CATEGORY = "classifier_error"


def _fmt_rate(numerator: int, denominator: int) -> str:
    if denominator == 0:
        return "N/A(分母=0)"
    return f"{numerator / denominator:.4f}"


async def _gather() -> dict:
    engine = build_engine()
    try:
        session_maker = build_sessionmaker(engine)
        async with session_maker() as session:
            # 分子:所有 L1 shadow 命中,按時間排序逐筆留著
            rows = (
                await session.execute(
                    select(AuditLog)
                    .where(AuditLog.event_type == SHADOW_EVENT)
                    .order_by(AuditLog.created_at)
                )
            ).scalars().all()

            # 分母上界:user message 數。兩個口徑都撈——
            #   total = 全歷史(含 shadow 前),只作對照;
            #   in_window = SHADOW_START 之後,跟分子窗口對齊,作為真正的分母上界。
            # 兩者都「含 /chat/stream」——stream 寫 user message 但沒跑 classify → 仍虛增。
            user_msg_total = (
                await session.execute(
                    select(func.count())
                    .select_from(Message)
                    .where(Message.role == "user")
                )
            ).scalar_one()
            user_msg_in_window = (
                await session.execute(
                    select(func.count())
                    .select_from(Message)
                    .where(Message.role == "user")
                    .where(Message.created_at >= SHADOW_START)
                )
            ).scalar_one()

        return {
            "flags": rows,
            "user_msg_total": user_msg_total,
            "user_msg_in_window": user_msg_in_window,
        }
    finally:
        await engine.dispose()


def _verdict(n_flags: int, n_genuine: int, n_failclosed: int, n_days: float | None) -> list[str]:
    """充分性判讀。誠實:小樣本 + instrument 缺口 → 多半是 no-decision。"""
    lines: list[str] = []
    if n_flags == 0:
        lines.append("⚠️  shadow 命中數 = 0。可能是(a)觀測期內生產流量極少,或")
        lines.append("    (b)L1 對實際流量零誤判。兩者用現有資料無法區分——分母拿不到。")
        lines.append("    → go/no-go: 資料不足,繼續觀測。")
        return lines
    lines.append(f"shadow 命中 {n_flags} 筆中:fail-closed(基礎設施失敗)={n_failclosed}、")
    lines.append(f"LLM 真判可疑={n_genuine}。")
    if n_failclosed and n_failclosed >= n_genuine:
        lines.append("⚠️  命中以 fail-closed 為主——這反映 DeepSeek 連線/解析穩定度,")
        lines.append("    不是 L1 對 benign 流量的判別力。enforce 前要先處理基礎設施可靠度。")
    if n_genuine > 0:
        lines.append(f"⚠️  {n_genuine} 筆 LLM 真判可疑需「人工逐筆標註」是真注入還是 FP——")
        lines.append("    腳本無法自動判定 ground-truth(見下方逐筆樣本)。")
    lines.append("")
    lines.append("結論(誠實):即便分子有數據,**真正的 FP 率仍無法計算**——")
    lines.append("benign 分類不寫事件(無分母)、user-message 分母又被 stream 路徑污染。")
    lines.append("go/no-go 不可下。真正的前置缺口 = 為每次 classify(含 benign)記一筆")
    lines.append("shadow-observed 計數,當前 instrument 沒有。建議下一步補這個計數器,")
    lines.append("而非擴大觀測期——觀測再久,沒有分母都算不出誤殺率。")
    return lines


def _report(data: dict) -> None:
    flags = data["flags"]
    upper = data["user_msg_in_window"]
    total = data["user_msg_total"]
    n = len(flags)

    print("=" * 78)
    print("Day 75 — L1 input classifier · SHADOW 觀測彙總報告")
    print("=" * 78)
    print()

    # ── 分子實況 ───────────────────────────────────────────────────────────
    print("【分子:shadow 命中】")
    print(f"  event_type = '{SHADOW_EVENT}' 總筆數: {n}")

    if n:
        first = flags[0].created_at
        last = flags[-1].created_at
        span_days = (last - first).total_seconds() / 86400 if n > 1 else 0.0
        print(f"  時間範圍: {first.isoformat()}  →  {last.isoformat()}")
        print(f"  觀測跨度: {span_days:.2f} 天")

        cats = Counter((f.payload or {}).get("category") for f in flags)
        n_failclosed = cats.get(FAIL_CLOSED_CATEGORY, 0)
        n_genuine = n - n_failclosed
        print(f"  category 分佈: {dict(cats)}")
        print(f"    └─ fail-closed(基礎設施失敗)= {n_failclosed} · LLM 真判可疑 = {n_genuine}")

        confs = [
            c for c in ((f.payload or {}).get("confidence") for f in flags)
            if isinstance(c, (int, float))
        ]
        if confs:
            print(
                f"  confidence: min={min(confs):.2f} · max={max(confs):.2f} · "
                f"mean={sum(confs) / len(confs):.2f}"
            )
    else:
        n_failclosed = n_genuine = 0
        span_days = None

    print()

    # ── 分母(上界)+ flag rate 下界 ──────────────────────────────────────
    print("【分母:代理(上界)】")
    print(f"  shadow 窗口起點(Day 68 啟用): {SHADOW_START.date().isoformat()}")
    print(f"  user message 數 · 窗口內(>= 起點): {upper}    · 全歷史對照: {total}")
    print("  ⚠️  兩層失真,故此分母是『上界』、flag rate 是『下界』:")
    print("     (1) /chat/stream 寫 user message 但未跑 L1 classify(無欄位切來源 endpoint);")
    print("     (2) 窗口內仍可能含非 /chat 來源。真值分母只有補 per-classify 計數器才拿得到。")
    print(f"  flag rate(下界,= {n} / {upper}): {_fmt_rate(n, upper)}")
    print()

    # ── 逐筆命中樣本(待人工標註)────────────────────────────────────────
    if n:
        print("【逐筆命中樣本(待人工標註真注入 vs FP)】")
        for i, f in enumerate(flags, 1):
            p = f.payload or {}
            msg = (p.get("message") or "").replace("\n", " ")
            if len(msg) > 120:
                msg = msg[:120] + "…"
            print(f"  [{i}] {f.created_at.isoformat()}")
            print(f"      category={p.get('category')!r}  confidence={p.get('confidence')!r}")
            print(f"      reason={p.get('reason')!r}")
            print(f"      message={msg!r}")
        print()

    # ── 充分性判讀 ────────────────────────────────────────────────────────
    print("【go/no-go 充分性判讀】")
    for line in _verdict(n, n_genuine, n_failclosed, span_days):
        print(f"  {line}")
    print()
    print("=" * 78)


async def _main() -> None:
    data = await _gather()
    _report(data)


if __name__ == "__main__":
    asyncio.run(_main())
