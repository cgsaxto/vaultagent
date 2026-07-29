"""Tool package — exposes a factory for the default ToolRegistry.

Day 5 scope: register all three Day-5 tools.
Later days will add more (search_knowledge_base in Day 17, etc).
Day 32a: build_default_registry 接受可選 auditor，傳給 make_retrieve_tool 啟用 Gate 2a。
"""
from __future__ import annotations

from pathlib import Path

from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from vaultagent.security.tool_auditor import ToolAuditor
from vaultagent.tools.calculator import calculator_tool
from vaultagent.tools.demo_tool import mark_sensitive_demo_tool
from vaultagent.tools.file_tool import make_read_file_tool
from vaultagent.tools.registry import ToolRegistry
from vaultagent.tools.send_email_tool import send_email_tool
from vaultagent.tools.time_tool import get_current_time_tool


def build_default_registry(
    session_maker: async_sessionmaker[AsyncSession] | None = None,
    auditor: ToolAuditor | None = None,   # Gate 2a 注入點；None = 停用，向後相容
    read_file_root: str | Path = Path("data"),
) -> ToolRegistry:
    """Build a ToolRegistry with all default tools registered.

    Args:
        session_maker: Optional DB session maker. If provided, registers the
            retrieve tool (Day 17+). If None, skips retrieve (for CLI/tests
            that don't need DB-backed tools).
        auditor: Optional ToolAuditor. If provided (with session_maker), wires
            Gate 2a into the retrieve tool — poisoned chunks are dropped before
            they enter the Agent's context. If None, Gate 2a is disabled.
        read_file_root: Only files resolving below this directory can be read
            by the ``read_file`` tool.
    """
    registry = ToolRegistry()
    registry.register(get_current_time_tool)
    registry.register(calculator_tool)
    registry.register(make_read_file_tool(read_file_root))
    registry.register(mark_sensitive_demo_tool)  # Day 23: 測試權限 enforcement
    registry.register(send_email_tool)  # Day 24: 測試 HITL approval

    # Day 17+: register retrieve tool if session_maker provided
    # Day 32a: pass auditor to enable Gate 2a chunk filtering
    if session_maker is not None:
        from vaultagent.tools.retrieve import make_retrieve_tool
        registry.register(make_retrieve_tool(session_maker, auditor=auditor))

    return registry
