"""Temporary Day 4 smoke test — verify the loop works without real tools."""
from vaultagent.agent.loop import Agent
from vaultagent.client import create_anthropic_client
from vaultagent.config import settings
from vaultagent.tools.registry import ToolRegistry


def main() -> None:
    client = create_anthropic_client()  # 使用工廠函數，自動配置中繼站
    registry = ToolRegistry()  # 空的,沒有工具

    agent = Agent(
        client=client,
        model="claude-sonnet-4-6",
        system_prompt="You are VaultAgent, a security-focused AI assistant. Be concise.",
        tools=registry,
        cache_tools_breakpoint_enabled=(
            settings.prompt_cache_tools_breakpoint_enabled
        ),
    )

    reply = agent.run("用一句話介紹 prompt injection。")
    print(f"\n=== Agent reply ===\n{reply}")


if __name__ == "__main__":
    main()
