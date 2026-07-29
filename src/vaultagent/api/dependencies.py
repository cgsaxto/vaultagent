"""FastAPI dependencies for VaultAgent.

Dependencies are functions that FastAPI calls before your endpoint handler.
They're the right place to build per-request objects (like Agent instances)
from shared app state (like the client and registry).
"""
from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from vaultagent.agent.loop import Agent
from vaultagent.agent.observers_impl import LoggingObserver, PersistenceObserver
from vaultagent.observability.tracing import _NullTrace
from vaultagent.security.permissions import DEFAULT_SESSION


def build_agent_with_observer(
    request: Request,
    trace: Any = None,
) -> tuple[Agent, PersistenceObserver]:
    """Build a fresh Agent per request with observers attached.

    Returns both the agent and the PersistenceObserver so the endpoint can
    drain() the buffered tool calls and write them in the same transaction.

    trace: optional Langfuse trace handle (Day 43). Defaults to _NullTrace.
    """
    state = request.app.state
    persistence = PersistenceObserver()
    agent = Agent(
        client=state.anthropic_client,
        model=state.model,
        system_prompt=state.system_prompt,
        tools=state.registry,
        capabilities=DEFAULT_SESSION,  # Day 23: 傳入權限 session
        cache_tools_breakpoint_enabled=(
            state.prompt_cache_tools_breakpoint_enabled
        ),
        observers=[LoggingObserver(), persistence],
        auditor=getattr(state, "auditor", None),  # Day 32b: Gate 2b
        verifier=getattr(state, "verifier", None),  # Day 60: L3 output verification
        trace=trace if trace is not None else _NullTrace(),  # Day 43: observability
    )
    return agent, persistence


def get_agent(request: Request) -> Agent:
    """Build a fresh Agent per request, reusing the shared client + registry.

    Per loop.py's contract, an Agent owns one conversation's message history,
    so it must NOT be shared across requests. The expensive, stateless pieces
    (async client + tool registry) are built once in lifespan and reused here.
    """
    agent, _ = build_agent_with_observer(request)
    return agent


async def get_session(request: Request) -> AsyncGenerator[AsyncSession | None, None]:
    """Yield a per-request DB session, cleaned up automatically.

    Returns None if database is not configured (testing/demo mode).
    """
    sessionmaker = request.app.state.sessionmaker
    if sessionmaker is None:
        yield None
        return
    async with sessionmaker() as session:
        yield session
