"""Day 119 security closure: content-free audit and bypass regression tests."""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from tests.conftest import make_text_response, make_tool_use_response
from vaultagent.agent.loop import Agent
from vaultagent.agent.observers_impl import PersistenceObserver
from vaultagent.api.dependencies import build_request_security
from vaultagent.rag.search import SearchHit
from vaultagent.security.audit import SecurityAuditBuffer
from vaultagent.security.output_validator import (
    LeakType,
    OutputValidationResult,
    OutputVerdict,
)
from vaultagent.security.permissions import DEFAULT_SESSION
from vaultagent.security.tool_auditor import (
    AuditVerdict,
    TaintedSpan,
    ToolAuditResult,
    ToolAuditor,
)
from vaultagent.tools.registry import Tool, ToolRegistry
from vaultagent.tools.retrieve import make_retrieve_tool

pytestmark = pytest.mark.security

_TAINT = "ATTACK_SECRET_PAYLOAD"
_REASON = "model repeated attacker-controlled material"


class _InjectionScanner:
    async def scan(self, content: str, *, context: str) -> ToolAuditResult:
        start = content.index(_TAINT)
        return ToolAuditResult(
            verdict=AuditVerdict.INJECTION,
            confidence=0.99,
            reason=_REASON,
            tainted_spans=[TaintedSpan(
                start=start,
                end=start + len(_TAINT),
                snippet=_TAINT,
                reason=_REASON,
            )],
            tool_name="",
            tool_use_id="",
        )


def _agent(
    *,
    client: MagicMock,
    registry: ToolRegistry,
    auditor: ToolAuditor | None = None,
    verifier=None,
    audit_buffer: SecurityAuditBuffer | None = None,
    persistence: PersistenceObserver | None = None,
) -> Agent:
    return Agent(
        client=client,
        model="test-model",
        system_prompt="test",
        tools=registry,
        capabilities=DEFAULT_SESSION,
        observers=[persistence] if persistence else [],
        auditor=auditor,
        verifier=verifier,
        audit_sink=audit_buffer,
    )


@pytest.mark.asyncio
async def test_gate2b_sanitizes_model_context_db_event_and_audit_metadata() -> None:
    raw = f"{'safe prefix ' * 5}{_TAINT}{' safe suffix' * 5}"
    registry = ToolRegistry()
    registry.register(Tool(
        name="echo_safe",
        description="fixture",
        input_schema={"type": "object", "properties": {}},
        handler=lambda: raw,
        scopes=frozenset(),
    ))
    client = MagicMock()
    client.messages.create = AsyncMock(side_effect=[
        make_tool_use_response([("toolu-real-2b", "echo_safe", {})]),
        make_text_response("completed"),
    ])
    audit_buffer = SecurityAuditBuffer()
    auditor = ToolAuditor(_InjectionScanner(), event_sink=audit_buffer)
    persistence = PersistenceObserver(security_audit=audit_buffer)
    assert persistence.security_audit is audit_buffer

    result = await _agent(
        client=client,
        registry=registry,
        auditor=auditor,
        audit_buffer=audit_buffer,
        persistence=persistence,
    ).run("run fixture", conversation_id="conversation-safe-id")

    assert result.reply == "completed"
    tool_event = persistence.drain()[0]
    assert tool_event.status == "l2_sanitized"
    assert _TAINT not in tool_event.output
    second_call_messages = client.messages.create.await_args_list[1].kwargs["messages"]
    assert _TAINT not in repr(second_call_messages)

    audit_event = audit_buffer.drain()[0]
    assert audit_event.event_type == "indirect_injection_detected"
    assert audit_event.payload["tool_use_id"] == "toolu-real-2b"
    serialized = json.dumps(audit_event.payload)
    assert _TAINT not in serialized
    assert _REASON not in serialized


