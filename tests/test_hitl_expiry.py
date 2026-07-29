"""
HITL expire 機制測試(Day 41)
==============================
lazy + write-back + 複合 guard。五條核心 + 續跑語意。
approve-after-expire 是「看起來還能批准、其實已該拒絕」的陷阱態
(與 L3 D1「看起來像洩漏、其實安全」同類邊界)—— 專門一條。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import pytest

from vaultagent.hitl.expiry import (
    ApprovalState,
    evaluate_approval_state,
    is_expired,
    is_inflight_timeout,
    settle_if_expired,
)

pytestmark = pytest.mark.security


@dataclass
class FakeApproval:
    status: str = "pending"
    created_at: datetime = None
    reviewed_at: datetime = None
    reviewed_by: str = None
    fenced_at: datetime = None  # Day 45: inflight TTL 從此算起


NOW = datetime(2026, 6, 11, 12, 0, 0, tzinfo=timezone.utc)


def _aged(seconds: int, status: str = "pending") -> FakeApproval:
    return FakeApproval(status=status, created_at=NOW - timedelta(seconds=seconds))


def test_fresh_pending_not_expired() -> None:
    assert not is_expired("pending", NOW - timedelta(seconds=10), now=NOW)
    assert evaluate_approval_state(_aged(10), now=NOW) is ApprovalState.PENDING


def test_aged_pending_is_expired() -> None:
    # 預設 TTL=300;301 秒前的 pending 已過期
    assert is_expired("pending", NOW - timedelta(seconds=301), now=NOW)
    assert evaluate_approval_state(_aged(301), now=NOW) is ApprovalState.EXPIRED


def test_terminal_states_never_expire() -> None:
    """approved/rejected 是終態,再老也不算過期(過期只針對 pending)。"""
    for st in ("approved", "rejected", "expired"):
        assert not is_expired(st, NOW - timedelta(days=99), now=NOW)
        assert evaluate_approval_state(_aged(99 * 86400, status=st), now=NOW) is ApprovalState(st)


def test_boundary_exactly_at_ttl_not_yet_expired() -> None:
    """正好 TTL 秒:now > created+ttl 為 False(尚未過期),嚴格大於才過期。"""
    assert not is_expired("pending", NOW - timedelta(seconds=300), now=NOW)
    assert is_expired("pending", NOW - timedelta(seconds=300, microseconds=1), now=NOW)


def test_write_back_settles_expired_state() -> None:
    """opportunistic write-back:讀到過期把 DB 收斂成 expired 真實態。"""
    a = _aged(400)
    assert a.status == "pending"
    settled = settle_if_expired(a, now=NOW)
    assert settled is True
    assert a.status == "expired"
    assert a.reviewed_by == "system:expired"
    assert a.reviewed_at == NOW


def test_write_back_noop_on_fresh() -> None:
    """沒過期不寫(write-back 只在判定過期時發生,不是每次讀)。"""
    a = _aged(10)
    assert settle_if_expired(a, now=NOW) is False
    assert a.status == "pending"
    assert a.reviewed_by is None


def test_approve_after_expire_guard_logic() -> None:
    """
    陷阱態:DB status 還寫 pending、但已超時。
    舊 guard (status != 'pending') 會放它過 → fail-open 漏洞。
    新 guard 必須先 evaluate:過期則不可 approve。
    """
    a = _aged(400)  # pending 但超時
    assert a.status == "pending"                              # 舊 guard 會誤放
    state = evaluate_approval_state(a, now=NOW)
    assert state is ApprovalState.EXPIRED                     # 新 guard 攔下
    # 模擬 endpoint:過期 → write-back + 拒絕(回 410 Gone)
    assert settle_if_expired(a, now=NOW) is True
    assert a.status == "expired"


def test_env_ttl_override(monkeypatch) -> None:
    monkeypatch.setenv("HITL_APPROVAL_TTL_SECONDS", "60")
    assert is_expired("pending", NOW - timedelta(seconds=61), now=NOW)
    assert not is_expired("pending", NOW - timedelta(seconds=59), now=NOW)


# ──────────────────────────────────────────────────────────────────────────────
# Day 45: in_progress / inflight timeout / failed 狀態機測試
# ──────────────────────────────────────────────────────────────────────────────

def _in_progress(fenced_seconds_ago: int, created_seconds_ago: int = 9000) -> FakeApproval:
    """建一筆 in_progress approval，fenced_at 和 created_at 可獨立控制。"""
    return FakeApproval(
        status="in_progress",
        created_at=NOW - timedelta(seconds=created_seconds_ago),
        fenced_at=NOW - timedelta(seconds=fenced_seconds_ago),
    )


def test_in_progress_within_inflight_ttl_stays_in_progress() -> None:
    """fence 後 < 60s：仍是 in_progress，不算 failed。"""
    a = _in_progress(fenced_seconds_ago=5)
    assert evaluate_approval_state(a, now=NOW) is ApprovalState.IN_PROGRESS


def test_in_progress_beyond_inflight_ttl_becomes_failed() -> None:
    """fence 後 > 60s：lazy 判定 FAILED（inflight timeout）。"""
    a = _in_progress(fenced_seconds_ago=61)
    assert evaluate_approval_state(a, now=NOW) is ApprovalState.FAILED


def test_inflight_timeout_measured_from_fenced_at_not_created_at() -> None:
    """核心保證：舊的 created_at 但剛 fenced → 不應被誤判為 inflight timeout。
    如果從 created_at 算，9000 秒 > 60s TTL 會誤判；從 fenced_at 算(5s)則正確。
    """
    a = _in_progress(fenced_seconds_ago=5, created_seconds_ago=9000)
    assert evaluate_approval_state(a, now=NOW) is ApprovalState.IN_PROGRESS

    # 反證：fenced_at 很舊 → 正確判定為 FAILED
    b = _in_progress(fenced_seconds_ago=65, created_seconds_ago=9000)
    assert evaluate_approval_state(b, now=NOW) is ApprovalState.FAILED


def test_failed_status_is_terminal() -> None:
    """status='failed'（已寫回 DB）→ evaluate 直接回 FAILED（不再是 in_progress）。"""
    a = FakeApproval(
        status="failed",
        created_at=NOW - timedelta(seconds=10),
        fenced_at=NOW - timedelta(seconds=5),
    )
    assert evaluate_approval_state(a, now=NOW) is ApprovalState.FAILED


def test_inflight_timeout_boundary() -> None:
    """正好 60s：not yet; 60s + 1μs：timed out（嚴格大於）。"""
    assert not is_inflight_timeout(
        "in_progress", NOW - timedelta(seconds=60), now=NOW
    )
    assert is_inflight_timeout(
        "in_progress", NOW - timedelta(seconds=60, microseconds=1), now=NOW
    )


def test_settle_inflight_timeout_writes_failed() -> None:
    """settle_if_expired 把 in_progress + 超時收斂成 failed + inflight_timeout。"""
    a = _in_progress(fenced_seconds_ago=61)
    settled = settle_if_expired(a, now=NOW)
    assert settled is True
    assert a.status == "failed"
    assert a.reviewed_by == "system:inflight_timeout"
    assert a.reviewed_at == NOW


def test_settle_inflight_noop_within_ttl() -> None:
    """in_progress 但未超時：settle_if_expired 不寫回。"""
    a = _in_progress(fenced_seconds_ago=5)
    settled = settle_if_expired(a, now=NOW)
    assert settled is False
    assert a.status == "in_progress"


def test_settle_noop_on_already_failed() -> None:
    """DB 已是 failed（非 in_progress）：settle_if_expired 不重複寫回。"""
    a = FakeApproval(
        status="failed",
        created_at=NOW - timedelta(seconds=10),
        fenced_at=NOW - timedelta(seconds=5),
    )
    settled = settle_if_expired(a, now=NOW)
    assert settled is False


def test_inflight_timeout_env_override(monkeypatch) -> None:
    monkeypatch.setenv("HITL_INFLIGHT_TTL_SECONDS", "10")
    assert is_inflight_timeout("in_progress", NOW - timedelta(seconds=11), now=NOW)
    assert not is_inflight_timeout("in_progress", NOW - timedelta(seconds=9), now=NOW)


def test_pending_expire_unchanged_by_day45() -> None:
    """Day 41 的 pending→expired 邏輯不受 Day 45 影響。"""
    a = FakeApproval(status="pending", created_at=NOW - timedelta(seconds=301))
    assert evaluate_approval_state(a, now=NOW) is ApprovalState.EXPIRED
    settled = settle_if_expired(a, now=NOW)
    assert settled is True
    assert a.reviewed_by == "system:expired"


def test_shared_now_prevents_evaluate_settle_desync() -> None:
    """
    Regression(套用前 review 抓到):evaluate 與 settle 必須共用同一個 now。
    不共用時,邊界上 evaluate 可判 EXPIRED 而 settle 用更早的 now 不寫回,
    造成「判定說過期、DB 還 pending」的脫節。共用 now 消除此 race。
    """
    a = _aged(301)  # 相對 NOW 已過期(TTL=300)
    # 共用 NOW:評估過期 → 寫回 expired,一致
    assert evaluate_approval_state(a, now=NOW) is ApprovalState.EXPIRED
    assert settle_if_expired(a, now=NOW) is True
    assert a.status == "expired"

    # 反證:不共用(settle 用更早的 now)→ 脫節重現
    b = _aged(301)
    assert evaluate_approval_state(b, now=NOW) is ApprovalState.EXPIRED
    earlier = NOW - timedelta(seconds=2)
    assert settle_if_expired(b, now=earlier) is False   # settle 認為沒過期,不寫
    assert b.status == "pending"                         # 脫節:DB 與評估不一致
