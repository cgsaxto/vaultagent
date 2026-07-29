"""add pending_approvals table

Revision ID: fbc072c857bd
Revises: 7cb975d6b5d3
Create Date: 2026-06-04 14:20:49.296543

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fbc072c857bd'
down_revision: Union[str, Sequence[str], None] = '7cb975d6b5d3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'pending_approvals',
        sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('conversation_id', sa.UUID(), nullable=False),
        sa.Column('tool_name', sa.String(length=255), nullable=False),
        sa.Column('tool_input', sa.dialects.postgresql.JSONB(), nullable=False),
        sa.Column('tool_use_id', sa.String(length=255), nullable=False),
        sa.Column('messages_snapshot', sa.dialects.postgresql.JSONB(), nullable=False),
        sa.Column('status', sa.String(length=32), server_default=sa.text("'pending'"), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('reviewed_by', sa.String(length=255), nullable=True),
        sa.ForeignKeyConstraint(['conversation_id'], ['conversations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_pending_approvals_conversation_id'), 'pending_approvals', ['conversation_id'], unique=False)
    op.create_index(op.f('ix_pending_approvals_status'), 'pending_approvals', ['status'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_pending_approvals_status'), table_name='pending_approvals')
    op.drop_index(op.f('ix_pending_approvals_conversation_id'), table_name='pending_approvals')
    op.drop_table('pending_approvals')
