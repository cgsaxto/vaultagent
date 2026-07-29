"""Fail-open tests for the Langfuse tracing module.

All tests run offline — no real Langfuse connection is made.
The single invariant: tracing errors must NEVER propagate to callers.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest


# ─── 1. Null-object chain never raises ────────────────────────────────────────

def test_null_trace_full_chain_raises_nothing():
    """_NullTrace: deepest imaginable call chain raises nothing."""
    from vaultagent.observability.tracing import _NullTrace

    trace = _NullTrace()
    # Full chain: every return value must also be safe
    result = (
        trace
        .span(name="s")
        .generation(name="g", model="m")
        .event(name="e")
        .update(output="x")
        .end(output="y")
        .score(name="sc", value=1.0)
    )
    assert result is not None  # no exception, any return value is fine


def test_null_trace_returns_null_span_not_self():
    """span() / generation() on _NullTrace return a _NullSpan, not _NullTrace."""
    from vaultagent.observability.tracing import _NullTrace, _NullSpan

    trace = _NullTrace()
    assert isinstance(trace.span(name="x"), _NullSpan)
    assert isinstance(trace.generation(name="g"), _NullSpan)


def test_null_span_returns_self_for_chaining():
    """_NullSpan methods return self so chaining is unlimited."""
    from vaultagent.observability.tracing import _NullSpan

    span = _NullSpan()
    assert span.end() is span
    assert span.update(foo="bar") is span
    assert span.span(name="child") is span


# ─── 2. start_trace with client=None returns _NullTrace ───────────────────────

def test_start_trace_client_none_returns_null_trace():
    """With no Langfuse client, start_trace returns _NullTrace without raising."""
    from vaultagent.observability import tracing
    from vaultagent.observability.tracing import _NullTrace

    original = tracing._langfuse_client
    try:
        tracing._langfuse_client = None
        result = tracing.start_trace("test", session_id="conv-abc")
        assert isinstance(result, _NullTrace)
    finally:
        tracing._langfuse_client = original


def test_start_trace_client_none_chained_call_raises_nothing():
    """Even with client=None, the returned trace supports chained calls."""
    from vaultagent.observability import tracing

    original = tracing._langfuse_client
    try:
        tracing._langfuse_client = None
        trace = tracing.start_trace("test")
        # Simulate what the agent loop does
        gen = trace.generation(name="anthropic-call", model="claude-x", input=[])
        gen.end(output="hello", usage={"input": 10, "output": 5})
        span = trace.span(name="tool_dispatch", input={"tool_name": "echo"})
        span.end(output="result", status_message="ok")
        trace.end()
    except Exception as exc:
        pytest.fail(f"Raised unexpectedly: {exc}")
    finally:
        tracing._langfuse_client = original


# ─── 3. Real client whose SDK call throws → degrades, doesn't propagate ───────

def test_start_trace_sdk_throws_returns_null_trace():
    """If the real Langfuse client.trace() raises, start_trace returns _NullTrace."""
    from vaultagent.observability import tracing
    from vaultagent.observability.tracing import _NullTrace

    mock_client = MagicMock()
    mock_client.trace.side_effect = RuntimeError("Langfuse unreachable")

    original = tracing._langfuse_client
    try:
        tracing._langfuse_client = mock_client
        result = tracing.start_trace("test", session_id="s-1")
        assert isinstance(result, _NullTrace)
    finally:
        tracing._langfuse_client = original


def test_safe_span_end_throws_is_swallowed():
    """_SafeSpan.end() catches exceptions from the real SDK and returns self."""
    from vaultagent.observability.tracing import _SafeSpan

    mock_real = MagicMock()
    mock_real.end.side_effect = RuntimeError("network error")

    safe = _SafeSpan(mock_real)
    result = safe.end(output="x")  # must not raise
    assert result is safe           # returns self for chaining


def test_safe_trace_generation_throws_returns_null_span():
    """_SafeTrace.generation() catches SDK errors, returns _NullSpan."""
    from vaultagent.observability.tracing import _SafeTrace, _NullSpan

    mock_real = MagicMock()
    mock_real.generation.side_effect = RuntimeError("Langfuse down")

    safe = _SafeTrace(mock_real)
    result = safe.generation(name="g", model="m")
    assert isinstance(result, _NullSpan)
    # Further chaining still safe:
    result.end(output="x").update(foo="bar")  # must not raise


def test_safe_trace_mid_conversation_error_does_not_propagate():
    """Simulate: trace starts real, then a span throws mid-conversation."""
    from vaultagent.observability.tracing import _SafeTrace, _NullSpan

    mock_real = MagicMock()

    # First generation call succeeds, its end() then throws
    mock_gen = MagicMock()
    mock_gen.end.side_effect = RuntimeError("flush error")
    mock_real.generation.return_value = mock_gen

    safe = _SafeTrace(mock_real)
    gen = safe.generation(name="llm-call")  # returns _SafeSpan wrapping mock_gen
    gen.end(output="text")                  # mock_gen.end() raises — must be swallowed
    # Continue as if nothing happened
    span = safe.span(name="tool")
    span.end(output="ok")
    safe.end()


# ─── 4. No env vars → module import + start_trace safe ────────────────────────

def test_no_env_vars_start_trace_returns_null_trace():
    """With client forced to None (simulating missing env vars), no exception."""
    from vaultagent.observability import tracing
    from vaultagent.observability.tracing import _NullTrace

    original = tracing._langfuse_client
    try:
        tracing._langfuse_client = None  # simulate missing keys
        result = tracing.start_trace("chat", session_id="sess-1")
        assert isinstance(result, _NullTrace)
        # Ensure the returned trace is fully chainable
        result.generation(name="g").end()
        result.span(name="s").end()
        result.end()
    except Exception as exc:
        pytest.fail(f"Raised with client=None: {exc}")
    finally:
        tracing._langfuse_client = original
