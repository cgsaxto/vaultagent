"""add fenced_at to pending_approvals (Day 45 fence state machine)

Revision ID: d45f3c8a1b2e
Revises: c3d4e5f6a7b8
Create Date: 2026-06-13 00:00:00.000000

status 欄位已是 String(32)，不是 DB enum，故新增 in_progress/failed 值
不需要 schema change。只需補 fenced_at timestamp 欄位。
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd45f3c8a1b2e'
down_revision: Union[str, None] = 'c3d4e5f6a7b8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'pending_approvals',
        sa.Column('fenced_at', sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('pending_approvals', 'fenced_at')
