"""Unit tests for the Agent loop.

We mock the Anthropic client so tests are:
  - free (no API calls)
  - fast (no network)
  - deterministic (we control what 'Claude' returns)

The fixtures in conftest.py give us:
  - mock_client: an AsyncMock whose .messages.create can be scripted
  - empty_registry / echo_registry: test registries
  - make_agent: factory to build an Agent wired to mock_client

Pattern for scripting multi-turn:
    mock_client.messages.create.side_effect = [response1, response2, ...]
    result = await agent.run("user input")
    assert mock_client.messages.create.call_count == 2
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import vaultagent.agent.loop as loop_module
from vaultagent.agent.loop import Agent, PendingApprovalRequired
from vaultagent.security.permissions import DEFAULT_SESSION, Scope
from vaultagent.tools.registry import Tool, ToolRegistry
from tests.conftest import make_text_response, make_tool_use_response, FakeResponse


# ---------- Single-turn (no tools) ----------

class TestSingleTurn:
    async def test_end_turn_first_response_returns_text(
        self, make_agent, empty_registry, mock_client
    ):
        """When Claude returns end_turn on the first call, run() returns the text."""
        mock_client.messages.create.return_value = make_text_response("hello world")
        agent = make_agent(empty_registry)

        result = await agent.run("hi")

        assert result.reply == "hello world"
        assert result.iterations == 1
        assert result.stop_reason == "end_turn"
        assert mock_client.messages.create.call_count == 1


# ---------- Prompt caching ----------

class TestPromptCaching:
    async def test_system_prompt_is_a_cacheable_content_block(
        self, make_agent, empty_registry, mock_client
    ):
        mock_client.messages.create.return_value = make_text_response("done")
        agent = make_agent(empty_registry)

        await agent.run("hi")

        assert mock_client.messages.create.call_args.kwargs["system"] == [
            {
                "type": "text",
                "text": "test system prompt",
                "cache_control": {"type": "ephemeral"},
            }
        ]

    async def test_only_last_tool_has_cache_breakpoint(self, make_agent, mock_client):
        registry = ToolRegistry()
        for name in ("first", "second", "third"):
            registry.register(Tool(
                name=name,
                description=f"The {name} tool.",
                input_schema={"type": "object", "properties": {}},
                handler=lambda: "ok",
            ))
        original_schemas = registry.all_schemas()
        mock_client.messages.create.return_value = make_text_response("done")
        agent = make_agent(registry)

        await agent.run("hi")

        tools = mock_client.messages.create.call_args.kwargs["tools"]
        assert [tool["name"] for tool in tools] == ["first", "second", "third"]
        assert ["cache_control" in tool for tool in tools] == [False, False, True]
        assert tools[-1]["cache_control"] == {"type": "ephemeral"}
        assert registry.all_schemas() == original_schemas

    @pytest.mark.parametrize("enabled", [True, False])
    async def test_tools_breakpoint_respects_feature_flag(
        self, enabled, mock_client
    ):
        registry = ToolRegistry()
        for name in ("first", "second", "third"):
            registry.register(Tool(
                name=name,
                description=f"The {name} tool.",
                input_schema={"type": "object", "properties": {}},
                handler=lambda: "ok",
            ))
        original_schemas = registry.all_schemas()
        mock_client.messages.create.return_value = make_text_response("done")
        agent = Agent(
            client=mock_client,
            model="claude-sonnet-4-6",
            system_prompt="test system prompt",
            tools=registry,
            capabilities=DEFAULT_SESSION,
            cache_tools_breakpoint_enabled=enabled,
        )

        await agent.run("hi")

        call_kwargs = mock_client.messages.create.call_args.kwargs
        tools = call_kwargs["tools"]
        assert ["cache_control" in tool for tool in tools] == (
            [False, False, True] if enabled else [False, False, False]
        )
        assert call_kwargs["system"] == [
            {
                "type": "text",
                "text": "test system prompt",
                "cache_control": {"type": "ephemeral"},
            }
        ]
        assert registry.all_schemas() == original_schemas

    async def test_cache_usage_is_logged_and_added_to_trace(
        self, empty_registry, mock_client, monkeypatch
    ):
        response = make_text_response("done")
        response.usage = SimpleNamespace(
            input_tokens=120,
            output_tokens=30,
            cache_creation_input_tokens=80,
            cache_read_input_tokens=40,
        )
        mock_client.messages.create.return_value = response
        trace = MagicMock()
        generation = trace.generation.return_value
        logger = MagicMock()
        monkeypatch.setattr(loop_module, "logger", logger)
        agent = Agent(
            client=mock_client,
            model="claude-sonnet-4-6",
            system_prompt="test system prompt",
            tools=empty_registry,
            capabilities=DEFAULT_SESSION,
            trace=trace,
        )

        await agent.run("hi")

        usage_details = generation.end.call_args.kwargs["usage_details"]
        assert usage_details == {
            "input": 120,
            "output": 30,
            "cache_creation_input_tokens": 80,
            "cache_read_input_tokens": 40,
        }
        log_kwargs = logger.info.call_args.kwargs
        assert logger.info.call_args.args == ("llm.called",)
        assert log_kwargs["cache_creation_input_tokens"] == 80
        assert log_kwargs["cache_read_input_tokens"] == 40
        assert log_kwargs["cache_tools_breakpoint_enabled"] is True

    async def test_missing_cache_usage_fields_are_none_and_do_not_crash(
        self, empty_registry, mock_client, monkeypatch
    ):
        response = make_text_response("done")
        response.usage = SimpleNamespace(input_tokens=25, output_tokens=5)
        mock_client.messages.create.return_value = response
        trace = MagicMock()
        generation = trace.generation.return_value
        logger = MagicMock()
        monkeypatch.setattr(loop_module, "logger", logger)
        agent = Agent(
            client=mock_client,
            model="claude-sonnet-4-6",
            system_prompt="test system prompt",
            tools=empty_registry,
            capabilities=DEFAULT_SESSION,
            trace=trace,
        )

        result = await agent.run("hi")

        assert result.reply == "done"
        assert generation.end.call_args.kwargs["usage_details"] == {
            "input": 25,
            "output": 5,
        }
        log_kwargs = logger.info.call_args.kwargs
        assert logger.info.call_args.args == ("llm.called",)
        assert log_kwargs["cache_creation_input_tokens"] is None
        assert log_kwargs["cache_read_input_tokens"] is None


# ---------- Multi-turn (with tools) ----------

class TestToolUse:
    async def test_single_tool_call_then_end_turn(
        self, make_agent, echo_registry, mock_client
    ):
        """tool_use → execute → tool_result → end_turn pattern."""
        mock_client.messages.create.side_effect = [
            make_tool_use_response([("toolu_1", "echo", {"text": "hi"})]),
            make_text_response("Echo returned: hi"),
        ]
        agent = make_agent(echo_registry)

        result = await agent.run("echo hi")

        assert result.reply == "Echo returned: hi"
        assert result.iterations == 2
        assert result.stop_reason == "end_turn"
        assert mock_client.messages.create.call_count == 2

    async def test_parallel_tool_calls_in_one_turn(
        self, make_agent, echo_registry, mock_client
    ):
        """Claude can request multiple tool_use blocks in one response.
        The loop must execute all of them and return their results in a
        single user message."""
        mock_client.messages.create.side_effect = [
            make_tool_use_response([
                ("toolu_1", "echo", {"text": "a"}),
                ("toolu_2", "echo", {"text": "b"}),
            ]),
            make_text_response("done"),
        ]
        agent = make_agent(echo_registry)

        result = await agent.run("do both")

        # Loop was called twice
        assert result.iterations == 2
        assert mock_client.messages.create.call_count == 2

        # The second call's `messages` argument has the tool_results
        second_call_messages = mock_client.messages.create.call_args_list[1].kwargs["messages"]
        # messages structure: [user_input, assistant_tool_use, user_tool_results, assistant_final]
        # so tool_results is at index -2 (second to last)
        tool_result_msg = second_call_messages[-2]

        assert tool_result_msg["role"] == "user"
        assert len(tool_result_msg["content"]) == 2  # two tool_results in ONE user message
        assert all(b["type"] == "tool_result" for b in tool_result_msg["content"])

    async def test_stream_rethrows_pending_approval_after_tool_use(
        self, make_agent, mock_client
    ):
        """Agent layer emits tool_use, never executes, then lets router persist HITL."""
        spy_handler = MagicMock(return_value="must not execute")
        registry = ToolRegistry()
        registry.register(Tool(
            name="send_email",
            description="Send email after approval.",
            input_schema={"type": "object", "properties": {}},
            handler=spy_handler,
            scopes=frozenset({Scope.EXTERNAL_API}),
            requires_approval=True,
        ))
        mock_client.messages.create.return_value = make_tool_use_response([
            ("toolu_stream_1", "send_email", {"to": "boss@example.com"}),
        ])
        agent = make_agent(registry)
        events = []

        with pytest.raises(PendingApprovalRequired) as exc_info:
            async for event in agent.stream("send the update", "conv-stream-hitl"):
                events.append(event)

        assert [event.type for event in events] == ["thinking", "tool_use"]
        assert events[-1].data == {
            "tool_name": "send_email",
            "tool_input": {"to": "boss@example.com"},
        }
        assert exc_info.value.tool_use_id == "toolu_stream_1"
        assert exc_info.value.messages_snapshot[-1]["role"] == "assistant"
        spy_handler.assert_not_called()


# ---------- Failure modes ----------

class TestFailureModes:
    async def test_max_iterations_raises(
        self, make_agent, echo_registry, mock_client
    ):
        """If Claude keeps asking for tools forever, the loop must cap out."""
        mock_client.messages.create.side_effect = [
            make_tool_use_response([("toolu_1", "echo", {"text": "loop"})]),
        ] * 20
        agent = make_agent(echo_registry)

        with pytest.raises(RuntimeError, match="exceeded"):
            await agent.run("infinite loop")

    async def test_unexpected_stop_reason_raises(
        self, make_agent, empty_registry, mock_client
    ):
        """An unrecognized stop_reason must raise, not silently return."""
        mock_client.messages.create.side_effect = [
            FakeResponse(content=[], stop_reason="weird")
        ]
        agent = make_agent(empty_registry)

        with pytest.raises(RuntimeError, match="Unexpected"):
            await agent.run("test")
