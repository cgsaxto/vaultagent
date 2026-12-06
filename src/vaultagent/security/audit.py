"""Content-free security audit events buffered for endpoint persistence.

The security gates handle attacker-controlled text.  This module deliberately
accepts only a small allowlist of scalar metadata so prompts, tool output,
scanner reasons, snippets, and provider exception bodies cannot accidentally
enter ``audit_log``.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


_ALLOWED_PAYLOAD_FIELDS = frozenset({
    "audit_ref",
    "confidence",
    "conversation_id",
    "degraded",
    "detection_stage",
    "disposition",
    "gate",
    "leak_type",
    "pii_count",
    "pii_kinds",
    "tool_name",
    "tool_use_id",
    "verdict",
})
_ALLOWED_VALUE_TYPES = (str, int, float, bool, type(None))


@dataclass(frozen=True)
class SecurityAuditEvent:
    event_type: str
    payload: dict[str, str | int | float | bool | None]
    actor: str


class SecurityAuditSink(Protocol):
    def record(
        self,
        event_type: str,
        *,
        actor: str,
        **payload: str | int | float | bool | None,
    ) -> None: ...


class SecurityAuditBuffer:
    """Request-local buffer; never share an instance across requests."""

    def __init__(self) -> None:
        self._pending: list[SecurityAuditEvent] = []

    def record(
        self,
        event_type: str,
        *,
        actor: str,
        **payload: str | int | float | bool | None,
    ) -> None:
        unknown = set(payload) - _ALLOWED_PAYLOAD_FIELDS
        if unknown:
            raise ValueError(f"unsafe security audit fields: {sorted(unknown)}")
        if not all(isinstance(value, _ALLOWED_VALUE_TYPES) for value in payload.values()):
            raise TypeError("security audit payload values must be scalar")
        self._pending.append(SecurityAuditEvent(event_type, dict(payload), actor))

    def drain(self) -> list[SecurityAuditEvent]:
        events, self._pending = self._pending, []
        return events

    def __len__(self) -> int:
        return len(self._pending)
