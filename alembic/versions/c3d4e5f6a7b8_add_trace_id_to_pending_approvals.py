"""add trace_id to pending_approvals

Revision ID: c3d4e5f6a7b8
Revises: fbc072c857bd
Create Date: 2026-06-12 00:00:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c3d4e5f6a7b8'
down_revision: Union[str, None] = 'fbc072c857bd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'pending_approvals',
        sa.Column('trace_id', sa.String(255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('pending_approvals', 'trace_id')
