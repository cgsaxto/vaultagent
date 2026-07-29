"""Text embedding using Gemini API (google.genai, migrated from google.generativeai).

All implementation lives in gemini_client; this module re-exports for
backward compatibility — ingest.py / search.py / db/models.py import unchanged.
"""
from vaultagent.rag.gemini_client import (  # noqa: F401
    EMBED_DIM,
    EMBED_MODEL,
    _normalize,
    embed_batch,
    embed_text,
    get_gemini_client,
)

__all__ = ["EMBED_DIM", "EMBED_MODEL", "embed_text", "embed_batch", "get_gemini_client"]