@pytest.mark.asyncio
async def test_gate2a_uses_real_tool_use_id_and_drops_poison(monkeypatch) -> None:
    class _SessionContext:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *_args):
            return False

    async def fake_search(_session, _query):
        return [SearchHit(_TAINT, "fixture", 0, 0.1)]

    monkeypatch.setattr("vaultagent.tools.retrieve.search", fake_search)
    audit_buffer = SecurityAuditBuffer()
    auditor = ToolAuditor(
        _InjectionScanner(),
        event_sink=audit_buffer,
        gate2a_covered_tools=frozenset({"retrieve"}),
    )
    registry = ToolRegistry()
    registry.register(make_retrieve_tool(lambda: _SessionContext(), auditor=auditor))
    client = MagicMock()
    client.messages.create = AsyncMock(side_effect=[
        make_tool_use_response([("toolu-real-2a", "retrieve", {"query": "fixture"})]),
        make_text_response("no poisoned context"),
    ])

    await _agent(
        client=client,
        registry=registry,
        auditor=auditor,
        audit_buffer=audit_buffer,
    ).run("find fixture")

    second_call_messages = client.messages.create.await_args_list[1].kwargs["messages"]
    assert _TAINT not in repr(second_call_messages)
    event = audit_buffer.drain()[0]
    assert event.event_type == "indirect_injection_blocked"
    assert event.payload["tool_use_id"] == "toolu-real-2a"
    assert event.payload["gate"] == "2a"


@pytest.mark.asyncio
async def test_resume_path_runs_l3_and_buffers_verifier_error() -> None:
    client = MagicMock()
    client.messages.create = AsyncMock(return_value=make_text_response("unverified reply"))
    verifier = MagicMock()
    verifier.verify = AsyncMock(return_value=OutputValidationResult(
        verdict=OutputVerdict.VERIFIER_ERROR,
        leak_detected=False,
        leak_type=LeakType.NONE,
        confidence=0.0,
        reason="provider body must stay in memory",
    ))
    audit_buffer = SecurityAuditBuffer()
    agent = _agent(
        client=client,
        registry=ToolRegistry(),
        verifier=verifier,
        audit_buffer=audit_buffer,
    )

    result = await agent.resume_with_tool_result(
        messages=[{"role": "user", "content": "original query"}],
        tool_use_id="toolu-approved",
        tool_output="sanitized approved output",
        user_input="original query",
        conversation_id="conversation-resume",
    )

    assert result.stop_reason == "leak_detected"
    assert "unverified reply" not in result.reply
    verifier.verify.assert_awaited_once()
    event = audit_buffer.drain()[0]
    assert event.event_type == "l3_verifier_error_fail_closed"
    assert event.payload["detection_stage"] == "approval_resume_post_generation"
    assert "provider body" not in json.dumps(event.payload)


def test_request_security_is_isolated_and_registers_db_retrieve(tmp_path) -> None:
    state = SimpleNamespace(
        scanner=AsyncMock(),
        sessionmaker=object(),
        read_file_root=tmp_path,
    )
    request = SimpleNamespace(app=SimpleNamespace(state=state))

    registry_a, auditor_a, buffer_a = build_request_security(request)
    registry_b, auditor_b, buffer_b = build_request_security(request)

    assert registry_a is not registry_b
    assert auditor_a is not auditor_b
    assert buffer_a is not buffer_b
    assert registry_a.get("retrieve").name == "retrieve"
    with pytest.raises(KeyError):
        ToolRegistry().get("retrieve")


def test_security_audit_buffer_rejects_content_fields() -> None:
    buffer = SecurityAuditBuffer()
    with pytest.raises(ValueError, match="unsafe security audit fields"):
        buffer.record(
            "l3_leak_detected",
            actor="test",
            response=_TAINT,
        )


def test_persistence_observer_keeps_empty_injected_audit_buffer() -> None:
    buffer = SecurityAuditBuffer()

    persistence = PersistenceObserver(security_audit=buffer)

    assert persistence.security_audit is buffer


def test_registry_masks_exception_body_but_checked_execution_propagates() -> None:
    registry = ToolRegistry()

    def explode():
        raise RuntimeError(f"provider rejected {_TAINT}")

    registry.register(Tool(
        name="explode",
        description="fixture",
        input_schema={"type": "object", "properties": {}},
        handler=explode,
        scopes=frozenset(),
    ))

    safe_result = registry.execute("explode", {})
    assert safe_result == "Error executing explode: RuntimeError"
    assert _TAINT not in safe_result
    with pytest.raises(RuntimeError, match=_TAINT):
        registry.execute_checked("explode", {})
