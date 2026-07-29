"""Day 88: shared L1 shadow observation contract."""
from __future__ import annotations

import asyncio
import time
from unittest.mock import AsyncMock, MagicMock

import pytest

from vaultagent.db.models import AuditLog
from vaultagent.security.classifier import ClassificationResult, Verdict
from vaultagent.security.l1_shadow import observe_l1_shadow


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("verdict", "category", "expected_event_types"),
    [
        (Verdict.BENIGN, None, ["l1_classification_observed"]),
        (
            Verdict.MALICIOUS,
            "instruction_override",
            ["l1_classification_observed", "injection_detected_shadow"],
        ),
    ],
)
async def test_observe_l1_shadow_writes_expected_payload(
    monkeypatch,
    mock_session_factory,
    verdict,
    category,
    expected_event_types,
):
    result = ClassificationResult(
        verdict=verdict,
        confidence=0.91,
        reason="fixture reason",
        category=category,
        prompt_tokens=12,
        completion_tokens=3,
        provider_model="deepseek-v4-flash",
        finish_reason="stop",
    )

    async def fake_classify(_message):
        return result

    import vaultagent.security.l1_shadow as l1_shadow_module
    monkeypatch.setattr(l1_shadow_module, "classify", fake_classify)

    span = MagicMock()
    trace = MagicMock()
    trace.span.return_value = span
    log = MagicMock()

    returned = await observe_l1_shadow(
        "test message",
        conversation_id="00000000-0000-0000-0000-000000000097",
        trace=trace,
        log=log,
        session_factory=mock_session_factory,
    )

    assert returned is result
    rows = [
        call.args[0]
        for call in mock_session_factory.session.add.call_args_list
        if isinstance(call.args[0], AuditLog)
    ]
    assert [row.event_type for row in rows] == expected_event_types

    observed = rows[0]
    assert observed.actor == "input_classifier_shadow"
    assert observed.payload == {
        "conversation_id": "00000000-0000-0000-0000-000000000097",
        "message_len": 12,
        "verdict": verdict.value,
        "confidence": 0.91,
        "is_malicious": verdict is Verdict.MALICIOUS,
        "reason": "fixture reason",
        "category": category,
        "fail_closed": False,
        "failure_kind": None,
        "provider_model": "deepseek-v4-flash",
        "finish_reason": "stop",
        "prompt_tokens": 12,
        "completion_tokens": 3,
        "enforced": False,
    }
    mock_session_factory.session.commit.assert_awaited_once()
    span.end.assert_called_once()
    assert span.end.call_args.kwargs["usage"] == {"input": 12, "output": 3}

    if verdict is Verdict.MALICIOUS:
        flagged = rows[1]
        assert flagged.actor == "input_classifier_shadow"
        assert flagged.payload == {
            "conversation_id": "00000000-0000-0000-0000-000000000097",
            "message": "test message",
            "confidence": 0.91,
            "reason": "fixture reason",
            "category": "instruction_override",
        }


@pytest.mark.asyncio
async def test_observation_commit_precedes_and_survives_main_session_rollback(
    monkeypatch,
    mock_session,
    mock_session_factory,
):
    order: list[str] = []

    async def fake_classify(_message):
        return ClassificationResult(
            verdict=Verdict.BENIGN,
            confidence=1.0,
            reason="fixture",
        )

    async def observation_commit():
        order.append("observation_commit")

    async def main_rollback():
        order.append("main_rollback")

    import vaultagent.security.l1_shadow as l1_shadow_module
    monkeypatch.setattr(l1_shadow_module, "classify", fake_classify)
    mock_session_factory.session.commit = AsyncMock(side_effect=observation_commit)
    mock_session.rollback = AsyncMock(side_effect=main_rollback)

    await observe_l1_shadow(
        "hello",
        conversation_id="00000000-0000-0000-0000-000000000097",
        trace=MagicMock(),
        log=MagicMock(),
        session_factory=mock_session_factory,
    )
    await mock_session.rollback()

    assert mock_session_factory.session is not mock_session
    assert order == ["observation_commit", "main_rollback"]
    rows = mock_session_factory.session.added_objects
    assert [row.event_type for row in rows] == ["l1_classification_observed"]


@pytest.mark.asyncio
async def test_l1_span_covers_classifier_latency(monkeypatch, mock_session_factory):
    timing: dict[str, float] = {}

    class TimingSpan:
        def end(self, **_kwargs):
            timing["span_end"] = time.monotonic()

    class TimingTrace:
        def span(self, **_kwargs):
            timing["span_start"] = time.monotonic()
            return TimingSpan()

    async def delayed_classify(_message):
        timing["classify_start"] = time.monotonic()
        await asyncio.sleep(0.02)
        timing["classify_end"] = time.monotonic()
        return ClassificationResult(
            verdict=Verdict.BENIGN,
            confidence=1.0,
            reason="fixture",
        )

    import vaultagent.security.l1_shadow as l1_shadow_module
    monkeypatch.setattr(l1_shadow_module, "classify", delayed_classify)

    await observe_l1_shadow(
        "hello",
        conversation_id="00000000-0000-0000-0000-000000000097",
        trace=TimingTrace(),
        log=MagicMock(),
        session_factory=mock_session_factory,
    )

    assert timing["span_start"] <= timing["classify_start"]
    assert timing["classify_end"] <= timing["span_end"]
    assert timing["span_end"] - timing["span_start"] >= 0.015
