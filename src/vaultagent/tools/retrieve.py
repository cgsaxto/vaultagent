"""retrieve tool：把 RAG 檢索包成 agent 可呼叫的 tool。

第一個 I/O-bound + 有狀態依賴（DB session）的 tool。用 closure 包
session_maker，對外 handler 介面與其他 tool 一致（接 **input → 回字串），
session 藏在 closure 裡，dispatcher 不需要學會傳 session。

Day 32a — Gate 2a 接入：
    factory 接受可選的 auditor 參數，closure 捕獲後在 _vector_search 之後、
    format_context 之前逐 chunk 過 filter_chunks。
    - dispatcher 以 request-local ContextVar 綁定 tool_use_id，Gate 2a 的
      audit event 因此能與同一輪 tool call 正確關聯。
    - auditor=None 保持向後相容，所有既有呼叫無需改動。
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from vaultagent.rag.search import search, format_context
from vaultagent.security.permissions import Scope
from vaultagent.security.tool_auditor import ToolAuditor
from vaultagent.tools.registry import Tool


def make_retrieve_tool(
    session_maker: async_sessionmaker[AsyncSession],
    auditor: ToolAuditor | None = None,   # Gate 2a 注入點；None = 停用，向後相容
) -> Tool:
    """工廠：closure 綁定 session_maker（+ 可選 auditor），回傳 async retrieve Tool。"""

    async def _retrieve(query: str) -> str:
        # 每次呼叫開一個 short-lived session：tool 自負其資源生命週期，
        # 用完即關，不持有跨呼叫的 session（避免連線懸著）
        async with session_maker() as session:
            hits = await search(session, query)

        # Gate 2a：逐 chunk 過 ToolAuditor，毒 chunk 在進 Agent context 前丟棄。
        # dispatcher 已在 request-local auditor 上綁定真實 tool_use_id。
        if auditor is not None:
            hits = await auditor.filter_chunks(
                hits, tool_use_id=auditor.current_tool_use_id
            )

        return format_context(hits)

    return Tool(
        name="retrieve",
        description=(
            "Search the knowledge base for relevant documents. Use this when "
            "the user asks about project-specific information, documentation, "
            "or facts you don't already know. Pass a natural-language search "
            "query describing what you're looking for. Do NOT use for general "
            "knowledge or arithmetic."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Natural-language search query.",
                }
            },
            "required": ["query"],
        },
        handler=_retrieve,
        is_async=True,  # ← 走 execute_async 路徑
        scopes=frozenset({Scope.EXTERNAL_API}),  # Day 22: 走 embedding API（外部）
    )
