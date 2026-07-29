# tests/conftest.py
"""Shared pytest fixtures for VaultAgent tests.

Day 6 scope: minimal fixtures for unit-testing the agent loop and tools.
Day 13 scope: API testing fixtures with mock agent and session.
"""
from __future__ import annotations

import os
import uuid
from dataclasses import dataclass, field
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

# The default suite is contractually offline.  Disable tracing before any
# VaultAgent module import can initialize it from local .env credentials,while
# still allowing an explicitly exported LANGFUSE_ENABLED=true for integration
# benchmarks that intentionally verify real traces.
os.environ.setdefault("LANGFUSE_ENABLED", "false")

from vaultagent.agent.loop import Agent, AgentResult
from vaultagent.tools.registry import Tool, ToolRegistry
from vaultagent.api.app import create_app
from vaultagent.api.dependencies import get_session
import vaultagent.api.routers.chat as chat_module


# ---------- Mock Anthropic response builders ----------

@dataclass
class FakeTextBlock:
    """Mimics anthropic.types.TextBlock."""
    text: str
    type: str = "text"


@dataclass
class FakeToolUseBlock:
    """Mimics anthropic.types.ToolUseBlock."""
    id: str
    name: str
    input: dict[str, Any]
    type: str = "tool_use"


@dataclass
class FakeResponse:
    """Mimics anthropic.types.Message (the response from messages.create)."""
    content: list[Any]
    stop_reason: str
    usage: Any = field(default_factory=lambda: MagicMock(input_tokens=100, output_tokens=50))


def make_text_response(text: str, stop_reason: str = "end_turn") -> FakeResponse:
    """Build a fake response that has a single text block."""
    return FakeResponse(
        content=[FakeTextBlock(text=text)],
        stop_reason=stop_reason,
    )


def make_tool_use_response(
    tool_uses: list[tuple[str, str, dict]],
    text: str = "",
) -> FakeResponse:
    """Build a fake response with one or more tool_use blocks.

    tool_uses: list of (id, name, input) tuples.
    text: optional text block to include before the tool_use blocks.
    """
    content: list[Any] = []
    if text:
        content.append(FakeTextBlock(text=text))
    for tu_id, tu_name, tu_input in tool_uses:
        content.append(FakeToolUseBlock(id=tu_id, name=tu_name, input=tu_input))
    return FakeResponse(content=content, stop_reason="tool_use")


# ---------- Fixtures ----------

@pytest.fixture
def empty_registry() -> ToolRegistry:
    """A registry with no tools — used when testing the loop in isolation."""
    return ToolRegistry()


@pytest.fixture
def echo_registry() -> ToolRegistry:
    """A registry with a single 'echo' tool — returns its input verbatim."""
    registry = ToolRegistry()
    registry.register(Tool(
        name="echo",
        description="Echo back the input string.",
        input_schema={
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
        handler=lambda text: text,
    ))
    return registry


@pytest.fixture
def mock_client():
    """An AsyncMock that mimics anthropic.AsyncAnthropic.

    Test code sets client.messages.create.side_effect = [resp1, resp2, ...]
    to script the sequence of responses across loop iterations.

    The create method is an AsyncMock because Agent.run() awaits it.
    """
    client = MagicMock()
    client.messages.create = AsyncMock()
    return client


@pytest.fixture
def make_agent(mock_client):
    """Factory: build an Agent with the given registry and the mock client."""
    from vaultagent.security.permissions import DEFAULT_SESSION

    def _make(registry: ToolRegistry, max_tokens: int = 1024) -> Agent:
        return Agent(
            client=mock_client,
            model="claude-sonnet-4-6",
            system_prompt="test system prompt",
            tools=registry,
            capabilities=DEFAULT_SESSION,  # Day 23: 添加权限参数
            max_tokens=max_tokens,
        )
    return _make


# ---------- API testing fixtures (Day 13) ----------

def _make_mock_session():
    """Build an async session stand-in that records ORM operations."""
    added_objects = []

    def fake_add(obj):
        added_objects.append(obj)

    async def fake_flush():
        # Simulate DB assigning IDs to new objects
        for obj in added_objects:
            if not hasattr(obj, 'id') or obj.id is None:
                obj.id = uuid.uuid4()

    async def fake_get(model_class, id_val):
        # Find object in added_objects
        for obj in added_objects:
            if isinstance(obj, model_class) and obj.id == id_val:
                return obj
        return None

    session = MagicMock()
    session.add = MagicMock(side_effect=fake_add)
    session.flush = AsyncMock(side_effect=fake_flush)
    session.get = AsyncMock(side_effect=fake_get)
    session.execute = AsyncMock(return_value=MagicMock())
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.added_objects = added_objects
    return session


@pytest.fixture
def mock_session():
    """Request-path async session stand-in."""
    return _make_mock_session()


@pytest.fixture
def mock_session_factory():
    """Fresh-session factory used by the independent L1 transaction."""
    observation_session = _make_mock_session()
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=observation_session)
    context.__aexit__ = AsyncMock(return_value=False)
    factory = MagicMock(return_value=context)
    factory.session = observation_session
    return factory


@pytest.fixture
def make_client(mock_session, mock_session_factory, monkeypatch):
    """工廠:給定 agent 行為,回一個 (client, mock_session, persistence) 。

    用法:
        client, sess, _ = make_client(reply="42")
        client, sess, _ = make_client(error=MaxIterationsExceeded("loop"))
    """
    from vaultagent.agent.observers_impl import PersistenceObserver

    def _build(reply: str = "42", iterations: int = 1,
               stop_reason: str = "end_turn", error: Exception | None = None,
               stream_events: list | None = None,
               stream_error: Exception | None = None):
        fake_agent = MagicMock()
        if error is not None:
            fake_agent.run = AsyncMock(side_effect=error)
        else:
            fake_agent.run = AsyncMock(return_value=AgentResult(
                reply=reply, iterations=iterations, stop_reason=stop_reason,
            ))

        # stream():async generator 替身
        if stream_events is not None or stream_error is not None:
            async def _fake_stream(_msg, conversation_id=""):
                for ev in stream_events or []:
                    yield ev
                if stream_error is not None:
                    raise stream_error
            fake_agent.stream = _fake_stream

        persistence = PersistenceObserver()

        # monkeypatch:讓 endpoint 拿到 fake agent
        monkeypatch.setattr(
            chat_module, "build_agent_with_observer",
            lambda _req, **kwargs: (fake_agent, persistence),
        )

        app = create_app()
        app.state.sessionmaker = mock_session_factory
        # override DB session 依賴 → mock
        async def fake_get_session():
            yield mock_session
        app.dependency_overrides[get_session] = fake_get_session

        transport = ASGITransport(app=app)
        client = AsyncClient(transport=transport, base_url="http://test")
        mock_session.l1_session = mock_session_factory.session
        return client, mock_session, persistence

    return _build
