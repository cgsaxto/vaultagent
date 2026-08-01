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
from vaultagent.security.audit import SecurityAuditBuffer
from vaultagent.security.permissions import DEFAULT_SESSION
from vaultagent.security.tool_auditor import ToolAuditor
from vaultagent.tools import build_default_registry


def _explicit_state_value(state: Any, name: str, default: Any = None) -> Any:
    """Read app state without letting a MagicMock invent missing attributes."""
    backing = getattr(state, "_state", None)
    if isinstance(backing, dict) and name in backing:
        return backing[name]
    namespace = getattr(state, "__dict__", {})
    return namespace.get(name, default) if isinstance(namespace, dict) else default


def build_request_security(
    request: Request,
) -> tuple[Any, ToolAuditor | None, SecurityAuditBuffer]:
    """Build request-isolated L2 state while reusing provider clients."""
    state = request.app.state
    audit_buffer = SecurityAuditBuffer()
    scanner = _explicit_state_value(state, "scanner")
    if scanner is not None:
        auditor = ToolAuditor(
            scanner,
            event_sink=audit_buffer,
            gate2a_covered_tools=frozenset({"retrieve"}),
        )
        registry = build_default_registry(
            session_maker=_explicit_state_value(state, "sessionmaker"),
            auditor=auditor,
            read_file_root=_explicit_state_value(state, "read_file_root", "data"),
        )
        return registry, auditor, audit_buffer

    # Compatibility path for focused tests and embedders that inject a registry.
    return (
        _explicit_state_value(state, "registry"),
        _explicit_state_value(state, "auditor"),
        audit_buffer,
    )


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
    registry, auditor, audit_buffer = build_request_security(request)
    persistence = PersistenceObserver(security_audit=audit_buffer)
    agent = Agent(
        client=state.anthropic_client,
        model=state.model,
        system_prompt=state.system_prompt,
        tools=registry,
        capabilities=DEFAULT_SESSION,  # Day 23: 傳入權限 session
        cache_tools_breakpoint_enabled=(
            state.prompt_cache_tools_breakpoint_enabled
        ),
        observers=[LoggingObserver(), persistence],
        auditor=auditor,
        verifier=_explicit_state_value(state, "verifier"),
        audit_sink=audit_buffer,
        trace=trace if trace is not None else _NullTrace(),  # Day 43: observability
    )
    return agent, persistence


def get_agent(request: Request) -> Agent:
    """Build a fresh Agent and security/tool state per request.

    Per loop.py's contract, an Agent owns one conversation's message history,
    so it must NOT be shared across requests. Provider clients remain shared;
    the registry, auditor, and audit buffer are request-local.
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
