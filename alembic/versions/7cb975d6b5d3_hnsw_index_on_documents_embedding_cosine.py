"""hnsw index on documents.embedding (cosine)

Revision ID: 7cb975d6b5d3
Revises: f63c997ffd41
Create Date: 2026-06-01 20:36:35.479498

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7cb975d6b5d3'
down_revision: Union[str, Sequence[str], None] = 'f63c997ffd41'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # HNSW index，cosine 運算子類（對應 Day 15 的 L2 normalize）
    # m / ef_construction 用 pgvector 預設（m=16, ef_construction=64）——
    # MVP 資料量小，預設夠好，別過早調參
    op.create_index(
        "ix_documents_embedding_hnsw",
        "documents",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_with={"m": 16, "ef_construction": 64},
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_documents_embedding_hnsw", table_name="documents")
