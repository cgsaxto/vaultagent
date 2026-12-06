"""Shared L1 classifier shadow observation.

Shadow mode observes every configured-DB request but never gates agent execution.
The audit rows use their own short-lived transaction so a later request rollback
cannot erase the classifier observation.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from vaultagent.db.models import AuditLog
from vaultagent.security.audit_chain import append_chained_audit_logs
from vaultagent.security.classifier import ClassificationResult, Verdict, classify


async def observe_l1_shadow(
    message: str,
    *,
    conversation_id: str,
    trace: Any,
    log: structlog.stdlib.BoundLogger,
    session_factory: Callable[[], AsyncSession],
) -> ClassificationResult | None:
    """Classify and durably record one shadow observation before agent work.

    The span is deliberately created before ``classify()`` so its duration
    includes provider latency.  Classification remains observation-only: the
    returned verdict must not be used by callers to block the request.  ``None``
    means observation failed; shadow callers intentionally treat it as a no-op.
    """
    try:
        l1_span = trace.span(name="l1_classify", input={"text_len": len(message)})
        verdict = await classify(message)

        fail_closed = verdict.category == "classifier_error"
        failure_kind = verdict.failure_kind.value if verdict.failure_kind else None
        l1_output = {
            "verdict": verdict.verdict.value,
            "confidence": verdict.confidence,
            "is_malicious": verdict.is_malicious,
            "category": verdict.category,
            "fail_closed": fail_closed,
            "failure_kind": failure_kind,
            "provider_model": verdict.provider_model,
            "finish_reason": verdict.finish_reason,
            "prompt_tokens": verdict.prompt_tokens,
            "completion_tokens": verdict.completion_tokens,
        }
        l1_end_kwargs: dict[str, Any] = {
            "output": l1_output,
            "status_message": verdict.verdict.value,
        }
        if verdict.prompt_tokens is not None and verdict.completion_tokens is not None:
            l1_end_kwargs["usage"] = {
                "input": verdict.prompt_tokens,
                "output": verdict.completion_tokens,
            }
        l1_span.end(**l1_end_kwargs)

        log.info(
            "chat.classifier_shadow_observed",
            verdict=verdict.verdict.value,
            confidence=verdict.confidence,
            category=verdict.category,
            is_malicious=verdict.is_malicious,
            fail_closed=fail_closed,
            failure_kind=failure_kind,
            provider_model=verdict.provider_model,
            finish_reason=verdict.finish_reason,
            enforced=False,
            prompt_tokens=verdict.prompt_tokens,
            completion_tokens=verdict.completion_tokens,
        )

        async with session_factory() as observation_session:
            audit_rows = [
                AuditLog(
                    event_type="l1_classification_observed",
                    payload={
                        "conversation_id": conversation_id,
                        "message_len": len(message),
                        **l1_output,
                        "enforced": False,
                    },
                    actor="input_classifier_shadow",
                )
            ]
            if verdict.verdict is Verdict.MALICIOUS:
                # Keep shadow flags separate from future enforcement statistics.
                log.warning(
                    "chat.classifier_shadow_flagged",
                    confidence=verdict.confidence,
                    category=verdict.category,
                    fail_closed=fail_closed,
                    enforced=False,
                )
                audit_rows.append(
                    AuditLog(
                        event_type="injection_detected_shadow",
                        payload={
                            "conversation_id": conversation_id,
                            "message_len": len(message),
                            "confidence": verdict.confidence,
                            "category": verdict.category,
                        },
                        actor="input_classifier_shadow",
                    )
                )
            await append_chained_audit_logs(observation_session, audit_rows)
            await observation_session.commit()

        return verdict
    except Exception as exc:
        # Observability is fail-open.  Do not retry via the same broken DB path
        # or create an audit row for the failure; external logs/metrics own it.
        log.error(
            "l1_shadow.observation_failed",
            error_type=type(exc).__name__,
        )
        return None
