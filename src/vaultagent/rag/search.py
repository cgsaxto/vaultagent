"""向量檢索：query → embedding → cosine top-k。"""
from dataclasses import dataclass

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from vaultagent.db.models import Document
from vaultagent.rag.embed import embed_text

log = structlog.get_logger()

DEFAULT_TOP_K = 4   # 餵回 agent 的 chunk 數；小而精，別塞爆 context


@dataclass
class SearchHit:
    """一個檢索命中。distance 越小越相似（cosine 距離，0=完全相同）。"""
    content: str
    source: str
    chunk_index: int
    distance: float


async def search(
    session: AsyncSession,
    query: str,
    *,
    top_k: int = DEFAULT_TOP_K,
) -> list[SearchHit]:
    """對 query 做向量檢索，回傳 top_k 個最相似的 chunk。

    query embedding 用 is_query=True（retrieval_query task_type，
    對應 Day 15 留好的非對稱檢索介面）。
    """
    query_vec = await embed_text(query, is_query=True)   # ← 查詢向量

    # <=> 是 pgvector 的 cosine 距離運算子，對應 HNSW 的 vector_cosine_ops
    distance = Document.embedding.cosine_distance(query_vec)

    stmt = (
        select(
            Document.content,
            Document.meta,
            distance.label("distance"),
        )
        .order_by(distance)      # 距離升冪 = 最相似在前；HNSW index 在此被使用
        .limit(top_k)
    )

    result = await session.execute(stmt)
    rows = result.all()

    hits = [
        SearchHit(
            content=row.content,
            source=row.meta.get("source", "unknown"),
            chunk_index=row.meta.get("chunk_index", -1),
            distance=row.distance,
        )
        for row in rows
    ]
    log.info("search.done", query_len=len(query), hits=len(hits))
    return hits


def format_context(hits: list[SearchHit]) -> str:
    """把檢索命中組成餵回 agent 的 context 區塊。

    每段標註來源（source#chunk_index），讓 agent / 之後的 citation
    能回溯出處——Day 16 存的 meta 在這裡第二次回報。
    """
    if not hits:
        return "（無相關文件）"

    blocks = [
        f"[來源: {h.source}#{h.chunk_index}]\n{h.content}"
        for h in hits
    ]
    return "\n\n---\n\n".join(blocks)
