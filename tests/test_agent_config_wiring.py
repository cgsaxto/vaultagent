"""Tests for configuration passed into production Agent factories."""

from types import SimpleNamespace

import vaultagent.api.dependencies as dependencies_module


def test_request_agent_factory_passes_tools_breakpoint_flag(monkeypatch):
    captured = {}
    sentinel_agent = object()

    def fake_agent(**kwargs):
        captured.update(kwargs)
        return sentinel_agent

    monkeypatch.setattr(dependencies_module, "Agent", fake_agent)
    state = SimpleNamespace(
        anthropic_client=object(),
        model="claude-sonnet-4-6",
        system_prompt="test system prompt",
        registry=object(),
        prompt_cache_tools_breakpoint_enabled=False,
        auditor=None,
        verifier=None,
    )
    request = SimpleNamespace(app=SimpleNamespace(state=state))

    agent, _ = dependencies_module.build_agent_with_observer(request)

    assert agent is sentinel_agent
    assert captured["cache_tools_breakpoint_enabled"] is False
