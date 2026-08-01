"""Langfuse observability with fail-open null-object pattern.

Design contract (NON-NEGOTIABLE):
  Tracing must NEVER break a conversation. If Langfuse is missing, misconfigured,
  or throws at any point, the exception is swallowed and execution continues.
  This module is structured so that even the real SDK wrappers catch every error.

Trace design (decided):
  session_id = conversation_id  (groups all turns of one conversation)
  trace      = one /chat request  (one turn)
  span       = one LLM call or tool dispatch
"""
from __future__ import annotations

from typing import Any

import structlog

log = structlog.get_logger()


# ─── Null objects ──────────────────────────────────────────────────────────────
# Used when client is None OR when any real SDK call throws.
# Every method returns self so chained calls are always safe:
#   trace.span(...).generation(...).event(...).end()  → no exception, ever.

class _NullSpan:
    """No-op span/generation. All methods are no-ops that return self."""

    def span(self, *args: Any, **kwargs: Any) -> "_NullSpan": return self
    def generation(self, *args: Any, **kwargs: Any) -> "_NullSpan": return self
    def event(self, *args: Any, **kwargs: Any) -> "_NullSpan": return self
    def update(self, *args: Any, **kwargs: Any) -> "_NullSpan": return self
    def end(self, *args: Any, **kwargs: Any) -> "_NullSpan": return self
    def score(self, *args: Any, **kwargs: Any) -> "_NullSpan": return self


_NULL_SPAN = _NullSpan()


class _NullTrace:
    """No-op trace root."""

    def span(self, *args: Any, **kwargs: Any) -> _NullSpan: return _NULL_SPAN
    def generation(self, *args: Any, **kwargs: Any) -> _NullSpan: return _NULL_SPAN
    def event(self, *args: Any, **kwargs: Any) -> "_NullTrace": return self
    def update(self, *args: Any, **kwargs: Any) -> "_NullTrace": return self
    def end(self, *args: Any, **kwargs: Any) -> "_NullTrace": return self
    def score(self, *args: Any, **kwargs: Any) -> "_NullTrace": return self
    def flush(self) -> None: pass

    @property
    def trace_id(self) -> str | None:
        return None


_NULL_TRACE = _NullTrace()


# ─── Safe wrappers ─────────────────────────────────────────────────────────────
# Wrap real Langfuse SDK objects. Every public method is guarded with try/except
# and degrades to the null singleton on failure. This ensures a trace that starts
# real but encounters a network error mid-conversation doesn't break the request.

class _SafeSpan:
    """Wraps a real Langfuse span/generation client. Degrades to null on any error."""

    __slots__ = ("_real",)

    def __init__(self, real: Any) -> None:
        self._real = real

    def span(self, **kwargs: Any) -> "_SafeSpan | _NullSpan":
        try:
            return _SafeSpan(self._real.span(**kwargs))
        except Exception:
            return _NULL_SPAN

    def generation(self, **kwargs: Any) -> "_SafeSpan | _NullSpan":
        try:
            return _SafeSpan(self._real.generation(**kwargs))
        except Exception:
            return _NULL_SPAN

    def event(self, **kwargs: Any) -> "_SafeSpan":
        try:
            self._real.event(**kwargs)
        except Exception:
            pass
        return self

    def update(self, **kwargs: Any) -> "_SafeSpan":
        try:
            self._real.update(**kwargs)
        except Exception:
            pass
        return self

    def end(self, **kwargs: Any) -> "_SafeSpan":
        try:
            self._real.end(**kwargs)
        except Exception:
            pass
        return self

    def score(self, **kwargs: Any) -> "_SafeSpan":
        try:
            self._real.score(**kwargs)
        except Exception:
            pass
        return self


class _SafeTrace:
    """Wraps a real Langfuse trace client. Degrades to null on any error."""

    __slots__ = ("_real",)

    def __init__(self, real: Any) -> None:
        self._real = real

    def span(self, **kwargs: Any) -> "_SafeSpan | _NullSpan":
        try:
            return _SafeSpan(self._real.span(**kwargs))
        except Exception:
            return _NULL_SPAN

    def generation(self, **kwargs: Any) -> "_SafeSpan | _NullSpan":
        try:
            return _SafeSpan(self._real.generation(**kwargs))
        except Exception:
            return _NULL_SPAN

    def event(self, **kwargs: Any) -> "_SafeTrace":
        try:
            self._real.event(**kwargs)
        except Exception:
            pass
        return self

    def update(self, **kwargs: Any) -> "_SafeTrace":
        try:
            self._real.update(**kwargs)
        except Exception:
            pass
        return self

    def end(self, **kwargs: Any) -> "_SafeTrace":
        try:
            self._real.end(**kwargs)
        except Exception:
            pass
        return self

    def score(self, **kwargs: Any) -> "_SafeTrace":
        try:
            self._real.score(**kwargs)
        except Exception:
            pass
        return self

    def flush(self) -> None:
        try:
            self._real.flush()
        except Exception:
            pass

    @property
    def trace_id(self) -> str | None:
        try:
            return self._real.trace_id
        except Exception:
            return None


# ─── Module-level client init ──────────────────────────────────────────────────
# Wrapped in try/except. If anything fails (missing keys, import error, network),
# _langfuse_client stays None and all traces return _NULL_TRACE.

_langfuse_client: Any = None

try:
    from vaultagent.config import settings  # noqa: PLC0415
    _pub = settings.langfuse_public_key
    _sec = settings.langfuse_secret_key
    if not settings.langfuse_enabled:
        log.warning("langfuse.disabled", reason="LANGFUSE_ENABLED=false")
    elif _pub is not None and _sec is not None:
        from langfuse import Langfuse  # noqa: PLC0415
        _langfuse_client = Langfuse(
            public_key=_pub.get_secret_value(),
            secret_key=_sec.get_secret_value(),
            host=settings.langfuse_host,
            flush_at=1,
        )
        log.info("langfuse.initialized", host=settings.langfuse_host)
    else:
        log.warning("langfuse.disabled", reason="LANGFUSE_PUBLIC_KEY or LANGFUSE_SECRET_KEY not configured")
except Exception as _init_exc:
    log.warning("langfuse.init_failed", error_type=type(_init_exc).__name__)
    _langfuse_client = None


# ─── Public factory ────────────────────────────────────────────────────────────

def start_trace(
    name: str,
    session_id: str = "",
    metadata: dict[str, Any] | None = None,
) -> _SafeTrace | _NullTrace:
    """Create a Langfuse trace for one request turn.

    Returns _NullTrace when:
      - Langfuse client was not initialized (missing keys / init error)
      - The trace() SDK call itself throws

    Never raises under any circumstances.
    """
    if _langfuse_client is None:
        return _NULL_TRACE
    try:
        real_trace = _langfuse_client.trace(
            name=name,
            session_id=session_id or None,
            metadata=metadata or {},
        )
        return _SafeTrace(real_trace)
    except Exception as exc:
        log.warning("langfuse.start_trace_failed", error_type=type(exc).__name__)
        return _NULL_TRACE
