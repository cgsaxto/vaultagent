"""Tool registry: schemas, capability metadata, and safe execution wrappers."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from vaultagent.security.permissions import Scope


@dataclass
class Tool:
    """A registered tool. Holds metadata + the function to execute."""
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: Callable[..., Any]
    is_async: bool = False   # ← 新增，預設 False；calculator/read_file 不用動
    # Day 22 新增：這個工具需要的 scope。預設 SYSTEM（最嚴格）——
    # 強迫每個工具明確宣告自己要什麼，忘了宣告的工具預設沒人能呼叫（fail-safe）。
    scopes: frozenset[Scope] = field(default_factory=lambda: frozenset({Scope.SYSTEM}))
    # Day 24 新增：這個工具是否需要人工批准（human-in-the-loop）
    requires_approval: bool = False

    def to_anthropic_schema(self) -> dict[str, Any]:
        """Convert to the format Anthropic's API expects in `tools=[...]`."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


@dataclass
class ToolRegistry:
    """Holds tools; the Agent enforces each tool's declared capability scopes."""
    _tools: dict[str, Tool] = field(default_factory=dict)

    def register(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Tool {tool.name!r} already registered")
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool:
        if name not in self._tools:
            raise KeyError(f"Tool {name!r} not registered")
        return self._tools[name]

    def all_schemas(self) -> list[dict[str, Any]]:
        """Return all tool schemas for passing to Anthropic API."""
        return [t.to_anthropic_schema() for t in self._tools.values()]

    def execute(self, name: str, tool_input: dict[str, Any]) -> str:
        """Execute a tool. Always returns a string (Anthropic expects str content).

        On error, returns the error message instead of raising — so Claude
        can see what went wrong and decide next steps.
        """
        try:
            return self.execute_checked(name, tool_input)
        except Exception as e:
            return f"Error executing {name}: {type(e).__name__}"

    def execute_checked(self, name: str, tool_input: dict[str, Any]) -> str:
        """Execute synchronously and propagate failure to trusted orchestrators."""
        tool = self.get(name)
        return str(tool.handler(**tool_input))

    async def execute_async(self, name: str, tool_input: dict[str, Any]) -> str:
        """Async twin of execute(): awaits an async handler.

        Same contract as execute() — always returns a string, converts errors
        to a string rather than raising. Use for tools whose handler is a
        coroutine (Tool.is_async=True).
        """
        try:
            return await self.execute_async_checked(name, tool_input)
        except Exception as e:
            return f"Error executing {name}: {type(e).__name__}"

    async def execute_async_checked(
        self, name: str, tool_input: dict[str, Any]
    ) -> str:
        """Execute asynchronously and propagate failure to trusted orchestrators."""
        tool = self.get(name)
        return str(await tool.handler(**tool_input))
