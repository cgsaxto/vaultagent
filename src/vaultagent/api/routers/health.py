"""Health and readiness endpoints.

These endpoints exist for infrastructure, not humans:

  - /health  (liveness)  → "is the process up?" Used by Docker / orchestrators
                           to decide whether to restart the container.
  - /ready   (readiness) → "can the process serve traffic?" Used by load
                           balancers to decide whether to route requests here.
                           Day 10: checks the DB connection before returning ok.

Keeping them in their own router means main app assembly stays clean, and
when we add real dependency checks they live in one obvious place.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from vaultagent.api.dependencies import get_session

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Response schema for health checks.

    Defining this as a Pydantic model (rather than returning a bare dict)
    is what makes the response show up typed in the OpenAPI docs at /docs.
    """

    status: str


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Liveness probe. Returns 200 as long as the process is running.

    Deliberately does NOT check the database — if the DB is down but the
    process is alive, we want liveness to pass so orchestrators don't kill
    a healthy process.
    """
    return HealthResponse(status="ok")


@router.get("/ready", response_model=HealthResponse)
async def ready(session: AsyncSession = Depends(get_session)) -> HealthResponse:
    """Readiness probe.

    Day 10: checks the Postgres connection before returning ok.
    Returns 503 if the database is unreachable.
    """
    try:
        await session.execute(text("SELECT 1"))
        return HealthResponse(status="ok")
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="database unavailable"
        ) from exc
