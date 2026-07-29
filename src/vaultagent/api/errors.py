# src/vaultagent/api/errors.py
"""Exception handlers for VaultAgent API.

Provides clean error responses without leaking internal details.
"""
import structlog
from fastapi import Request
from fastapi.responses import JSONResponse

from vaultagent.agent.loop import AgentError   # Day 7 的自訂例外基類

logger = structlog.get_logger()


async def agent_error_handler(request: Request, exc: AgentError) -> JSONResponse:
    """agent 相關例外 → 乾淨的 502,細節進 log、不外洩給 client。"""
    # 完整細節進 log(帶當前 contextvars 綁的 conversation_id/request_id)
    logger.error("agent.error", error_type=type(exc).__name__, error=str(exc))
    return JSONResponse(
        status_code=502,                       # agent(上游)失敗,不是 client 的錯
        content={"detail": "agent failed to complete the request"},  # 通用訊息
    )


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """兜底:任何沒被攔的例外 → 500,絕不吐 traceback 給 client。"""
    logger.error("unhandled.error", error_type=type(exc).__name__, error=str(exc))
    return JSONResponse(
        status_code=500,
        content={"detail": "internal server error"},
    )
