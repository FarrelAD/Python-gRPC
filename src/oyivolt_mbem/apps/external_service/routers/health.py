"""Health check probes for Place 2 External Service."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, Request, Response

from oyivolt_mbem.apps.external_service.dependencies import RepoDep
from oyivolt_mbem.core.common.schemas import LivenessResponse, ReadinessResponse

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("/live", response_model=LivenessResponse)
async def liveness(response: Response) -> LivenessResponse:
    """Fast process-level liveness probe (no external dependency checks)."""
    response.headers["Cache-Control"] = "no-store"
    return LivenessResponse(status="ok")


@router.get("/ready", response_model=ReadinessResponse)
async def readiness(
    request: Request,
    response: Response,
    repo: RepoDep,
) -> ReadinessResponse:
    """Readiness probe: requires active PostgreSQL and serving embedded gRPC server."""
    response.headers["Cache-Control"] = "no-store"
    if getattr(request.app.state, "shutting_down", False):
        raise HTTPException(
            status_code=503,
            detail="Service is shutting down",
            headers={"Cache-Control": "no-store"},
        )

    try:
        db_ok = await asyncio.wait_for(repo.ping(), timeout=2.0)
    except TimeoutError:
        db_ok = False

    if not db_ok:
        raise HTTPException(
            status_code=503,
            detail="Database unreachable",
            headers={"Cache-Control": "no-store"},
        )

    if not getattr(request.app.state, "grpc_serving", False):
        raise HTTPException(
            status_code=503,
            detail="Embedded gRPC server not serving",
            headers={"Cache-Control": "no-store"},
        )

    return ReadinessResponse(
        status="ready",
        checks={"database": "ok", "grpc_server": "serving"},
    )
