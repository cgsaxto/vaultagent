"""
Day 35 — Gemini SDK 遷移對照 + 共用 client 工廠
===============================================

google.generativeai(已停止支援)→ google.genai(GA)

安裝:
    uv add google-genai
    uv remove google-generativeai   # 確認沒有其他地方還 import 舊的再移除

四個關鍵 API 差異(官方遷移指南確認):
    1. client 顯式化:genai.configure() + GenerativeModel() → genai.Client()
    2. embedding:genai.embed_content(model='models/X', content=...)
                  → client.models.embed_content(model='X', contents=...)
       (model 前綴 models/ 拿掉、content→contents、結果在 response.embeddings)
    3. async:client.aio.models.generate_content(...)  (L3 用)
    4. JSON:可傳 pydantic class 當 response_schema,SDK 自動 parse 回 response.parsed
"""

from __future__ import annotations

import math
from functools import lru_cache

from google import genai
from google.genai import types

from vaultagent.config import settings  # 對齊你的 pydantic-settings


# ─────────────────────────────────────────────────────────────────────────────
# 共用 Gemini client 工廠
# embed.py 和 L3 verifier 都用這一個,避免兩套初始化邏輯(Day 35 的核心目的)。
# 顯式傳 api_key 而非依賴 GEMINI_API_KEY 環境變數魔法 —— 避免變數名不一致的隱性 bug。
# ─────────────────────────────────────────────────────────────────────────────
@lru_cache(maxsize=1)
def get_gemini_client() -> genai.Client:
    """單例 Gemini client。embedding 與 L3 共用。"""
    # pydantic-settings case_sensitive=False:.env 的 GEMINI_API_KEY 對應
    # 小寫屬性 gemini_api_key;且為 SecretStr,需 .get_secret_value()。
    return genai.Client(api_key=settings.gemini_api_key.get_secret_value())


# ─────────────────────────────────────────────────────────────────────────────
# Embedding — 遷移自 embed.py(embed.py 現在 re-export 本檔,caller 零改動)
# ─────────────────────────────────────────────────────────────────────────────
EMBED_MODEL = "gemini-embedding-001"   # 前綴 models/ 拿掉
EMBED_DIM = 768                        # 降維控制(對齊你既有 pgvector 維度)


def _normalize(vec: list[float]) -> list[float]:
    """Normalize vector to unit length.

    Required when using output_dimensionality with gemini-embedding-001.
    """
    norm = math.sqrt(sum(x * x for x in vec))
    return [x / norm for x in vec] if norm > 0 else vec


async def embed_text(text: str, *, is_query: bool = False) -> list[float]:
    """
    單筆 embedding。保留兩個關鍵參數(漏掉會讓 RAG 向量品質靜默降級):
    - task_type:非對稱檢索,query 與 document 用不同策略,相似度才準
    - output_dimensionality:降維到 EMBED_DIM,對齊既有 pgvector 維度
    async 走 client.aio.models,維持 RAG pipeline 的 async 鏈不斷。
    """
    client = get_gemini_client()
    response = await client.aio.models.embed_content(
        model=EMBED_MODEL,
        contents=text,
        config=types.EmbedContentConfig(
            task_type="retrieval_query" if is_query else "retrieval_document",
            output_dimensionality=EMBED_DIM,
        ),
    )
    return _normalize(response.embeddings[0].values)


async def embed_batch(
    texts: list[str], *, is_query: bool = False
) -> list[list[float]]:
    """批次 embedding —— contents 收 list。同樣帶 task_type + 降維。"""
    client = get_gemini_client()
    response = await client.aio.models.embed_content(
        model=EMBED_MODEL,
        contents=texts,
        config=types.EmbedContentConfig(
            task_type="retrieval_query" if is_query else "retrieval_document",
            output_dimensionality=EMBED_DIM,
        ),
    )
    return [_normalize(e.values) for e in response.embeddings]
