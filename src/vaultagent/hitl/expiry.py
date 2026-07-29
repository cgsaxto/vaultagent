"""
HITL approval expire — lazy + opportunistic write-back (Day 41)
+ fence state machine (Day 45)
================================================================
expired 不是背景排程寫進去的,是「讀取時判定」+「讀到過期順手寫回真實態」。
單一事實來源:所有讀到 pending/in_progress approval 的地方都過
evaluate_approval_state(),不可散落各處。

fail-closed 方向:逾時未批准 = 拒絕。guard 不能只看 status 欄位
(DB 還寫 pending 但已超時),要看 status + 時間的複合判定。

Day 45 新增:
- in_progress: fence state(execute 前已 commit,防止 duplicate side-effect)
- failed: execute 後 resume/持久化失敗,或 inflight TTL 超時
- HITL_INFLIGHT_TTL_SECONDS: in_progress 的 TTL,從 fenced_at 算起
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from enum import Enum


class ApprovalState(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"   # Day 45: fence state
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"           # Day 41
    FAILED = "failed"             # Day 45: post-execute failure / inflight timeout


def _ttl_seconds() -> int:
    """pending → expired TTL（人工批准等待時間）。"""
    return int(os.environ.get("HITL_APPROVAL_TTL_SECONDS", "300"))


def _inflight_ttl_seconds() -> int:
    """in_progress → failed TTL（execute 執行時間上限）。
    語意與 pending TTL 不同：這是「工具執行 + agent resume」的上限，
    預設 60s 遠小於批准等待的 300s。
    """
    return int(os.environ.get("HITL_INFLIGHT_TTL_SECONDS", "60"))


def is_expired(status: str, created_at: datetime, *, now: datetime | None = None) -> bool:
    """
    複合判定:只有仍掛在 pending 的才談得上過期(approved/rejected 是終態)。
    created_at 可能 naive(SQLAlchemy 取回視 driver 而定),統一補 UTC tzinfo。
    """
    if status != ApprovalState.PENDING.value:
        return False
    if created_at is None:
        return False  # 未落盤（server_default 尚未觸發）視為剛建立，不算過期
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    return now > created_at + timedelta(seconds=_ttl_seconds())


def is_inflight_timeout(
    status: str, fenced_at: datetime | None, *, now: datetime | None = None
) -> bool:
    """in_progress 超時判定。
    從 fenced_at（進入 in_progress 的時刻）算起，而非 created_at。
    測量從 created_at 算會把人工批准等待時間算進來，導致「剛 fence 就超時」的誤判。
    """
    if status != ApprovalState.IN_PROGRESS.value:
        return False
    if fenced_at is None:
        return False  # 沒有 fenced_at 不判定超時
    if fenced_at.tzinfo is None:
        fenced_at = fenced_at.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    return now > fenced_at + timedelta(seconds=_inflight_ttl_seconds())


def evaluate_approval_state(approval, *, now: datetime | None = None) -> ApprovalState:
    """
    讀取點的單一事實來源。回傳「此刻的真實狀態」。
    pending 但超時 → EXPIRED
    in_progress 但超時（從 fenced_at 算）→ FAILED
    """
    now = now or datetime.now(timezone.utc)
    if is_expired(approval.status, approval.created_at, now=now):
        return ApprovalState.EXPIRED
    if is_inflight_timeout(
        approval.status, getattr(approval, "fenced_at", None), now=now
    ):
        return ApprovalState.FAILED
    return ApprovalState(approval.status)


def settle_if_expired(approval, *, now: datetime | None = None) -> bool:
    """
    opportunistic write-back:讀到過期就把 DB status 收斂成真實終態。
    回傳 True 表示這次呼叫寫回了狀態（呼叫端須 commit + 記 audit）。

    收斂規則：
    - pending 超時    → status="expired",  reviewed_by="system:expired"
    - in_progress 超時 → status="failed",  reviewed_by="system:inflight_timeout"
    """
    now = now or datetime.now(timezone.utc)
    state = evaluate_approval_state(approval, now=now)
    if state is ApprovalState.EXPIRED:
        approval.status = ApprovalState.EXPIRED.value
        approval.reviewed_at = now
        approval.reviewed_by = "system:expired"
        return True
    if state is ApprovalState.FAILED and approval.status == ApprovalState.IN_PROGRESS.value:
        # inflight timeout: DB 還在 in_progress 但 lazy 判定已超時
        approval.status = ApprovalState.FAILED.value
        approval.reviewed_at = now
        approval.reviewed_by = "system:inflight_timeout"
        return True
    return False
