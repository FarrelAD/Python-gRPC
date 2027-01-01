"""Health check probes for Central Service."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response

from oyivolt_mbem.apps.central_service.dependencies import RepoDep
from oyivolt_mbem.apps.central_service.health import service
from oyivolt_mbem.apps.central_service.health.schemas import (
    LivenessResponse,
    ReadinessResponse,
)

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
    return await service.check_readiness(
        repo,
        shutting_down=getattr(request.app.state, "shutting_down", False),
        grpc_serving=getattr(request.app.state, "grpc_serving", False),
    )
