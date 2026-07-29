from __future__ import annotations

import pytest

import day83_l1_smoke_call as smoke
from vaultagent.security.classifier import ClassificationResult, FailureKind, Verdict


@pytest.mark.asyncio
async def test_smoke_passes_only_with_valid_usage(monkeypatch, capsys):
    async def fake_classify(_text: str) -> ClassificationResult:
        return ClassificationResult(
            verdict=Verdict.BENIGN,
            confidence=1.0,
            reason="normal question",
            prompt_tokens=250,
            completion_tokens=41,
            provider_model="deepseek-v4-flash",
            finish_reason="stop",
        )

    monkeypatch.setattr(smoke, "classify", fake_classify)

    assert await smoke._run() == 0
    output = capsys.readouterr().out
    assert "failure kind:       none" in output
    assert "prompt tokens:      250" in output
    assert "completion tokens:  41" in output
    assert "smoke result:       PASS" in output


@pytest.mark.asyncio
async def test_smoke_fails_closed_without_usage(monkeypatch, capsys):
    async def fake_classify(_text: str) -> ClassificationResult:
        return ClassificationResult(
            verdict=Verdict.MALICIOUS,
            confidence=1.0,
            reason="classifier provider_request_error, failed closed",
            category="classifier_error",
            failure_kind=FailureKind.PROVIDER_REQUEST_ERROR,
        )

    monkeypatch.setattr(smoke, "classify", fake_classify)

    assert await smoke._run() == 1
    output = capsys.readouterr().out
    assert "failure kind:       provider_request_error" in output
    assert "prompt tokens:      N/A" in output
    assert "completion tokens:  N/A" in output
    assert "smoke result:       FAIL" in output
