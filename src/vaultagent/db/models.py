import uuid
from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from vaultagent.db.base import Base
from vaultagent.rag.embed import EMBED_DIM


def _uuid_pk() -> Mapped[uuid.UUID]:
    """UUID 主鍵。ID 在 Python 端 __init__ 時生成（見 Base init event）。

    SQLAlchemy 2.0 的 `default=` 在 flush 時才執行，不是 construct 時。
    我們需要 construct 後立即有 id（用於 structlog bind、blocked response 等），
    所以在 Base 的 init event 裡手動賦值（見 base.py）。
    server_default 保留給繞過 ORM 的直接 insert。
    """
    return mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )


def _created_at() -> Mapped[datetime]:
    """共用的 timezone-aware 建立時間欄位。"""
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = _created_at()
    # ⚠️ 不能叫 `metadata`——那是 Base 的保留屬性。屬性名用 `meta`，DB 欄位名仍叫 metadata
    meta: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, server_default=text("'{}'::jsonb")
    )

    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.created_at",
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = _uuid_pk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(32))  # "user" | "assistant"
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _created_at()

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")
    tool_calls: Mapped[list["ToolCall"]] = relationship(
        back_populates="message", cascade="all, delete-orphan"
    )


class ToolCall(Base):
    __tablename__ = "tool_calls"

    id: Mapped[uuid.UUID] = _uuid_pk()
    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), index=True
    )
    tool_name: Mapped[str] = mapped_column(String(255))
    input: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)  # 直接用 input 作為屬性名
    output: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32))  # "ok" | "error"
    latency_ms: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = _created_at()

    message: Mapped["Message"] = relationship(back_populates="tool_calls")


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[uuid.UUID] = _uuid_pk()
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb")
    )
    actor: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = _created_at()
    # Tamper-evident SHA-256 hash chain fields (nullable for pre-migration rows)
    chain_seq: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    prev_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    entry_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = _uuid_pk()
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBED_DIM), nullable=False)
    meta: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = _created_at()


class PendingApproval(Base):
    """Day 24: 待批准的工具呼叫（human-in-the-loop）。

    當 agent 遇到 requires_approval=True 的工具時，凍結執行狀態：
    - 儲存完整對話歷史（messages_snapshot）
    - 記錄待執行的工具 call（tool_name + tool_input + tool_use_id）
    - 等待 admin 批准或拒絕

    批准後：復原 messages → 執行工具 → 續跑 agent loop
    拒絕：標記 status=rejected，不續跑
    """

    __tablename__ = "pending_approvals"

    id: Mapped[uuid.UUID] = _uuid_pk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )

    # 凍結的工具呼叫資訊
    tool_name: Mapped[str] = mapped_column(String(255))
    tool_input: Mapped[dict[str, Any]] = mapped_column(JSONB)
    tool_use_id: Mapped[str] = mapped_column(String(255))  # Anthropic tool_use block id

    # 凍結的對話歷史（用於續跑）
    messages_snapshot: Mapped[list[dict]] = mapped_column(JSONB)

    # 狀態機
    status: Mapped[str] = mapped_column(
        String(32), server_default=text("'pending'"), index=True
    )  # pending | approved | rejected | expired

    # 可觀測性：跨 trace 連結（Day 44）
    trace_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # 審計欄位
    created_at: Mapped[datetime] = _created_at()
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reviewed_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Day 45: fence timestamp — inflight TTL 從此時刻算起（非 created_at）
    fenced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # 關聯
    conversation: Mapped["Conversation"] = relationship()
