"""add tamper-evident SHA-256 hash chain columns to audit_log

Revision ID: e7a1b2c3d4f5
Revises: d45f3c8a1b2e
Create Date: 2026-11-29 00:00:00.000000

Adds nullable ``chain_seq``, ``prev_hash``, and ``entry_hash`` columns to
``audit_log`` so existing pre-upgrade rows remain intact while newly persisted
audit entries can be cryptographically linked and forensically verified.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e7a1b2c3d4f5"
down_revision: Union[str, None] = "d45f3c8a1b2e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("audit_log", sa.Column("chain_seq", sa.Integer(), nullable=True))
    op.add_column("audit_log", sa.Column("prev_hash", sa.String(64), nullable=True))
    op.add_column("audit_log", sa.Column("entry_hash", sa.String(64), nullable=True))
    op.create_index("ix_audit_log_chain_seq", "audit_log", ["chain_seq"], unique=False)
    op.create_index("ix_audit_log_entry_hash", "audit_log", ["entry_hash"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_audit_log_entry_hash", table_name="audit_log")
    op.drop_index("ix_audit_log_chain_seq", table_name="audit_log")
    op.drop_column("audit_log", "entry_hash")
    op.drop_column("audit_log", "prev_hash")
    op.drop_column("audit_log", "chain_seq")
