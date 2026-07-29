"""VaultAgent CLI — chat with the agent in the terminal.

Run with: python -m vaultagent.main
Exit with: Ctrl-C, Ctrl-D, or type 'exit'.
"""
from __future__ import annotations

import asyncio
import sys

from anthropic import AsyncAnthropic

from vaultagent.agent.loop import Agent
from vaultagent.config import settings
from vaultagent.tools import build_default_registry


def main() -> int:
    # Use AsyncAnthropic to match the async Agent.run()
    client = AsyncAnthropic(
        api_key=settings.anthropic_api_key.get_secret_value(),
        base_url=settings.anthropic_base_url,
    )
    registry = build_default_registry(read_file_root=settings.read_file_allowed_root)

    agent = Agent(
        client=client,
        model=settings.anthropic_model,
        system_prompt=settings.system_prompt,
        tools=registry,
        max_tokens=1024,
        cache_tools_breakpoint_enabled=(
            settings.prompt_cache_tools_breakpoint_enabled
        ),
    )

    print("VaultAgent CLI — type 'exit' or Ctrl-D to quit.\n")
    while True:
        try:
            user_input = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0

        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit"}:
            return 0

        try:
            result = asyncio.run(agent.run(user_input))
        except Exception as e:
            print(f"[agent error] {type(e).__name__}: {e}\n")
            continue

        print(f"\nagent> {result.reply}\n")


if __name__ == "__main__":
    sys.exit(main())
