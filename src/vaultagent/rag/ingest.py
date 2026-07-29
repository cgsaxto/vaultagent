"""Ingestion pipeline：檔案 → chunk → embedding → documents 表。"""
from pathlib import Path

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from vaultagent.db.models import Document
from vaultagent.rag.chunk import chunk_text
from vaultagent.rag.embed import embed_text

log = structlog.get_logger()


async def ingest_file(session: AsyncSession, path: Path) -> int:
    """讀一個檔 → 切 chunk → 對每個 chunk 算 embedding → 寫入 documents 表。

    回傳寫入的 chunk 數。embedding 用 is_query=False（這是「文件」，非查詢）。
    """
    text = path.read_text(encoding="utf-8")
    chunks = chunk_text(text)

    if not chunks:
        log.warning("ingest.empty_file", path=str(path))
        return 0

    log.info("ingest.start", path=str(path), chunks=len(chunks))

    docs: list[Document] = []
    for idx, chunk in enumerate(chunks):
        embedding = await embed_text(chunk, is_query=False)
        docs.append(
            Document(
                content=chunk,
                embedding=embedding,
                meta={"source": path.name, "chunk_index": idx},
            )
        )

    session.add_all(docs)
    await session.commit()

    log.info("ingest.done", path=str(path), chunks_written=len(docs))
    return len(docs)
