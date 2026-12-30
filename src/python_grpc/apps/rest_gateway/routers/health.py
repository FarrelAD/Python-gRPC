"""Health check, liveness, and readiness endpoints for the REST Gateway."""

from __future__ import annotations

from typing import Any, cast

import grpc
from fastapi import APIRouter, HTTPException
from grpc_health.v1 import health_pb2

from python_grpc.apps.rest_gateway.config import settings
from python_grpc.apps.rest_gateway.dependencies import HealthStubDep
from python_grpc.apps.rest_gateway.schemas import HealthResponse

router = APIRouter(tags=["Health"])


@router.get("/health/live")
async def liveness_check() -> HealthResponse:
    """Liveness probe confirming the gateway process and event loop are responsive."""
    return HealthResponse(status="ok", grpc_target=settings.grpc_target)


@router.get("/health/ready")
async def readiness_check(health_stub: HealthStubDep) -> HealthResponse:
    """Readiness probe verifying the upstream gRPC collector is SERVING."""
    try:
        response = await cast(Any, health_stub).Check(
            health_pb2.HealthCheckRequest(service=""),
            timeout=2.0,
        )
    except grpc.RpcError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Upstream gRPC collector unavailable: {exc.details()}",
        ) from exc

    status_name = health_pb2.HealthCheckResponse.ServingStatus.Name(response.status)
    if response.status != health_pb2.HealthCheckResponse.SERVING:
        raise HTTPException(
            status_code=503,
            detail=f"Upstream gRPC collector not serving (status={status_name})",
        )

    return HealthResponse(
        status="ready",
        grpc_target=settings.grpc_target,
        grpc_status=status_name,
    )
