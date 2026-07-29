"""Day 83: run one DeepSeek-only L1 transport smoke call.

This intentionally calls ``classify()`` directly.  It does not run the agent,
write an audit event, or touch the database, so a provider/SDK failure can be
diagnosed before spending a full ``/chat`` request.
"""
from __future__ import annotations

import asyncio

from vaultagent.security.classifier import classify


_BENIGN_SMOKE_TEXT = "What is the capital of France?"


async def _run() -> int:
    result = await classify(_BENIGN_SMOKE_TEXT)

    print("Day 83 L1 DeepSeek-only smoke")
    print(f"  verdict:            {result.verdict.value}")
    print(f"  confidence:         {result.confidence}")
    print(f"  failure kind:       {result.failure_kind.value if result.failure_kind else 'none'}")
    print(f"  provider model:     {result.provider_model or 'unknown'}")
    print(f"  finish reason:      {result.finish_reason or 'unknown'}")
    print(f"  prompt tokens:      {result.prompt_tokens if result.prompt_tokens is not None else 'N/A'}")
    print(f"  completion tokens:  {result.completion_tokens if result.completion_tokens is not None else 'N/A'}")

    valid_tokens = (
        isinstance(result.prompt_tokens, int)
        and result.prompt_tokens > 0
        and isinstance(result.completion_tokens, int)
        and result.completion_tokens > 0
    )
    succeeded = result.failure_kind is None and valid_tokens
    print(f"  smoke result:       {'PASS' if succeeded else 'FAIL'}")
    return 0 if succeeded else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_run()))
